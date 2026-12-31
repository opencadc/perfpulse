## Agent skills

### Issue tracker

Issues and PRDs are tracked in Jira project `CADC` through the attached Atlassian Rovo MCP. Create one `Story` per PRD and `Sub-Task` issues for the actual tasks. See `docs/agents/issue-tracker.md`.

### Triage labels

Use Jira workflow statuses for state, not triage labels. Assign created issues to Shiny Brar. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context repo: read root `CONTEXT.md` and `docs/adr/` when present. See `docs/agents/domain.md`.

## Learned User Preferences

- Prefers ambitious structural simplification over accepting incidental complexity when tests pass.
- Implements changes with TDD vertical slices; tests exercise public interfaces, not implementation details.
- Prefers deleting unused runtime config and orphan modules over keeping phantom switches.
- Uses Grafana as the primary evidence surface; the CANFAR dashboards live in `opencadc/science-platform` under `helm/dashboards/`, not here.
- Every call to CANFAR goes through the `canfar` client (`perfpulse.sessions`), so perfpulse also tests the client users run.
- Do not deploy or run ad-hoc containers in the target cluster unless explicitly asked; validate locally first.
- Prefers step-by-step cluster recovery with explicit approval between destructive or state-changing kubectl steps.

## Learned Workspace Facts

- Local verification: `uv run ruff check src tests && uv run pytest`. CI runs the suite inside the built image (`docker build --target test`).
- Release: a person merges the release-please PR; `cd.release.image.yml` pushes by digest, tests that digest, then tags and signs it and pushes the signed chart to `oci://images.opencadc.org/platform/charts`. `renovate.yml` runs self-hosted Renovate nightly as a GitHub App (secrets `RENOVATE_APP_ID`/`RENOVATE_APP_PRIVATE_KEY`) and keeps one grouped `fix(deps)` PR; lock file maintenance cannot share a branch with other updates, so a post-upgrade `uv lock --upgrade` refreshes `uv.lock`; Harbor dropped its ChartMuseum API (`/chartrepo` answers 405).
- A probe is a `@perfpulse` function; the chart runs `perfpulse <module>:<function>` once per CronJob tick. Metric names are `<function>_<key>`; every series carries `job="<installation>/perfpulse"`; built-ins are `perfpulse_probe_success` and `perfpulse_probe_duration_seconds`.
- The OTLP resource is exactly `service.namespace`, `service.name`, `service.instance.id` (built with `Resource(...)`, not `Resource.create`), so Prometheus writes no `target_info`. `MeterProvider.force_flush` returns True on a failed push, so `_push` calls the exporter directly.
- The OTel SDK's after-fork hook for a live `MeterProvider` deadlocks a forked child. The runner forks before OTel is loaded; tests run `gc.collect()` before each test for the same reason.
- OTLP export goes to Prometheus's native receiver at `http://prometheus-operated.monitoring.svc:9090/api/v1/otlp` (`:4318` is closed); queries go through Mimir at `mimir-distributed-gateway.monitoring.svc/prometheus`.
- Push images only to `images.opencadc.org/platform/perfpulse` (public); the chart deploys from there. Skaha launches only `images.canfar.net` images (HTTP 400 otherwise), and it is a separate Harbor (no `platform` project there), so release CI copies each image to the public `images.canfar.net/skaha/perfpulse` (repo secrets `CANFAR_HARBOR_USERNAME`/`CANFAR_HARBOR_SECRET`), the default session image. Skaha answers HTTP 400 for an image outside its catalogue without `X-Skaha-Registry-Auth`, so the session launches private with the `loginSecret` credential (verified 2026-12-07: create to Completed in 40 s).
- Sessions get env with spaces intact, `/scratch`, `/arc`, `HOME=/arc/home/<user>`, and their stdout/stderr through `GET /session/{id}?view=logs` after they complete.
- The `canfar` client caps its HTTP timeout at 300 s, and its `SessionRequestError` message names only the exception type, so `perfpulse.sessions.launched` re-raises with Skaha's status and body.
- Skaha bearer tokens do not expire. Intermittent session-create HTTP 404 with a GMS `resource-caps` registry lookup failure is platform-side.
- Skaha allows each user 3 sessions, headless included; a session probe sweeps its own leftover by name before creating one.
- The CADC login is `POST https://cadc-west-01.canfar.net/ac/login` (form `username`, `password`; plain-text token). `ws-cadc.canfar.net/ac/login` answers 404. The same pair works as Skaha's registry credential (`X-Skaha-Registry-Auth`), but the account also needs pull access to the image's Harbor project or the session pod sits in `ImagePullBackOff`.
- On canfar prod, sessions run in `canfar-workloads` with LocalQueue `cadc-default`, /arc from claim `canfar-workloads-production-pvc` subPath `cavern`, node affinity excluding `skaha.opencadc.org/node-type=service-node` and GPU nodes, and the user's uid (probe account `cadcauthtest1` is uid 20004). Workload probe CronJobs there are allowed and push OTLP to `prometheus-operated.monitoring` fine.
