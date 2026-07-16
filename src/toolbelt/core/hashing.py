"""Duplicate-file detection via size prefilter and SHA-256 hashing."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

CHUNK_SIZE = 1024 * 1024


@dataclass
class DuplicateGroup:
    """Files sharing identical content.

    Attributes:
        digest: SHA-256 hex digest of the shared content.
        size: File size in bytes.
        files: Paths sorted lexicographically; the first entry is treated
            as the keeper by ``tb dedup --delete``.
    """

    digest: str
    size: int
    files: list[Path]

    @property
    def wasted_bytes(self) -> int:
        """Bytes recoverable by keeping only one copy."""
        return self.size * (len(self.files) - 1)


def sha256_file(path: Path, chunk_size: int = CHUNK_SIZE) -> str:
    """Compute the SHA-256 digest of a file without loading it whole.

    Args:
        path: File to hash.
        chunk_size: Read size per iteration in bytes.

    Returns:
        Hex digest string.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def find_duplicates(
    root: Path, recursive: bool = True, include_empty: bool = False
) -> list[DuplicateGroup]:
    """Find files with identical content under ``root``.

    Files are grouped by size first so only candidate groups pay the cost
    of a full SHA-256 pass.

    Args:
        root: Directory to scan.
        recursive: Descend into subdirectories when True.
        include_empty: Include zero-byte files, which are all trivially
            identical to each other.

    Returns:
        Duplicate groups sorted by wasted bytes, largest first.
    """
    by_size: dict[int, list[Path]] = {}
    iterator = root.rglob("*") if recursive else root.glob("*")
    for path in iterator:
        if not path.is_file():
            continue
        size = path.stat().st_size
        if size == 0 and not include_empty:
            continue
        by_size.setdefault(size, []).append(path)

    groups = []
    for size, candidates in by_size.items():
        if len(candidates) < 2:
            continue
        by_digest: dict[str, list[Path]] = {}
        for path in candidates:
            by_digest.setdefault(sha256_file(path), []).append(path)
        for digest, files in by_digest.items():
            if len(files) >= 2:
                groups.append(
                    DuplicateGroup(digest=digest, size=size, files=sorted(files))
                )
    groups.sort(key=lambda g: g.wasted_bytes, reverse=True)
    return groups
