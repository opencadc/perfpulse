# Session probes go through the canfar client

## Context

perfpulse measures what a CANFAR user sees. Its first Python version spoke Skaha's HTTP API
with `urllib`, and ran storage and benchmark probes as Kueue Jobs it built itself in the
session namespace (node selector, LocalQueue label, the /arc claim and its `subPath`). Both
copied platform details that the `canfar` client and Skaha already own, and neither tested the
path users take.

## Decision

- Every CANFAR call goes through the `canfar` Python client (`perfpulse.sessions`). It reads
  `CANFAR_URL` and `CANFAR_TOKEN` in a CronJob, or the saved `canfar login` on a laptop.
- A probe that needs a session's environment is a **session probe**. Its CronJob launches a
  headless session that runs `perfpulse <module>:<function> --dry-run` in the perfpulse image,
  waits for it to finish, reads the printed series from the session log, adds
  `session_start_seconds`, `session_seconds` and `swept_sessions`, and pushes. Sessions cannot
  reach Prometheus, so the CronJob does the push.
- **Names and cleanup:** each probe key names its session `perfpulse-<probe key>`. Before
  creating, the probe deletes any session of its user with that name. It deletes its own
  session in `finally`. A run killed before cleanup leaks at most one session, which the next
  run sweeps and counts in `swept_sessions`. This matters because Skaha allows a user 3
  sessions, headless included.

## Consequences

- Session probes exercise the client, Skaha, Kueue admission, the image pull, /arc and
  /scratch on every run. A failure there is a measurement, not a probe bug.
- The chart no longer needs the session namespace, its LocalQueue, node pool or /arc claim.
- Per-node benchmarks are gone: a session cannot choose its node, and Skaha does not report
  it.
- Session images must come from `images.canfar.net` (Skaha answers HTTP 400 otherwise).
- The client's `SessionRequestError` message names only the exception type. perfpulse
  re-raises it with Skaha's status and body so a refused create says why.
