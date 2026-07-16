"""Log-file tailing primitives used by ``tb logs tail``."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Iterator
from pathlib import Path


def read_last_lines(path: Path, count: int) -> list[str]:
    """Return the trailing ``count`` lines of a text file.

    Args:
        path: File to read.
        count: Number of lines to keep; non-positive returns an empty list.

    Returns:
        The last lines without trailing newlines.
    """
    if count <= 0:
        return []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        return [line.rstrip("\r\n") for line in deque(handle, maxlen=count)]


def follow_lines(path: Path, interval: float = 0.25) -> Iterator[str]:
    """Yield new lines appended to ``path`` indefinitely.

    Detects truncation and rotation-in-place: when the file shrinks, reading
    restarts from the beginning of the new content.

    Args:
        path: File to follow.
        interval: Seconds to sleep between polls when no data is available.

    Returns:
        An iterator of complete lines without trailing newlines. The start
        position is captured when this function is called, so lines appended
        afterwards are always yielded.
    """
    position = path.stat().st_size

    def _follow() -> Iterator[str]:
        nonlocal position
        buffer = b""
        while True:
            size = path.stat().st_size
            if size < position:
                position = 0
                buffer = b""
            if size > position:
                with path.open("rb") as handle:
                    handle.seek(position)
                    buffer += handle.read()
                    position = handle.tell()
                while b"\n" in buffer:
                    raw, buffer = buffer.split(b"\n", 1)
                    yield raw.decode("utf-8", errors="replace").rstrip("\r")
            else:
                time.sleep(interval)

    return _follow()
