# perfpulse

Synthetic probes for the CANFAR Science Platform. A probe is a plain Python function that
does what a user does (starts a session, copies files to /arc, runs a SWarp coadd) and returns
numbers. perfpulse runs each probe on a schedule and pushes the numbers to Prometheus over
OTLP, where the CANFAR Grafana dashboards read them.

It ships as one container image (`images.opencadc.org/platform/perfpulse`) and one Helm chart
(`chart/`). Session launches go through the [`canfar`](https://github.com/opencadc/canfar)
Python client, so they also test the client and the API users depend on.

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
the deadline and the history. A run either reports every value or none. A probe runs one of
three ways:

- **In process**, in the CronJob pod in the release namespace. For API timings such as
  `vospace_listing`.
- **Workload probe** (`workload: true`): the CronJob runs in the installation's session
  namespace, admitted by Kueue like a user's job, on the session nodes, with /arc mounted the
  way sessions mount it. No Skaha. For spot checks of /arc, /scratch, CPU and disk.
- **Session probe** (`session:`): the CronJob launches a CANFAR headless session through Skaha
  with the `canfar` client. The session runs the same function and prints its values to its
  log; the CronJob reads them back, adds the launch timings and pushes. Sessions cannot reach
  Prometheus, so this hop is the only way out. `session_launch` is the one built-in session
  probe: it measures how long a user waits for a session.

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
`canfar login` when no token or login is set, so this launches and deletes a real session:

```bash
PERFPULSE_SESSION_IMAGE=images.canfar.net/skaha/perfpulse:<tag> PERFPULSE_SESSION_PRIVATE=1 \
  uv run perfpulse perfpulse.probes.skaha:session_launch --dry-run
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
| `PERFPULSE_SESSION_IMAGE` | run the probe in a headless session of this image (e.g. `images.canfar.net/skaha/perfpulse:<tag>`) |
| `PERFPULSE_SESSION_CORES`, `PERFPULSE_SESSION_RAM` | the session's cores and GiB (default 1 each) |
| `PERFPULSE_SESSION_PRIVATE` | `1` sends a registry credential with the launch: `CANFAR_REGISTRY__USERNAME` and `CANFAR_REGISTRY__SECRET`, or a saved `canfar registry login` |
| `PERFPULSE_SESSION_ENV` | JSON object of the session's environment; the session also gets `PERFPULSE_PROBE`, `PERFPULSE_TIMEOUT`, `PERFPULSE_SESSION_CORES` and `PERFPULSE_CREATED` |
| `PERFPULSE_USERNAME`, `PERFPULSE_PASSWORD` | CADC login, traded for a token at `PERFPULSE_LOGIN_URL` (default `https://cadc-west-01.canfar.net/ac/login`) when `CANFAR_TOKEN` is unset |
| `CANFAR_URL`, `CANFAR_TOKEN` | Skaha API (e.g. `https://ws-uv.canfar.net/skaha/v1`) and bearer token, read by the `canfar` client |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Prometheus OTLP receiver base, e.g. `http://prometheus-operated.monitoring.svc:9090/api/v1/otlp` |

## Built-in probes

| Function | Run it as | Measures | Inputs |
|---|---|---|---|
| `perfpulse.probes.skaha:session_launch` | session, 1 core, 1 GiB | how long a user waits for a session (below) | none |
| `perfpulse.probes.storage:vospace_listing` | in process | storage API listing time for /home and /projects | `VOSPACE_HOME_URL`, `VOSPACE_PROJECTS_URL` |
| `perfpulse.probes.storage:arc_scratch_copy` | workload | /arc ↔ /scratch copies: 100 × 1 KB and 1 × 1 GB, both ways, fsynced | `ARC_DIR`, `LARGE_FILE_BYTES` |
| `perfpulse.probes.storage:arc_usage` | workload | bytes and files under /arc home and projects, and filesystem fill | `ARC_ROOT` |
| `perfpulse.probes.node:cpu_benchmark` | workload | single-core sha256 throughput | `CPU_BENCHMARK_BYTES` |
| `perfpulse.probes.node:disk_benchmark` | workload | /scratch write and read throughput | `DISK_BENCHMARK_BYTES` |
| `perfpulse.probes.swarp:swarp_coadd` | workload, 8 cores | a CFIS coadd: copy 8 MEFs to /scratch, cut 20 CCDs with `imcopy`, weighted SWarp | `SWARP_DATA`, `SWARP_THREADS` |

`session_launch` writes:

| Series | From | To |
|---|---|---|
| `session_launch_create_seconds` | the create call | Skaha answers with the session id |
| `session_launch_start_seconds` | the create call | the session's process starts (Kueue admission, scheduling, image pull) |
| `session_launch_done_seconds` | the create call | the session is seen Completed (polled every 5 s) |
| `session_launch_swept_sessions` | | leftovers of earlier runs, found by name and deleted first |

`start_seconds` is measured inside the session from `PERFPULSE_CREATED`, the epoch time the
CronJob took just before the create call. Both clocks are the cluster's. Any other probe run as a
session probe gets the same `create`, `done` and `swept` series under its own name.

`swarp_coadd` is the benchmark from `canfartest`. Stage its inputs once into the directory
`SWARP_DATA` names: `2761252p`, `2761749p`, `2761750p` and `2761763p`, each as
`<id>.fits.fz` and `<id>.weight.fits.fz` (from `vos:cfis/pitcairn` and `vos:cfis/weights`).

## Deploy it

Install one release per installation, in that installation's system namespace. Each entry
under `probes` becomes one CronJob. See [`chart/values.yaml`](chart/values.yaml) for every
setting. Spot checks every 30 minutes, staggered so they don't overlap:

```yaml
installation: canfar-skaha-prod
loginSecret: perfpulse-login   # the probe account's CADC `username` and `password`
env: {CANFAR_URL: https://ws-uv.canfar.net/skaha/v1}
sessionImage: {private: true}  # platform/ is a private Harbor project
workload:
  namespace: canfar-workloads
  queue: cadc-default
  arcClaim: canfar-workloads-production-pvc
  runAsUser: 20004             # the probe account's uid, so it can write its /arc home
  affinity:                    # the session pods' node affinity
    nodeAffinity:
      requiredDuringSchedulingIgnoredDuringExecution:
        nodeSelectorTerms:
          - matchExpressions:
              - {key: skaha.opencadc.org/node-type, operator: NotIn, values: [service-node]}
              - {key: nvidia.com/gpu.count, operator: DoesNotExist}
probes:
  session-launch:
    function: perfpulse.probes.skaha:session_launch
    schedule: "*/15 * * * *"
    timeout: 900
    session: {cores: 1, ram: 1}
  vospace-listing:
    function: perfpulse.probes.storage:vospace_listing
    schedule: "1,31 * * * *"
    env:
      VOSPACE_HOME_URL: https://ws-uv.canfar.net/arc/nodes/home/<probe user>
      VOSPACE_PROJECTS_URL: https://ws-uv.canfar.net/arc/nodes/projects
  arc-copy:
    function: perfpulse.probes.storage:arc_scratch_copy
    schedule: "7,37 * * * *"
    timeout: 1200
    workload: true
    env: {ARC_DIR: /arc/home/<probe user>/perfpulse}
  cpu: {function: perfpulse.probes.node:cpu_benchmark, schedule: "13,43 * * * *", workload: true}
  disk: {function: perfpulse.probes.node:disk_benchmark, schedule: "19,49 * * * *", workload: true}
```

```bash
kubectl -n canfar-system-production create secret generic perfpulse-login \
  --from-literal=username=<user> --from-literal=password=<password>
helm upgrade --install perfpulse chart -n canfar-system-production -f values.yaml
```

Validate the install by running every probe once, one after another:

```bash
helm test perfpulse -n canfar-system-production --timeout 20m
```

Each probe runs as `<key>-test`, with its own series and session name, so a test never touches
the cron runs. A probe that fails but still reports passes: the test checks the wiring, not the
platform. Keep `--timeout` above the slowest probe's `timeout` plus 90 s.

Things to know:

- `loginSecret` is traded for a token on every run, and the same pair is the registry
  credential for a private `sessionImage`. The account needs pull access to that Harbor
  project, or Skaha's session pod fails with `ImagePullBackOff`.
- Skaha allows a user 3 sessions, headless included. Each probe key holds at most one at a
  time (`concurrencyPolicy: Forbid`), so give the probe account no more than 3 session probes.
- A session gets only its probe's `env`, not the release-wide `env`. That env travels in
  Skaha's request URL, so never put a secret in it.
- A session or workload probe's `timeout` covers the queue wait and the image pull as well as
  the run.
- Skaha launches only `images.canfar.net` images. That is a separate Harbor from
  `images.opencadc.org`, so release CI copies each image to the public
  `images.canfar.net/skaha/perfpulse`, the default `sessionImage`. Skaha refuses an image outside
  its catalogue without a registry login (HTTP 400), so the session is launched private with the
  `loginSecret` credential.
- Workload probes get no `authSecret` or `loginSecret`: those live in the release namespace.
  Their Jobs carry Kueue's queue label and restricted-PSA security contexts, and they push
  OTLP from the session namespace.
- Probes kept in another repository ship as an image built `FROM` the perfpulse image, with
  the probe modules copied into `/probes`, which is on `PYTHONPATH`.

## Read the metrics

Every series carries `job="<installation>/perfpulse"` (the perfpulse marker) and
`instance="<probe key>"`. There is no `target_info`. A probe writes one sample per run, so
read it with a range function that spans at least one schedule interval:

```promql
# Seconds until a user's session started, last run
last_over_time(session_launch_start_seconds{job="canfar-skaha-prod/perfpulse", instance="session-launch"}[30m])

# Share of runs that succeeded today
avg_over_time(perfpulse_probe_success{job=~".+/perfpulse"}[1d])
```

The CANFAR dashboards find launch probes by key: name them `session-launch` or
`session-launch-<anything>`.

## Develop and release

```bash
uv sync
uv run ruff check src tests && uv run ruff format --check src tests
uv run pytest
docker build --target test -t perfpulse:test . && docker run --rm perfpulse:test
docker build -t perfpulse:dev . && scripts/pending-fixes.sh perfpulse:dev
```

Commits follow Conventional Commits, and a person merges every pull request.

- **CI** builds the image on current Debian packages, runs the test suite inside it, and fails
  if the image misses any fix it could have (`scripts/pending-fixes.sh`: apt judges Debian
  packages, Trivy judges Python packages; vulnerabilities with no fix don't block). It also
  pushes one run from the image to a real Prometheus to prove the metric contract.
- **Nightly refresh** upgrades `uv.lock`, moves the base images to their current digests and
  records the Debian packages a fresh build gets (`os-packages.txt`). When anything changed it
  opens or updates one `fix(deps): nightly refresh` pull request.
- **release-please** opens a release PR from `main`. Merging it tags `vX.Y.Z`, and the release
  workflow pushes the multi-arch image by digest, tests and gates those exact bytes, then tags,
  attests and signs it, copies it to `images.canfar.net/skaha/perfpulse`, and pushes the signed
  chart to `oci://images.opencadc.org/platform/charts/perfpulse`.
- **Dependabot** only updates the GitHub Actions pins.
