"""CLI tests for ``tb seq``."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from conftest import make_frames
from toolbelt.cli import app


def test_check_reports_missing_frames(runner: CliRunner, tmp_path: Path) -> None:
    make_frames(tmp_path, frames=(1, 2, 5))
    result = runner.invoke(app, ["seq", "check", str(tmp_path)])
    assert result.exit_code == 0
    assert "render.%04d.exr" in result.output
    assert "3-4" in result.output


def test_check_json_output(runner: CliRunner, tmp_path: Path) -> None:
    make_frames(tmp_path, frames=(1, 2, 5))
    result = runner.invoke(app, ["seq", "check", str(tmp_path), "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert len(payload) == 1
    assert payload[0]["sequence"] == "render.%04d.exr"
    assert payload[0]["missing"] == [3, 4]
    assert payload[0]["first"] == 1
    assert payload[0]["last"] == 5


def test_check_strict_exit_codes(runner: CliRunner, tmp_path: Path) -> None:
    make_frames(tmp_path, frames=(1, 2, 3))
    ok = runner.invoke(app, ["seq", "check", str(tmp_path), "--strict"])
    assert ok.exit_code == 0

    (tmp_path / "render.0005.exr").write_text("gap")
    bad = runner.invoke(app, ["seq", "check", str(tmp_path), "--strict"])
    assert bad.exit_code == 1


def test_check_empty_directory(runner: CliRunner, tmp_path: Path) -> None:
    result = runner.invoke(app, ["seq", "check", str(tmp_path)])
    assert result.exit_code == 0
    assert "No file sequences found" in result.output


def test_rename_is_dry_run_by_default(runner: CliRunner, tmp_path: Path) -> None:
    paths = make_frames(tmp_path, frames=(1, 2))
    result = runner.invoke(app, ["seq", "rename", str(tmp_path), "--start", "101"])
    assert result.exit_code == 0
    assert "Dry-run" in result.output
    assert all(path.exists() for path in paths)
    assert not list(tmp_path.glob("toolbelt-undo-*.json"))


def test_rename_apply_and_undo_round_trip(runner: CliRunner, tmp_path: Path) -> None:
    make_frames(tmp_path, frames=(1, 2, 4))
    result = runner.invoke(
        app,
        ["seq", "rename", str(tmp_path), "--start", "101", "--apply"],
    )
    assert result.exit_code == 0
    assert (tmp_path / "render.0101.exr").exists()
    assert (tmp_path / "render.0104.exr").exists()
    assert not (tmp_path / "render.0001.exr").exists()

    manifests = list(tmp_path.glob("toolbelt-undo-*.json"))
    assert len(manifests) == 1
    undo = runner.invoke(app, ["bulk", "undo", str(manifests[0]), "--apply"])
    assert undo.exit_code == 0
    assert (tmp_path / "render.0001.exr").exists()
    assert (tmp_path / "render.0004.exr").exists()
    assert not (tmp_path / "render.0101.exr").exists()


def test_rename_overlapping_shift(runner: CliRunner, tmp_path: Path) -> None:
    make_frames(tmp_path, frames=(1, 2, 3))
    result = runner.invoke(
        app, ["seq", "rename", str(tmp_path), "--start", "2", "--apply"]
    )
    assert result.exit_code == 0
    frames = sorted(path.name for path in tmp_path.glob("*.exr"))
    assert frames == ["render.0002.exr", "render.0003.exr", "render.0004.exr"]


def test_rename_requires_name_when_ambiguous(runner: CliRunner, tmp_path: Path) -> None:
    make_frames(tmp_path, stem="a.", frames=(1, 2))
    make_frames(tmp_path, stem="b.", frames=(1, 2))
    result = runner.invoke(app, ["seq", "rename", str(tmp_path), "--start", "10"])
    assert result.exit_code == 1

    named = runner.invoke(
        app,
        ["seq", "rename", str(tmp_path), "--start", "10", "--name", "a.", "--apply"],
    )
    assert named.exit_code == 0
    assert (tmp_path / "a.0010.exr").exists()
    assert (tmp_path / "b.0001.exr").exists()


def test_rename_no_sequences(runner: CliRunner, tmp_path: Path) -> None:
    result = runner.invoke(app, ["seq", "rename", str(tmp_path), "--start", "1"])
    assert result.exit_code == 1
