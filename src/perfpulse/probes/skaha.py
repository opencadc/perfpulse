"""How long does a user wait for a session? Run this as a session probe.

``perfpulse.sessions.in_session`` adds ``create_seconds``, ``done_seconds`` and
``swept_sessions``; this function, inside the session, adds ``start_seconds``.

Inputs (environment):
    PERFPULSE_CREATED: Epoch seconds just before the create call, set by ``in_session``.
"""

from __future__ import annotations

import os
import time

from perfpulse import perfpulse


@perfpulse
def session_launch() -> dict[str, float]:
    """Seconds from the create call until this process started in the session.

    Covers Skaha, Kueue admission, scheduling, the image pull and the container start. The
    CronJob's and the session's clocks are both the cluster's, so they agree to well under a
    second.
    """
    return {"start_seconds": time.time() - float(os.environ["PERFPULSE_CREATED"])}
