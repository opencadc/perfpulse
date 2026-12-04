"""How long does a user wait for a session? Run this as a session probe.

The CronJob launches a 1-core, 1 GiB headless session through Skaha with the ``canfar`` client
(``session: {cores: 1, ram: 1}`` in the chart) and adds ``create_seconds``, ``done_seconds``
and ``swept_sessions``. Inside the session this function adds ``start_seconds``.

Inputs (environment):
    PERFPULSE_CREATED: Set by the CronJob side: epoch seconds just before the create call.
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
