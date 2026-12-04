"""Can a user start a session, and how long does it take?

Inputs (environment):
    CANFAR_URL, CANFAR_TOKEN: Skaha API and the probe account's token (see perfpulse.sessions).
        Unset on a laptop, the saved ``canfar login`` is used.
    SESSION_IMAGE: Public image to launch (no registry credential is sent).
    SESSION_TYPE: ``headless`` (default) or ``notebook``.
    SESSION_CMD, SESSION_ARGS: Headless command; default ``sleep 600``.
    PERFPULSE_PROBE: Set by the chart; names the session, so a leftover is found by name.
"""

from __future__ import annotations

import os
import time
import urllib.error
import urllib.request

from perfpulse import perfpulse
from perfpulse.sessions import DONE, RUNNING, client, launched, sweep, wait

_POLL_SECONDS = 5.0


def _wait_answers(url: str) -> None:
    """Poll ``url`` until it answers HTTP 200: the notebook server is up behind the ingress."""
    while True:
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(_POLL_SECONDS)


@perfpulse
def spawn_session() -> dict[str, float]:
    """Launch one 1-core, 1 GiB session, wait until it is ready, and delete it.

    Ready means Running for a headless session, and Running plus its URL answering for a
    notebook. ``swept_sessions`` counts leftovers of earlier runs found by name: above 0 means
    a run died before its cleanup.
    """
    session = client()
    kind = os.environ.get("SESSION_TYPE", "headless")
    name = f"perfpulse-{os.environ.get('PERFPULSE_PROBE', 'spawn-session')}".lower()
    command = {}
    if kind == "headless":
        command = {
            "cmd": os.environ.get("SESSION_CMD", "sleep"),
            "args": os.environ.get("SESSION_ARGS", "600"),
        }
    swept = sweep(session, name)
    started = time.monotonic()
    image = os.environ["SESSION_IMAGE"]
    with launched(session, name, image, cores=1, ram=1, kind=kind, **command) as session_id:
        created = time.monotonic()
        wait(session, session_id, RUNNING | DONE)
        running = ready = time.monotonic()
        if kind == "notebook":
            _wait_answers(session.info(session_id)[0]["connectURL"])
            ready = time.monotonic()
    return {
        "create_seconds": created - started,
        "running_seconds": running - created,
        "ready_seconds": ready - created,
        "swept_sessions": swept,
    }
