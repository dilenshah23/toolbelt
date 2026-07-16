"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner


@pytest.fixture()
def runner() -> CliRunner:
    """CLI runner for invoking the toolbelt app."""
    return CliRunner()


def make_frames(
    directory: Path,
    stem: str = "render.",
    ext: str = "exr",
    frames: tuple[int, ...] = (1, 2, 3),
    padding: int = 4,
) -> list[Path]:
    """Create a fake file sequence and return the created paths."""
    paths = []
    for frame in frames:
        path = directory / f"{stem}{frame:0{padding}d}.{ext}"
        path.write_text(f"frame {frame}")
        paths.append(path)
    return paths
