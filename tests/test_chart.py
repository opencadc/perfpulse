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
workload:
  namespace: canfar-workloads
  queue: cadc-default
  arcClaim: canfar-workloads-production-pvc
  affinity: {nodeAffinity: {requiredDuringSchedulingIgnoredDuringExecution: {nodeSelectorTerms: [{matchExpressions: [{key: nvidia.com/gpu.count, operator: DoesNotExist}]}]}}}
  runAsUser: 20004
probes:
  listing:
    function: perfpulse.probes.storage:vospace_listing
    schedule: "*/10 * * * *"
    timeout: 900
    env: {VOSPACE_HOME_URL: https://example.org/home}
  launch:
    function: perfpulse.probes.skaha:session_launch
    schedule: "*/15 * * * *"
    session: {cores: 2, ram: 4}
    env: {SOME: value}
  arc-copy:
    function: perfpulse.probes.storage:arc_scratch_copy
    schedule: "7,37 * * * *"
    workload: true
    env: {ARC_DIR: /arc/home/probe/perfpulse}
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
    assert set(docs) == {"pp-listing", "pp-launch", "pp-arc-copy", "pp-cpu"}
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
    cronjob = render(tmp_path)["pp-listing"]
    assert cronjob["metadata"]["namespace"] == "canfar-system-production"
    assert cronjob["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"] == 990
    container = pod(cronjob)["containers"][0]
    assert container["args"] == ["perfpulse.probes.storage:vospace_listing"]
    assert container["envFrom"] == [{"secretRef": {"name": "perfpulse-auth"}}]
    assert {
        "PERFPULSE_INSTALLATION": "canfar-skaha-prod",
        "PERFPULSE_PROBE": "listing",
        "PERFPULSE_TIMEOUT": "900",
        "VOSPACE_HOME_URL": "https://example.org/home",
        "CANFAR_URL": "https://ws-uv.canfar.net/skaha/v1",
    }.items() <= env(cronjob).items()
    assert "PERFPULSE_SESSION_IMAGE" not in env(cronjob)


def test_session_probe_launches_through_the_cronjob(tmp_path):
    cronjob = render(tmp_path)["pp-launch"]
    assert cronjob["metadata"]["namespace"] == "canfar-system-production"
    container = pod(cronjob)["containers"][0]
    assert container["envFrom"] == [{"secretRef": {"name": "perfpulse-auth"}}]
    values = env(cronjob)
    assert values["PERFPULSE_SESSION_IMAGE"].startswith("images.canfar.net/ephemeral/perfpulse:")
    assert (values["PERFPULSE_SESSION_CORES"], values["PERFPULSE_SESSION_RAM"]) == ("2", "4")
    assert json.loads(values["PERFPULSE_SESSION_ENV"]) == {"SOME": "value"}
    assert env(render(tmp_path)["pp-cpu"])["PERFPULSE_SESSION_CORES"] == "1"
    assert values["PERFPULSE_SESSION_PRIVATE"] == "1"


def test_login_secret_feeds_the_login_and_the_registry_credential(tmp_path):
    cronjob = render(tmp_path, VALUES + "loginSecret: probe-login\n")["pp-launch"]
    refs = {
        e["name"]: e["valueFrom"]["secretKeyRef"]
        for e in pod(cronjob)["containers"][0]["env"]
        if "valueFrom" in e
    }
    assert refs == {
        "PERFPULSE_USERNAME": {"name": "probe-login", "key": "username"},
        "PERFPULSE_PASSWORD": {"name": "probe-login", "key": "password"},
        "CANFAR_REGISTRY__USERNAME": {"name": "probe-login", "key": "username"},
        "CANFAR_REGISTRY__SECRET": {"name": "probe-login", "key": "password"},
    }


def test_public_session_image_sends_no_registry_credential(tmp_path):
    cronjob = render(tmp_path, VALUES + "sessionImage: {private: false}\n")["pp-launch"]
    assert "PERFPULSE_SESSION_PRIVATE" not in env(cronjob)


def test_workload_probe_runs_in_the_session_namespace_through_kueue(tmp_path):
    docs = render(tmp_path, VALUES + "loginSecret: probe-login\n")
    cronjob = docs["pp-arc-copy"]
    assert cronjob["metadata"]["namespace"] == "canfar-workloads"
    labels = cronjob["spec"]["jobTemplate"]["metadata"]["labels"]
    assert labels["kueue.x-k8s.io/queue-name"] == "cadc-default"
    spec = pod(cronjob)
    assert spec["securityContext"]["runAsUser"] == 20004
    assert "nodeAffinity" in spec["affinity"]
    container = spec["containers"][0]
    assert "envFrom" not in container
    assert not [e for e in container["env"] if "valueFrom" in e]  # no secrets out there
    assert {"name": "arc", "mountPath": "/arc", "subPath": "cavern"} in container["volumeMounts"]
    claim = {v["name"]: v for v in spec["volumes"]}["arc"]["persistentVolumeClaim"]["claimName"]
    assert claim == "canfar-workloads-production-pvc"
    assert container["resources"]["requests"]["cpu"] == "1"
    assert "affinity" not in pod(docs["pp-listing"])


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
        (
            "installation: x\nprobes: {a: {function: a:b, schedule: '* * * * *', workload: true}}",
            "workload.namespace is required",
        ),
        (
            (
                "installation: x\nworkload: {namespace: w, queue: q}\nprobes: {a: {function: a:b,"
                " schedule: '* * * * *', workload: true, session: {}}}"
            ),
            "set session or workload, not both",
        ),
    ],
)
def test_render_fails_loudly(tmp_path, values, message):
    result = render(tmp_path, values, check=False)
    assert result.returncode != 0 and message in result.stderr
