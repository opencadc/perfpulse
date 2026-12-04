# Session launches go through the canfar client; spot checks run as Kueue Jobs

## Context

perfpulse measures what a CANFAR user sees. Its first Python version spoke Skaha's HTTP API
with `urllib`, so the launch it timed was not the path users take, and the client they use was
never tested. Storage and benchmark probes ran as Kueue Jobs in the session namespace.

Running those spot checks inside Skaha sessions as well was tried: it tests nothing more than
the launch probe already does, adds a session's start time to every reading, spends the probe
account's 3 sessions, and makes every check depend on Harbor pull access for that account.

## Decision

- **Launches go through Skaha.** Every Skaha call goes through the `canfar` Python client
  (`perfpulse.sessions`). The client reads `CANFAR_URL` and a token: `CANFAR_TOKEN`, or one
  traded at login for the probe account's CADC username and password (`loginSecret`), or the
  saved `canfar login` on a laptop.
- A **session probe** launches a headless session that runs `perfpulse <module>:<function>
  --dry-run` in the perfpulse image, waits until it is done, reads the printed series from the
  session log, adds `create_seconds`, `done_seconds` and `swept_sessions`, and pushes.
  Sessions cannot reach Prometheus, so the CronJob does the push. `session_launch` is the
  built-in one: inside the session it reports `start_seconds` from `PERFPULSE_CREATED`, the
  time the CronJob took just before the create call.
- **Spot checks skip Skaha.** /arc, /scratch, CPU, disk and SWarp checks are **workload
  probes**: CronJobs in the session namespace with the LocalQueue label, the session pods'
  node affinity and the /arc claim and `subPath`, every 15 to 30 minutes.
- **Names and cleanup:** each probe key names its session `perfpulse-<probe key>`. Before
  creating, the probe deletes any session of its user with that name. It deletes its own
  session in `finally`. A run killed before cleanup leaks at most one session, which the next
  run sweeps and counts in `swept_sessions`.

## Consequences

- The launch probe exercises the client, Skaha, Kueue admission, scheduling and the image pull
  on every run. A failure there is a measurement, not a probe bug.
- The chart again carries the session namespace, LocalQueue, node affinity and /arc claim, for
  workload probes. Per-node benchmarks stay gone: one Job lands where Kueue puts it.
- Session images must come from `images.canfar.net` (Skaha answers HTTP 400 otherwise). The
  chart deploys from `images.opencadc.org`, a separate Harbor; the session image is a copy in the
  private `images.canfar.net/ephemeral` project, launched with the probe account's credential.
- The client's `SessionRequestError` message names only the exception type. perfpulse
  re-raises it with Skaha's status and body so a refused create says why.
