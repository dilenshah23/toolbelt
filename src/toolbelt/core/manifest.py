"""Undo manifests for destructive file operations.

Every applied ``seq rename``, ``bulk rename``, and ``bulk move`` writes a
JSON manifest next to the operation. ``tb bulk undo <manifest>`` replays the
recorded operations in reverse.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import toolbelt

MANIFEST_PREFIX = "toolbelt-undo-"


@dataclass
class Operation:
    """A single recorded file operation.

    Attributes:
        op: Operation kind, ``rename`` or ``move``.
        src: Absolute path before the operation.
        dst: Absolute path after the operation.
    """

    op: str
    src: str
    dst: str


@dataclass
class Manifest:
    """A recorded batch of file operations that can be reversed.

    Attributes:
        command: The toolbelt command that produced the manifest.
        created_at: ISO-8601 UTC timestamp.
        root: Directory the operation ran against.
        tool_version: toolbelt version that wrote the manifest.
        operations: Recorded operations in application order.
    """

    command: str
    created_at: str
    root: str
    tool_version: str = toolbelt.__version__
    operations: list[Operation] = field(default_factory=list)


class UndoConflictError(Exception):
    """Raised when a manifest cannot be reversed cleanly."""

    def __init__(self, conflicts: list[str]) -> None:
        self.conflicts = conflicts
        super().__init__("cannot undo: " + "; ".join(conflicts))


def new_manifest(command: str, root: Path) -> Manifest:
    """Create an empty manifest for ``command`` operating on ``root``."""
    return Manifest(
        command=command,
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        root=str(root.resolve()),
    )


def write_manifest(manifest: Manifest, directory: Path) -> Path:
    """Write ``manifest`` as JSON into ``directory``.

    Args:
        manifest: Manifest to serialize.
        directory: Directory receiving the manifest file.

    Returns:
        Path of the written manifest.
    """
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    path = directory / f"{MANIFEST_PREFIX}{stamp}.json"
    path.write_text(json.dumps(asdict(manifest), indent=2), encoding="utf-8")
    return path


def load_manifest(path: Path) -> Manifest:
    """Load a manifest previously written by :func:`write_manifest`.

    Args:
        path: Manifest file path.

    Returns:
        The parsed manifest.

    Raises:
        ValueError: If the file is not a toolbelt manifest.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or "operations" not in data:
        raise ValueError(f"{path} is not a toolbelt undo manifest")
    operations = [Operation(**op) for op in data.pop("operations")]
    return Manifest(**data, operations=operations)


def plan_undo(manifest: Manifest) -> list[tuple[Path, Path]]:
    """Plan the reversal of ``manifest``.

    Args:
        manifest: Manifest to reverse.

    Returns:
        Ordered ``(current_path, restored_path)`` pairs.

    Raises:
        UndoConflictError: If any recorded destination is missing or any
            original path is already occupied. Nothing is moved when this
            is raised.
    """
    pairs = []
    conflicts = []
    for op in reversed(manifest.operations):
        src = Path(op.src)
        dst = Path(op.dst)
        if not dst.exists():
            conflicts.append(f"{dst} no longer exists")
        if src.exists():
            conflicts.append(f"{src} already exists")
        pairs.append((dst, src))
    if conflicts:
        raise UndoConflictError(conflicts)
    return pairs


def execute_undo(pairs: list[tuple[Path, Path]]) -> None:
    """Apply undo pairs, creating parent directories as needed.

    Args:
        pairs: Pairs produced by :func:`plan_undo`.
    """
    for current, restored in pairs:
        restored.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(current), str(restored))
