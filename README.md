# perfpulse

Synthetic probes for the CANFAR Science Platform. A probe is a plain Python function that
does what a user does (starts a session, copies files to /arc, runs a SWarp coadd) and returns
numbers. perfpulse runs each probe on a schedule and pushes the numbers to Prometheus over
OTLP, where the CANFAR Grafana dashboards read them.

It ships as one container image (`images.opencadc.org/platform/perfpulse`) and one Helm chart
(`chart/`). It talks to CANFAR through the [`canfar`](https://github.com/opencadc/canfar)
Python client, so every run also tests the client and the API users depend on.

## How a run works

```mermaid
flowchart LR
  cron[CronJob tick] --> run[perfpulse module:function]
  run -->|in process| fn[probe function]
  run -->|session probe| skaha[canfar client → Skaha]
  skaha --> session[headless session runs the same function]
  session -->|values in its log| run
  run -->|one OTLP push| prom[Prometheus → Mimir → Grafana]
```

One process is one run of one probe: run once, push once, exit. Kubernetes owns the schedule,
the deadline and the history. A run either reports every value or none.

- **In-process probes** run inside the CronJob pod. Use them for API timings
  (`spawn_session`, `vospace_listing`).
- **Session probes** run inside a CANFAR headless session that the CronJob launches with the
  `canfar` client. The session gets what a user's job gets: Skaha, Kueue admission, the image
  pull, /arc and /scratch. It prints its values to its log. The CronJob reads them back, adds
  the session's own timings, and pushes. Sessions cannot reach Prometheus, so this hop is the
  only way out.

## Write a probe

```python
import os
import time
import urllib.request

from perfpulse import perfpulse


@perfpulse
def download_from_vault() -> dict[str, float]:
    started = time.monotonic()
    with urllib.request.urlopen(os.environ["VAULT_URL"]) as response:
        size = len(response.read())
    return {"bytes": size, "seconds": time.monotonic() - started}
```

The rules:

- **No parameters.** Environment variables are a probe's only input.
- **Return** a mapping of `str` keys to `int` or `float` values. Nothing else.
- **Naming.** The function name is the metric name prefix. Key `k` becomes the gauge
  `<function>_<k>`, so this example writes `download_from_vault_bytes` and
  `download_from_vault_seconds`.
- **Keys** are lowercase snake_case. End them in a base unit (`seconds`, `bytes`, `ratio`,
  `bytes_per_second`) or a plural noun (`files`, `sessions`). Type suffixes (`_total`,
  `_count`, …) and other units (`_ms`, `_gib`, `_percent`) are rejected.
- **To fail, raise.** A failed run reports no values.
- **Clean up** in `finally`. A timeout raises inside the probe, so `finally` still runs, even
  past an `except Exception`.
- Don't start threads or create OpenTelemetry providers at import.

Every run also writes `perfpulse_probe_success` (1 or 0) and
`perfpulse_probe_duration_seconds`.

## Run it on your laptop

```bash
uv sync
uv run perfpulse perfpulse.probes.node:cpu_benchmark --dry-run
```

`--dry-run` prints the series instead of pushing them. Probes that call CANFAR use your saved
`canfar login` when `CANFAR_TOKEN` is unset, so this starts and deletes a real session:

```bash
SESSION_IMAGE=images.canfar.net/skaha/caom-utils:latest \
  uv run perfpulse perfpulse.probes.skaha:spawn_session --dry-run
```

To run any probe as a session probe, name the image the session should run:

```bash
PERFPULSE_SESSION_IMAGE=images.canfar.net/platform/perfpulse:<tag> \
PERFPULSE_SESSION_ENV='{"CPU_BENCHMARK_BYTES": "1073741824"}' \
  uv run perfpulse perfpulse.probes.node:cpu_benchmark --dry-run
```

| Exit code | Meaning |
|---|---|
| 0 | the probe succeeded and was reported |
| 1 | it failed and the failure was reported |
| 2 | nothing was reported (bad reference or settings, or the push was rejected) |

### Settings

The chart sets all of these.

| Variable | Meaning |
|---|---|
| `PERFPULSE_INSTALLATION` | installation id, becomes `service.namespace` (required unless `--dry-run`) |
| `PERFPULSE_PROBE` | probe key, becomes `instance` and names the probe's session (default: the function name) |
| `PERFPULSE_TIMEOUT` | seconds before the probe is stopped and reported failed (default 300) |
| `PERFPULSE_SESSION_IMAGE` | run the probe in a headless session of this image (an `images.canfar.net` image) |
| `PERFPULSE_SESSION_CORES`, `PERFPULSE_SESSION_RAM` | the session's cores and GiB (default 1 each) |
| `PERFPULSE_SESSION_PRIVATE` | `1` sends a registry credential with the launch: a saved `canfar registry login`, or `CANFAR_REGISTRY__USERNAME` and `CANFAR_REGISTRY__SECRET` |
| `PERFPULSE_SESSION_ENV` | JSON object of the session's environment; the session also gets `PERFPULSE_PROBE`, `PERFPULSE_TIMEOUT` and `PERFPULSE_SESSION_CORES` |
| `CANFAR_URL`, `CANFAR_TOKEN` | Skaha API (e.g. `https://ws-uv.canfar.net/skaha/v1`) and bearer token, read by the `canfar` client |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Prometheus OTLP receiver base, e.g. `http://prometheus-operated.monitoring.svc:9090/api/v1/otlp` |

## Built-in probes

| Function | Where | Measures | Inputs |
|---|---|---|---|
| `perfpulse.probes.skaha:spawn_session` | in process | session create, Running and ready time (a notebook is ready when its URL answers); leftover sessions swept | `SESSION_IMAGE`, `SESSION_TYPE`, `SESSION_CMD`, `SESSION_ARGS` |
| `perfpulse.probes.storage:vospace_listing` | in process | storage API listing time for /home and /projects | `VOSPACE_HOME_URL`, `VOSPACE_PROJECTS_URL` |
| `perfpulse.probes.storage:arc_scratch_copy` | session | /arc ↔ /scratch copies: 100 × 1 KB and 1 × 1 GB, both ways, fsynced | `ARC_DIR`, `LARGE_FILE_BYTES` |
| `perfpulse.probes.storage:arc_usage` | session | bytes and files under /arc home and projects, and filesystem fill | `ARC_ROOT` |
| `perfpulse.probes.node:cpu_benchmark` | session | single-core sha256 throughput | `CPU_BENCHMARK_BYTES` |
| `perfpulse.probes.node:disk_benchmark` | session | /scratch write and read throughput | `DISK_BENCHMARK_BYTES` |
| `perfpulse.probes.swarp:swarp_coadd` | session | a CFIS coadd: copy 8 MEFs to /scratch, cut 20 CCDs with `imcopy`, weighted SWarp | `SWARP_DATA`, `SWARP_THREADS` |

A session probe also reports `session_start_seconds` (create to first seen Running, polled
every 5 s),
`session_seconds` (create to done) and `swept_sessions`.

`swarp_coadd` is the benchmark from `canfartest`. Stage its inputs once into the directory
`SWARP_DATA` names: `2761252p`, `2761749p`, `2761750p` and `2761763p`, each as
`<id>.fits.fz` and `<id>.weight.fits.fz` (from `vos:cfis/pitcairn` and `vos:cfis/weights`).

## Deploy it

Install one release per installation, in that installation's system namespace. Each entry
under `probes` becomes one CronJob. See [`chart/values.yaml`](chart/values.yaml) for every
setting.

```yaml
installation: canfar-skaha-prod
authSecret: perfpulse-auth   # a Secret with CANFAR_TOKEN, the probe account's token
env: {CANFAR_URL: https://ws-uv.canfar.net/skaha/v1}
probes:
  spawn-notebook:
    function: perfpulse.probes.skaha:spawn_session
    schedule: "*/10 * * * *"
    timeout: 900
    env: {SESSION_TYPE: notebook, SESSION_IMAGE: "images.canfar.net/skaha/<notebook>:<tag>"}
  arc-copy:
    function: perfpulse.probes.storage:arc_scratch_copy
    schedule: "17 * * * *"
    timeout: 1800
    session: {cores: 1, ram: 4}
    env: {ARC_DIR: /arc/projects/<project>/perfpulse}
  swarp:
    function: perfpulse.probes.swarp:swarp_coadd
    schedule: "0 */6 * * *"
    timeout: 3600
    session: {cores: 8, ram: 16}
    env: {SWARP_DATA: /arc/projects/<project>/perfpulse/swarp}
```

```bash
kubectl -n canfar-system create secret generic perfpulse-auth --from-literal=CANFAR_TOKEN=<token>
helm upgrade --install perfpulse chart -n canfar-system -f values.yaml
```

Things to know:

- Skaha allows a user 3 sessions, headless included. Each probe key holds at most one at a
  time (`concurrencyPolicy: Forbid`), so give the probe account no more than 3 probes that
  start sessions (`spawn_session` included) and can overlap.
- A session gets only its probe's `env`, not the release-wide `env`. That env travels in
  Skaha's request URL, so never put a secret in it.
- A session probe's `timeout` covers the queue wait and the image pull as well as the run.
- Skaha launches only `images.canfar.net` images. That host serves the same Harbor as
  `images.opencadc.org`, so the default `sessionImage` is the release image under that name.
- Skaha refuses an image from a private Harbor project, or one it doesn't know, unless the
  launch carries a registry credential. Set `sessionImage.private: true` and add
  `CANFAR_REGISTRY__USERNAME` and `CANFAR_REGISTRY__SECRET` (a Harbor robot account) to
  `authSecret`.
- Probes kept in another repository ship as an image built `FROM` the perfpulse image, with
  the probe modules copied into `/probes`, which is on `PYTHONPATH`.

## Read the metrics

Every series carries `job="<installation>/perfpulse"` (the perfpulse marker) and
`instance="<probe key>"`. There is no `target_info`. A probe writes one sample per run, so
read it with a range function that spans at least one schedule interval:

```promql
# Notebook start time, last run
last_over_time(spawn_session_ready_seconds{job="canfar-skaha-prod/perfpulse", instance="spawn-notebook"}[30m])

# Share of runs that succeeded today
avg_over_time(perfpulse_probe_success{job=~".+/perfpulse"}[1d])
```

## Develop and release

```bash
uv sync
uv run ruff check src tests && uv run ruff format --check src tests
uv run pytest        # the chart tests need helm on PATH
docker build -t perfpulse:dev .
```

Commits follow Conventional Commits. release-please opens a release PR from `main`; merging it
tags `vX.Y.Z`, which builds, signs and pushes the multi-arch image to
`images.opencadc.org/platform/perfpulse` and uploads the chart. CI also proves the metric
contract against a real Prometheus. Dependabot sends one grouped update PR a week and
security fixes as they appear.
