"""Does a real science workflow run well? Coadd 20 CFIS CCDs with SWarp.

Needs SWarp and cfitsio's ``imcopy``, which the perfpulse image carries.

Inputs (environment):
    SWARP_DATA: Directory holding ``<mef>.fits.fz`` and ``<mef>.weight.fits.fz`` for the four
        MEFs below, e.g. ``/arc/projects/<project>/perfpulse/swarp``.
    SCRATCH_DIR: Working directory; default ``/scratch``.
    SWARP_THREADS: Threads for the split and SWarp; default the session's cores, else 1.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from importlib.resources import files
from pathlib import Path

from perfpulse import perfpulse
from perfpulse.probes import fresh

MEFS = ("2761252p", "2761749p", "2761750p", "2761763p")
FIRST_CCD_EXTENSION = 1
CCDS = (
    *(("2761252p", c) for c in (0, 9, 36)),
    *(("2761749p", c) for c in (0, 9, 36)),
    *(("2761750p", c) for c in (4, 5, 6, 7, 8, 13, 14, 15, 16, 17, 37)),
    *(("2761763p", c) for c in (0, 9, 36)),
)


def _run(work: Path, *command: str) -> None:
    done = subprocess.run(command, cwd=work, capture_output=True, text=True, check=False)
    if done.returncode:
        raise RuntimeError(f"{command[0]} exited {done.returncode}: {done.stderr[-500:]}")


def _imcopy(work: Path, mef: str, ccd: int, suffix: str) -> None:
    extension = ccd + FIRST_CCD_EXTENSION
    _run(work, "imcopy", f"{mef}{suffix}.fits.fz[{extension}]", f"{mef}{ccd:02d}{suffix}.fits")


@perfpulse
def swarp_coadd() -> dict[str, float]:
    """Copy the inputs to scratch, cut out the CCDs, and coadd them with weights."""
    data = Path(os.environ["SWARP_DATA"])
    work = Path(os.environ.get("SCRATCH_DIR", "/scratch")) / "perfpulse-swarp"
    threads = int(os.environ.get("SWARP_THREADS") or os.environ.get("PERFPULSE_SESSION_CORES", "1"))
    inputs = [data / f"{mef}{suffix}.fits.fz" for mef in MEFS for suffix in ("", ".weight")]
    fresh(work / "resamp")
    try:
        started = time.monotonic()
        with ThreadPoolExecutor(threads) as pool:
            list(pool.map(lambda p: shutil.copyfile(p, work / p.name), inputs))
        staged = time.monotonic()
        with ThreadPoolExecutor(threads) as pool:
            jobs = [(work, m, c, s) for m, c in CCDS for s in ("", ".weight")]
            list(pool.map(lambda job: _imcopy(*job), jobs))
        split = time.monotonic()
        _run(
            work,
            "SWarp",
            *("-c", str(files("perfpulse.probes") / "cfhtls.swarp")),
            *("-COMBINE_TYPE", "WEIGHTED", "-NTHREADS", str(threads)),
            *("-VERBOSE_TYPE", "QUIET"),
            *("-IMAGEOUT_NAME", "swarp.fits", "-WEIGHTOUT_NAME", "swarp.weight.fits"),
            *(f"{m}{c:02d}.fits" for m, c in CCDS),
        )
        done = time.monotonic()
        return {
            "input_bytes": sum(p.stat().st_size for p in inputs),
            "stage_seconds": staged - started,
            "split_seconds": split - staged,
            "coadd_seconds": done - split,
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)
