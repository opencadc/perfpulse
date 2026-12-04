import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

CHART = Path(__file__).parent.parent / "chart"

pytestmark = pytest.mark.skipif(shutil.which("helm") is None, reason="needs helm")

VALUES = """
installation: canfar-skaha-prod
authSecret: perfpulse-auth
env: {CANFAR_URL: https://ws-uv.canfar.net/skaha/v1}
probes:
  spawn-notebook:
    function: perfpulse.probes.skaha:spawn_session
    schedule: "*/10 * * * *"
    timeout: 900
    env: {SESSION_TYPE: notebook}
  arc-copy:
    function: perfpulse.probes.storage:arc_scratch_copy
    schedule: "17 * * * *"
    session: {cores: 2, ram: 4}
    env: {ARC_DIR: /arc/projects/p/perfpulse}
  cpu:
    function: perfpulse.probes.node:cpu_benchmark
    schedule: "0 * * * *"
    session: {}
  removed: null
"""


def render(tmp_path, values=VALUES, check=True):
    path = tmp_path / "values.yaml"
    path.write_text(values)
    result = subprocess.run(
        ["helm", "template", "pp", str(CHART), "-n", "canfar-system-production", "-f", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if check:
        assert result.returncode == 0, result.stderr
        return {d["metadata"]["name"]: d for d in yaml.safe_load_all(result.stdout) if d}
    return result


def pod(cronjob):
    return cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]


def env(cronjob):
    return {
        e["name"]: e.get("value", e.get("valueFrom")) for e in pod(cronjob)["containers"][0]["env"]
    }


def test_one_cronjob_per_probe(tmp_path):
    docs = render(tmp_path)
    assert set(docs) == {"pp-spawn-notebook", "pp-arc-copy", "pp-cpu"}
    for cronjob in docs.values():
        assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"
        assert cronjob["spec"]["jobTemplate"]["spec"]["backoffLimit"] == 0
        spec = pod(cronjob)
        assert spec["securityContext"]["runAsNonRoot"] is True
        assert spec["terminationGracePeriodSeconds"] > 20 + 10
        container = spec["containers"][0]
        assert container["securityContext"]["capabilities"]["drop"] == ["ALL"]


def test_default_image_is_the_release_tag(tmp_path):
    """Release tags and image tags carry a v prefix, so the default must name a real image."""
    app_version = yaml.safe_load((CHART / "Chart.yaml").read_text())["appVersion"]
    container = pod(render(tmp_path)["pp-spawn-notebook"])["containers"][0]
    assert container["image"] == f"images.opencadc.org/platform/perfpulse:v{app_version}"


def test_api_probe(tmp_path):
    cronjob = render(tmp_path)["pp-spawn-notebook"]
    assert cronjob["metadata"]["namespace"] == "canfar-system-production"
    assert cronjob["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"] == 990
    container = pod(cronjob)["containers"][0]
    assert container["args"] == ["perfpulse.probes.skaha:spawn_session"]
    assert container["envFrom"] == [{"secretRef": {"name": "perfpulse-auth"}}]
    assert {
        "PERFPULSE_INSTALLATION": "canfar-skaha-prod",
        "PERFPULSE_PROBE": "spawn-notebook",
        "PERFPULSE_TIMEOUT": "900",
        "SESSION_TYPE": "notebook",
        "CANFAR_URL": "https://ws-uv.canfar.net/skaha/v1",
    }.items() <= env(cronjob).items()
    assert "PERFPULSE_SESSION_IMAGE" not in env(cronjob)


def test_session_probe_launches_through_the_cronjob(tmp_path):
    cronjob = render(tmp_path)["pp-arc-copy"]
    assert cronjob["metadata"]["namespace"] == "canfar-system-production"
    container = pod(cronjob)["containers"][0]
    assert container["envFrom"] == [{"secretRef": {"name": "perfpulse-auth"}}]
    values = env(cronjob)
    assert values["PERFPULSE_SESSION_IMAGE"].startswith("images.canfar.net/platform/perfpulse:")
    assert (values["PERFPULSE_SESSION_CORES"], values["PERFPULSE_SESSION_RAM"]) == ("2", "4")
    assert json.loads(values["PERFPULSE_SESSION_ENV"]) == {"ARC_DIR": "/arc/projects/p/perfpulse"}
    assert env(render(tmp_path)["pp-cpu"])["PERFPULSE_SESSION_CORES"] == "1"
    assert "PERFPULSE_SESSION_PRIVATE" not in values


def test_private_session_image_sends_the_registry_credential(tmp_path):
    cronjob = render(tmp_path, VALUES + "sessionImage: {private: true}\n")["pp-arc-copy"]
    assert env(cronjob)["PERFPULSE_SESSION_PRIVATE"] == "1"


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ("probes: {}", "installation is required"),
        ("installation: x\nprobes: {Bad: {function: a:b, schedule: '* * * * *'}}", "DNS-safe"),
        ("installation: x\nprobes: {a: {schedule: '* * * * *'}}", "function is required"),
        (
            (
                "installation: x\nprobes: {a: {function: a:b, schedule: '* * * * *',"
                " image: {repository: r}, session: {}}}"
            ),
            "set session.image too",
        ),
    ],
)
def test_render_fails_loudly(tmp_path, values, message):
    result = render(tmp_path, values, check=False)
    assert result.returncode != 0 and message in result.stderr
