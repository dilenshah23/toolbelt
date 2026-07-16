"""Poll-based folder watching built on stdlib snapshots.

No OS-specific file-notification APIs: a snapshot of ``(mtime, size)`` per
file is diffed on every poll, which behaves identically on every platform
and on network shares where inotify-style APIs are unreliable.
"""

from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

ADDED = "added"
MODIFIED = "modified"
DELETED = "deleted"


@dataclass(frozen=True)
class Change:
    """A single observed filesystem change.

    Attributes:
        kind: One of ``added``, ``modified``, or ``deleted``.
        path: Path of the affected file.
    """

    kind: str
    path: Path


class FolderWatcher:
    """Detects file changes in a directory between successive polls.

    Args:
        directory: Directory to watch.
        patterns: Glob patterns matched against file names; a file is
            tracked when it matches any pattern.
        recursive: Descend into subdirectories when True.
    """

    def __init__(
        self,
        directory: Path,
        patterns: tuple[str, ...] = ("*",),
        recursive: bool = True,
    ) -> None:
        self._directory = directory
        self._patterns = patterns or ("*",)
        self._recursive = recursive
        self._snapshot = self._scan()

    def _scan(self) -> dict[Path, tuple[float, int]]:
        snapshot: dict[Path, tuple[float, int]] = {}
        iterator = (
            self._directory.rglob("*") if self._recursive else self._directory.glob("*")
        )
        for path in iterator:
            if not any(fnmatch(path.name, pat) for pat in self._patterns):
                continue
            try:
                if not path.is_file():
                    continue
                stat = path.stat()
            except OSError:
                continue
            snapshot[path] = (stat.st_mtime, stat.st_size)
        return snapshot

    def poll(self) -> list[Change]:
        """Rescan the directory and return changes since the last poll.

        Returns:
            Changes sorted by path, empty when nothing changed.
        """
        current = self._scan()
        previous = self._snapshot
        self._snapshot = current

        changes = []
        for path, sig in current.items():
            if path not in previous:
                changes.append(Change(ADDED, path))
            elif previous[path] != sig:
                changes.append(Change(MODIFIED, path))
        changes.extend(
            Change(DELETED, path) for path in previous if path not in current
        )
        changes.sort(key=lambda change: str(change.path))
        return changes
