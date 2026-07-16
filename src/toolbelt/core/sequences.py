"""File-sequence detection and renumbering.

A sequence is a set of files sharing a stem and extension with a numeric
frame component before the extension, e.g. ``render.0001.exr`` through
``render.0100.exr`` or ``plate_1.jpg`` through ``plate_24.jpg``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

FRAME_RE = re.compile(r"^(?P<stem>.+?)(?P<frame>\d+)\.(?P<ext>[^.]+)$")

DEFAULT_MIN_FRAMES = 2


@dataclass
class Sequence:
    """A detected file sequence within a single directory.

    Attributes:
        directory: Directory containing the sequence.
        stem: Filename portion before the frame number, separator included.
        ext: File extension without the leading dot.
        padding: Common zero-padded width, or 1 when frames are unpadded.
        mixed_padding: True when frame numbers use inconsistent zero-padding.
        frame_files: Mapping of frame number to the filename that provides it.
        duplicate_frames: Frame numbers claimed by more than one file, e.g.
            ``a.001.exr`` and ``a.1.exr`` both resolving to frame 1.
    """

    directory: Path
    stem: str
    ext: str
    padding: int = 1
    mixed_padding: bool = False
    frame_files: dict[int, str] = field(default_factory=dict)
    duplicate_frames: list[int] = field(default_factory=list)

    @property
    def frames(self) -> list[int]:
        """Sorted frame numbers present on disk."""
        return sorted(self.frame_files)

    @property
    def first(self) -> int:
        """Lowest frame number."""
        return self.frames[0]

    @property
    def last(self) -> int:
        """Highest frame number."""
        return self.frames[-1]

    @property
    def missing(self) -> list[int]:
        """Frame numbers absent between the first and last frame."""
        present = set(self.frame_files)
        return [f for f in range(self.first, self.last + 1) if f not in present]

    @property
    def label(self) -> str:
        """Printf-style display name, e.g. ``render.%04d.exr``."""
        return f"{self.stem}%0{self.padding}d.{self.ext}"

    def path_for(self, frame: int) -> Path:
        """Return the on-disk path providing ``frame``."""
        return self.directory / self.frame_files[frame]


def detect_sequences(
    directory: Path, min_frames: int = DEFAULT_MIN_FRAMES
) -> list[Sequence]:
    """Detect file sequences in ``directory`` (non-recursive).

    Args:
        directory: Directory to scan.
        min_frames: Minimum number of frames for a group to count as a
            sequence. Groups below the threshold are ignored.

    Returns:
        Sequences sorted by stem then extension.
    """
    groups: dict[tuple[str, str], list[tuple[int, str, str]]] = {}
    for entry in sorted(directory.iterdir()):
        if not entry.is_file():
            continue
        match = FRAME_RE.match(entry.name)
        if match is None:
            continue
        frame_str = match.group("frame")
        key = (match.group("stem"), match.group("ext"))
        groups.setdefault(key, []).append((int(frame_str), frame_str, entry.name))

    sequences = []
    for (stem, ext), members in sorted(groups.items()):
        if len(members) < min_frames:
            continue
        seq = Sequence(directory=directory, stem=stem, ext=ext)
        widths = set()
        for frame, frame_str, name in members:
            widths.add(len(frame_str))
            if frame in seq.frame_files:
                seq.duplicate_frames.append(frame)
            else:
                seq.frame_files[frame] = name
        seq.padding = widths.pop() if len(widths) == 1 else 1
        if seq.padding == 1 and len(widths) >= 1:
            seq.mixed_padding = any(
                frame_str.startswith("0") and len(frame_str) > 1
                for _, frame_str, _ in members
            )
        seq.duplicate_frames.sort()
        sequences.append(seq)
    return sequences


def format_frame_ranges(frames: list[int]) -> str:
    """Format frame numbers as compact ranges, e.g. ``1-3, 7, 10-12``.

    Args:
        frames: Sorted frame numbers.

    Returns:
        A human-readable range string, empty when ``frames`` is empty.
    """
    if not frames:
        return ""
    parts = []
    start = prev = frames[0]
    for frame in frames[1:]:
        if frame == prev + 1:
            prev = frame
            continue
        parts.append(str(start) if start == prev else f"{start}-{prev}")
        start = prev = frame
    parts.append(str(start) if start == prev else f"{start}-{prev}")
    return ", ".join(parts)


class RenumberCollisionError(Exception):
    """Raised when a renumber plan would overwrite unrelated files."""

    def __init__(self, collisions: list[str]) -> None:
        self.collisions = collisions
        super().__init__(
            "renumber would overwrite files not part of the sequence: "
            + ", ".join(collisions)
        )


def plan_renumber(
    sequence: Sequence, start: int, padding: int | None = None
) -> list[tuple[Path, Path]]:
    """Plan a renumber of ``sequence`` so its first frame becomes ``start``.

    Relative offsets between frames are preserved, so gaps survive the
    renumber instead of being silently closed.

    Args:
        sequence: Sequence to renumber.
        start: New frame number for the first frame.
        padding: New zero-padding width; defaults to the current padding.

    Returns:
        Ordered ``(source, destination)`` pairs. Pairs where the name would
        not change are omitted.

    Raises:
        RenumberCollisionError: If a destination already exists on disk and
            is not itself part of the sequence being renamed.
    """
    pad = sequence.padding if padding is None else padding
    offset = start - sequence.first
    pairs = []
    for frame in sequence.frames:
        new_frame = frame + offset
        new_name = f"{sequence.stem}{new_frame:0{pad}d}.{sequence.ext}"
        src = sequence.path_for(frame)
        dst = sequence.directory / new_name
        if src != dst:
            pairs.append((src, dst))

    sources = {src for src, _ in pairs}
    collisions = [dst.name for _, dst in pairs if dst.exists() and dst not in sources]
    if collisions:
        raise RenumberCollisionError(collisions)
    return pairs
