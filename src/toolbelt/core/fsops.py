"""Shared filesystem operations."""

from __future__ import annotations

import uuid
from pathlib import Path


def two_phase_rename(pairs: list[tuple[Path, Path]]) -> None:
    """Apply rename pairs safely, even when sources and targets overlap.

    All sources are first renamed to unique temporary names, then to their
    final names. This makes overlapping batches safe, e.g. shifting a frame
    range onto currently-occupied names or swapping two file names.

    Args:
        pairs: Ordered ``(source, destination)`` pairs to apply.
    """
    token = uuid.uuid4().hex[:8]
    staged = []
    for index, (src, dst) in enumerate(pairs):
        tmp = src.with_name(f".tb-{token}-{index}")
        src.rename(tmp)
        staged.append((tmp, dst))
    for tmp, dst in staged:
        tmp.rename(dst)
