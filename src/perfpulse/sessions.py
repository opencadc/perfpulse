"""Launch, watch and remove CANFAR sessions through the ``canfar`` client.

The probes and session mode share this. ``CANFAR_URL`` names the Skaha API, e.g.
``https://ws-uv.canfar.net/skaha/v1``. The token is, in order: ``CANFAR_TOKEN``; a CADC login
with ``PERFPULSE_USERNAME`` and ``PERFPULSE_PASSWORD`` at ``PERFPULSE_LOGIN_URL``; the saved
``canfar login`` on a laptop.
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

_POLL_SECONDS = 5.0
_LOGIN_URL = "https://cadc-west-01.canfar.net/ac/login"
DONE = frozenset({"Completed", "Succeeded"})
FAILED = frozenset({"Failed", "Error", "Terminating"})


class SessionFailed(RuntimeError):
    """Skaha rejected the session, or it failed or disappeared before the probe was done."""


def client() -> Any:
    """Return a ``canfar`` Session client that raises on HTTP errors."""
    from canfar.sessions import Session

    login = {}
    if not os.environ.get("CANFAR_TOKEN") and os.environ.get("PERFPULSE_USERNAME"):
        login = {"token": _login()}
    return Session(errors="raise", timeout=300, **login)  # 300: the client's ceiling


def _login() -> str:
    """Trade the CADC username and password for a bearer token, once per run."""
    form = urllib.parse.urlencode(
        {"username": os.environ["PERFPULSE_USERNAME"], "password": os.environ["PERFPULSE_PASSWORD"]}
    ).encode()
    url = os.environ.get("PERFPULSE_LOGIN_URL", _LOGIN_URL)
    with urllib.request.urlopen(url, data=form, timeout=30) as response:
        token = response.read().decode().strip()
    if not token:
        raise SessionFailed(f"login at {url} returned no token")
    return token


def sweep(session: Any, name: str) -> int:
    """Delete every session of this user named ``name``; return how many there were."""
    leftovers = [s["id"] for s in session.fetch() if s.get("name") == name]
    if leftovers:
        session.destroy(leftovers, errors="ignore")
    return len(leftovers)


@contextmanager
def launched(session: Any, name: str, image: str, **create: Any) -> Iterator[str]:
    """Create one session and yield its id; delete it on exit, whatever happened.

    A missed delete leaks one session, which the next run of the same probe sweeps by name.

    Raises:
        SessionFailed: Skaha refused the session; the message carries its answer.
    """
    from canfar.exceptions.session import SessionRequestError

    try:
        session_id = session.create(name, image, **create)[0]
    except SessionRequestError as error:
        # The client's own message names only the exception type, not Skaha's answer.
        answers = [_answer(e) for e in error.errors.values()]
        raise SessionFailed(f"create refused: {'; '.join(answers)}") from None
    try:
        yield session_id
    finally:
        try:
            session.destroy(session_id, errors="ignore")
        except Exception as error:  # noqa: BLE001 - cleanup must not hide the probe's outcome
            print(f"delete {session_id} failed: {error}", flush=True)


def _answer(error: Exception) -> str:
    """Skaha's status and body for an HTTP error, or the error itself for a network one."""
    response = getattr(error, "response", None)
    if response is None:
        return f"{type(error).__name__}: {error}"
    return f"HTTP {response.status_code}: {response.text[:500]}"


def wait(session: Any, session_id: str, until: frozenset[str]) -> str:
    """Poll until the status is in ``until`` and return it. The probe deadline bounds this.

    A failed poll is retried on the next tick; only a 404 means the session is gone.

    Raises:
        SessionFailed: The session failed or disappeared first.
    """
    from canfar.exceptions.session import SessionRequestError

    while True:
        try:
            status = session.info(session_id)[0].get("status", "")
        except SessionRequestError as error:
            answers = [_answer(e) for e in error.errors.values()]
            if any(a.startswith("HTTP 404") for a in answers):
                raise SessionFailed(f"session {session_id} disappeared") from None
            print(f"poll {session_id} failed: {'; '.join(answers)}", flush=True)
            time.sleep(_POLL_SECONDS)
            continue
        if status in until:
            return status
        if status in FAILED:
            raise SessionFailed(f"session {session_id} is {status}")
        time.sleep(_POLL_SECONDS)


def in_session(fn: Callable[[], Any], reference: str) -> Callable[[], dict[str, float]]:
    """Wrap ``fn`` so that it runs in a CANFAR headless session instead of in this process.

    The session runs ``perfpulse <reference> --dry-run`` in ``PERFPULSE_SESSION_IMAGE``, which
    prints the series to its log. The wrapper reads them back and adds what a user waits for:

    - ``create_seconds``: the create call, until Skaha answers with the session id.
    - ``done_seconds``: the create call, until the session is seen Completed (polled every 5 s).
    - ``swept_sessions``: leftovers of earlier runs, found by name and deleted first.

    ``PERFPULSE_CREATED`` (epoch seconds, taken just before the create call) is in the session's
    environment, so a probe inside it can time its own start. Sessions cannot reach Prometheus,
    so this process pushes.

    Environment: ``PERFPULSE_SESSION_IMAGE``, ``PERFPULSE_SESSION_CORES`` and
    ``PERFPULSE_SESSION_RAM`` (GiB, default 1 each), ``PERFPULSE_SESSION_ENV``, a JSON
    object of the session's environment, and ``PERFPULSE_SESSION_PRIVATE=1`` to send the
    client's registry credential (``CANFAR_REGISTRY__USERNAME``/``__SECRET`` or a saved one).
    """
    prefix = f"{fn.__name__}_"

    def run() -> dict[str, float]:
        session = client()
        probe = os.environ.get("PERFPULSE_PROBE") or fn.__name__
        name = f"perfpulse-{probe}".lower()
        cores = os.environ.get("PERFPULSE_SESSION_CORES", "1")
        env = {
            "PERFPULSE_PROBE": probe,
            "PERFPULSE_TIMEOUT": os.environ.get("PERFPULSE_TIMEOUT", "300"),
            "PERFPULSE_SESSION_CORES": cores,  # probes size their threads to the session
            **json.loads(os.environ.get("PERFPULSE_SESSION_ENV", "{}")),
        }
        swept = sweep(session, name)
        env["PERFPULSE_CREATED"] = f"{time.time():.3f}"
        started = time.monotonic()
        with launched(
            session,
            name,
            os.environ["PERFPULSE_SESSION_IMAGE"],
            cores=int(cores),
            ram=int(os.environ.get("PERFPULSE_SESSION_RAM", "1")),
            kind="headless",
            cmd="perfpulse",
            args=f"{reference} --dry-run",
            env=env,
            private=os.environ.get("PERFPULSE_SESSION_PRIVATE") == "1",
        ) as session_id:
            created = time.monotonic()
            status = wait(session, session_id, DONE | FAILED)
            done = time.monotonic()
            log = session.logs(session_id)[session_id]
        values: dict[str, float] = {}
        ok = False
        for line in log.splitlines():
            key, _, value = line.strip().partition(" ")
            if key == "perfpulse_probe_success":
                ok = value == "1.0"
            elif key.startswith(prefix):
                values[key.removeprefix(prefix)] = float(value)
        if not ok:
            tail = " | ".join(log.strip().splitlines()[-5:])
            raise SessionFailed(f"session {session_id} ended {status}: {tail}")
        return {
            **values,
            "create_seconds": created - started,
            "done_seconds": done - started,
            "swept_sessions": swept,
        }

    run.__name__ = fn.__name__
    return run
