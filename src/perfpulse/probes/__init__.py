"""CANFAR probes shipped in the perfpulse image, run as ``perfpulse.probes.<module>:<function>``."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

BLOCK = 1 << 20


def write_random(path: Path, size: int) -> None:
    """Write ``size`` random bytes to ``path``, one reused 1 MiB block at a time."""
    block = os.urandom(BLOCK)
    with path.open("wb") as handle:
        for offset in range(0, size, BLOCK):
            handle.write(block[: size - offset])
        handle.flush()
        os.fsync(handle.fileno())


def drop_cache(path: Path) -> None:
    """Ask the kernel to forget ``path``'s pages, so the next read comes from storage."""
    if hasattr(os, "posix_fadvise"):  # Linux only; a laptop run reads warm
        fd = os.open(path, os.O_RDONLY)
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)


def fresh(path: Path) -> Path:
    """Empty ``path``, removing a dead run's leftovers, and return it."""
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True)
    return path
