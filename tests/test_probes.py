import http.server
import importlib
import json
import pkgutil
import threading
import urllib.parse

import pytest

import perfpulse
import perfpulse.probes
from perfpulse import sessions
from perfpulse.probes import node, skaha, storage, swarp


class FakeSkaha:
    """Just enough Skaha: list, create (plain-text id), poll, delete, and a notebook URL."""

    def __init__(self, statuses=("Pending", "Running"), create_status=200, url_codes=(200,)):
        self.sessions: dict[str, dict] = {}
        self.requests: list[tuple[str, str, dict, dict]] = []
        self.statuses = list(statuses)
        self.create_status = create_status
        self.url_codes = list(url_codes)
        self.logs = ""
        self.poll_errors = 0
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _send(self, code, body=b"", content_type="text/plain"):
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _record(self):
                parsed = urllib.parse.urlparse(self.path)
                pairs = urllib.parse.parse_qsl(parsed.query)
                query = {k: v for k, v in pairs if k != "env"}
                if env := [v for k, v in pairs if k == "env"]:
                    query["env"] = env
                outer.requests.append((self.command, parsed.path, query, dict(self.headers)))
                return parsed.path, query

            def do_GET(self):
                path, query = self._record()
                if query.get("view") == "logs":
                    self._send(200, outer.logs.encode())
                elif path == "/skaha/v1/session":
                    self._send(200, json.dumps(list(outer.sessions.values())).encode())
                elif path.startswith("/skaha/v1/session/"):
                    if outer.poll_errors:
                        outer.poll_errors -= 1
                        self._send(502)
                        return
                    session = outer.sessions.get(path.rsplit("/", 1)[1])
                    if session is None:
                        self._send(404)
                        return
                    if outer.statuses:
                        session["status"] = outer.statuses.pop(0)
                    self._send(200, json.dumps(session).encode(), "application/json")
                elif path.startswith("/notebook/"):
                    code = (
                        outer.url_codes.pop(0) if len(outer.url_codes) > 1 else outer.url_codes[0]
                    )
                    self._send(code)

            def do_POST(self):
                _, query = self._record()
                if outer.create_status != 200:
                    self._send(outer.create_status, b"registry lookup failed")
                    return
                session_id = f"s{len(outer.sessions) + 1}"
                outer.sessions[session_id] = {
                    "id": session_id,
                    "name": query["name"],
                    "status": "Pending",
                    "connectURL": f"{outer.base}/notebook/{session_id}/lab?token={session_id}",
                }
                self._send(200, f"{session_id}\n".encode())

            def do_DELETE(self):
                path, _ = self._record()
                outer.sessions.pop(path.rsplit("/", 1)[1], None)
                self._send(200)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def fake(monkeypatch):
    def start(**kwargs):
        server = FakeSkaha(**kwargs)
        monkeypatch.setenv("CANFAR_URL", f"{server.base}/skaha/v1")
        monkeypatch.setenv("CANFAR_TOKEN", "t0ken")
        monkeypatch.setenv("SESSION_IMAGE", "images.canfar.net/skaha/terminal:1.1")
        monkeypatch.setenv("PERFPULSE_PROBE", "spawn-headless")
        monkeypatch.setattr(skaha, "_POLL_SECONDS", 0.01)
        monkeypatch.setattr(sessions, "_POLL_SECONDS", 0.01)
        servers.append(server)
        return server

    servers = []
    yield start
    for server in servers:
        server.server.shutdown()


def _calls(server, method):
    return [r for r in server.requests if r[0] == method]


def test_headless_spawn_follows_the_contract_and_deletes(fake):
    server = fake()
    values = skaha.spawn_session()
    assert set(values) == {"create_seconds", "running_seconds", "ready_seconds", "swept_sessions"}
    assert values["swept_sessions"] == 0 and values["ready_seconds"] == values["running_seconds"]
    [(_, path, query, headers)] = _calls(server, "POST")
    query.pop("env", None)  # the client adds REPLICA_* on its own
    assert path == "/skaha/v1/session"
    assert query == {
        "name": "perfpulse-spawn-headless",
        "image": "images.canfar.net/skaha/terminal:1.1",
        "type": "headless",
        "cores": "1",
        "ram": "1",
        "cmd": "sleep",
        "args": "600",
    }
    assert headers["Authorization"] == "Bearer t0ken"
    assert server.sessions == {}


def test_notebook_waits_until_its_url_answers(fake, monkeypatch):
    server = fake(url_codes=(503, 503, 200))
    monkeypatch.setenv("SESSION_TYPE", "notebook")
    values = skaha.spawn_session()
    notebook_gets = [r for r in _calls(server, "GET") if r[1].startswith("/notebook/")]
    assert len(notebook_gets) == 3
    assert values["ready_seconds"] >= values["running_seconds"]
    assert "cmd" not in _calls(server, "POST")[0][2]


def test_sweep_deletes_a_leftover_with_the_same_name(fake):
    server = fake()
    server.sessions["old"] = {"id": "old", "name": "perfpulse-spawn-headless", "status": "Running"}
    server.sessions["user"] = {"id": "user", "name": "notebook-of-a-human", "status": "Running"}
    values = skaha.spawn_session()
    assert values["swept_sessions"] == 1
    assert set(server.sessions) == {"user"}


def test_failed_session_raises_and_is_still_deleted(fake):
    server = fake(statuses=("Pending", "Failed"))
    with pytest.raises(sessions.SessionFailed, match="Failed"):
        skaha.spawn_session()
    assert server.sessions == {}


def test_rejected_create_raises(fake):
    fake(create_status=404)
    with pytest.raises(sessions.SessionFailed, match="HTTP 404: registry lookup failed"):
        skaha.spawn_session()


def test_deadline_still_deletes_the_session(fake):
    server = fake(statuses=("Pending",) * 100_000)
    outcome = perfpulse._supervise(skaha.spawn_session, timeout=1, grace=5)
    assert outcome.reason == "timeout"
    assert server.sessions == {}
    assert _calls(server, "DELETE")


# session mode


def test_in_session_runs_the_probe_in_a_session_and_reads_its_log(fake, monkeypatch):
    server = fake(statuses=("Pending", "Running", "Completed"))
    server.logs = "cpu_benchmark_sha256_bytes_per_second 5.0\nperfpulse_probe_success 1.0\n"
    monkeypatch.setenv("PERFPULSE_PROBE", "cpu")
    monkeypatch.setenv("PERFPULSE_SESSION_IMAGE", "images.canfar.net/platform/perfpulse:1")
    monkeypatch.setenv("PERFPULSE_SESSION_CORES", "2")
    monkeypatch.setenv("PERFPULSE_TIMEOUT", "900")
    monkeypatch.setenv("PERFPULSE_SESSION_ENV", '{"CPU_BENCHMARK_BYTES": "9"}')
    values = sessions.in_session(node.cpu_benchmark, "perfpulse.probes.node:cpu_benchmark")()
    assert values["sha256_bytes_per_second"] == 5.0 and values["swept_sessions"] == 0
    assert values["session_seconds"] >= values["session_start_seconds"] > 0
    [(_, _, query, _)] = _calls(server, "POST")
    assert query["name"] == "perfpulse-cpu" and query["cores"] == "2"
    assert (query["cmd"], query["args"]) == (
        "perfpulse",
        "perfpulse.probes.node:cpu_benchmark --dry-run",
    )
    assert {
        "PERFPULSE_PROBE=cpu",
        "PERFPULSE_TIMEOUT=900",
        "PERFPULSE_SESSION_CORES=2",
        "CPU_BENCHMARK_BYTES=9",
    } <= set(query["env"])
    assert server.sessions == {}


def test_in_session_failure_carries_the_log_tail(fake, monkeypatch):
    server = fake(statuses=("Pending", "Failed"))
    server.logs = 'perfpulse_probe_success 0.0\n{"detail": "KeyError: SWARP_DATA"}\n'
    monkeypatch.setenv("PERFPULSE_SESSION_IMAGE", "images.canfar.net/platform/perfpulse:1")
    run = sessions.in_session(swarp.swarp_coadd, "perfpulse.probes.swarp:swarp_coadd")
    with pytest.raises(sessions.SessionFailed, match="ended Failed: .*SWARP_DATA"):
        run()
    assert server.sessions == {}


def test_in_session_without_a_success_line_fails(fake, monkeypatch):
    server = fake(statuses=("Pending", "Completed"))
    server.logs = ""
    monkeypatch.setenv("PERFPULSE_SESSION_IMAGE", "images.canfar.net/platform/perfpulse:1")
    run = sessions.in_session(node.cpu_benchmark, "perfpulse.probes.node:cpu_benchmark")
    with pytest.raises(sessions.SessionFailed, match="ended Completed"):
        run()


def test_a_failed_poll_is_retried(fake):
    server = fake(statuses=("Pending", "Running"))
    server.poll_errors = 2
    skaha.spawn_session()
    assert server.sessions == {}


# storage


def test_arc_scratch_copy_times_four_copies_and_cleans_up(tmp_path, monkeypatch):
    arc, scratch = tmp_path / "arc", tmp_path / "scratch"
    arc.mkdir()
    scratch.mkdir()
    (arc / "perfpulse-arc-copy").mkdir()  # a dead run's leftover
    monkeypatch.setenv("ARC_DIR", str(arc))
    monkeypatch.setenv("SCRATCH_DIR", str(scratch))
    monkeypatch.setenv("LARGE_FILE_BYTES", str(3 * (1 << 20) + 5))
    values = storage.arc_scratch_copy()
    assert set(values) == {
        "small_to_arc_seconds",
        "large_to_arc_seconds",
        "small_to_scratch_seconds",
        "large_to_scratch_seconds",
    }
    assert all(v > 0 for v in values.values())
    assert list(arc.iterdir()) == [] and list(scratch.iterdir()) == []


def test_arc_usage_reads_rstats_and_statvfs(tmp_path, monkeypatch):
    for area in ("home", "projects"):
        (tmp_path / area).mkdir()
    stats = {"home": (10, 2), "projects": (300, 40)}
    monkeypatch.setattr(
        storage,
        "_rstat",
        lambda path, name: stats[path.name][0 if name.endswith("rbytes") else 1],
    )
    monkeypatch.setenv("ARC_ROOT", str(tmp_path))
    values = storage.arc_usage()
    assert values["home_bytes"] == 10 and values["projects_files"] == 40
    assert values["capacity_bytes"] > 0 and 0 <= values["used_ratio"] <= 1


def test_vospace_listing_times_both_urls(fake, monkeypatch):
    server = fake()
    monkeypatch.setenv("VOSPACE_HOME_URL", f"{server.base}/skaha/v1/session")
    monkeypatch.setenv("VOSPACE_PROJECTS_URL", f"{server.base}/skaha/v1/session")
    values = storage.vospace_listing()
    assert set(values) == {"home_seconds", "projects_seconds"}
    assert all(r[3]["Authorization"] == "Bearer t0ken" for r in _calls(server, "GET"))


# node


def test_node_benchmarks(tmp_path, monkeypatch):
    monkeypatch.setenv("CPU_BENCHMARK_BYTES", str(4 << 20))
    monkeypatch.setenv("DISK_BENCHMARK_BYTES", str(4 << 20))
    monkeypatch.setenv("SCRATCH_DIR", str(tmp_path))
    assert node.cpu_benchmark()["sha256_bytes_per_second"] > 0
    values = node.disk_benchmark()
    assert values["write_bytes_per_second"] > 0 and values["read_bytes_per_second"] > 0
    assert list(tmp_path.iterdir()) == []


# every built-in probe


def _builtin_probes():
    for info in pkgutil.iter_modules(perfpulse.probes.__path__):
        module = importlib.import_module(f"perfpulse.probes.{info.name}")
        for name, value in vars(module).items():
            if getattr(value, perfpulse._MARK, False):
                yield name


def test_no_probe_name_is_a_prefix_of_another():
    """`arc` + `copy_seconds` and `arc_copy` + `seconds` would both write `arc_copy_seconds`."""
    names = sorted(_builtin_probes())
    assert len(names) == len(set(names)) == 7
    for a in names:
        for b in names:
            assert a == b or not b.startswith(f"{a}_"), (a, b)
