"""CLI tests for ``tb bulk``."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from toolbelt.cli import app


def _touch(directory: Path, *names: str) -> list[Path]:
    paths = []
    for name in names:
        path = directory / name
        path.write_text(name)
        paths.append(path)
    return paths


def test_rename_is_dry_run_by_default(runner: CliRunner, tmp_path: Path) -> None:
    _touch(tmp_path, "IMG_001.jpg", "IMG_002.jpg")
    result = runner.invoke(
        app,
        [
            "bulk",
            "rename",
            str(tmp_path),
            "--pattern",
            "^IMG_",
            "--replace",
            "vacation_",
        ],
    )
    assert result.exit_code == 0
    assert "Dry-run" in result.output
    assert (tmp_path / "IMG_001.jpg").exists()
    assert not (tmp_path / "vacation_001.jpg").exists()


def test_rename_apply_and_undo_round_trip(runner: CliRunner, tmp_path: Path) -> None:
    _touch(tmp_path, "IMG_001.jpg", "IMG_002.jpg", "notes.txt")
    result = runner.invoke(
        app,
        [
            "bulk",
            "rename",
            str(tmp_path),
            "--pattern",
            "^IMG_",
            "--replace",
            "vacation_",
            "--apply",
        ],
    )
    assert result.exit_code == 0
    assert (tmp_path / "vacation_001.jpg").exists()
    assert (tmp_path / "vacation_002.jpg").exists()
    assert (tmp_path / "notes.txt").exists()

    manifests = list(tmp_path.glob("toolbelt-undo-*.json"))
    assert len(manifests) == 1
    undo = runner.invoke(app, ["bulk", "undo", str(manifests[0]), "--apply"])
    assert undo.exit_code == 0
    assert (tmp_path / "IMG_001.jpg").exists()
    assert not (tmp_path / "vacation_001.jpg").exists()
    assert not manifests[0].exists()


def test_rename_backreferences(runner: CliRunner, tmp_path: Path) -> None:
    _touch(tmp_path, "2024-01-05_report.txt", "2024-02-10_report.txt")
    result = runner.invoke(
        app,
        [
            "bulk",
            "rename",
            str(tmp_path),
            "--pattern",
            r"^(\d{4})-(\d{2})-(\d{2})_report",
            "--replace",
            r"report_\1\2\3",
            "--apply",
        ],
    )
    assert result.exit_code == 0
    assert (tmp_path / "report_20240105.txt").exists()
    assert (tmp_path / "report_20240210.txt").exists()


def test_rename_collision_aborts(runner: CliRunner, tmp_path: Path) -> None:
    _touch(tmp_path, "a1.txt", "b1.txt")
    result = runner.invoke(
        app,
        [
            "bulk",
            "rename",
            str(tmp_path),
            "--pattern",
            "^[ab]",
            "--replace",
            "c",
            "--apply",
        ],
    )
    assert result.exit_code == 1
    assert (tmp_path / "a1.txt").exists()
    assert (tmp_path / "b1.txt").exists()
    assert not (tmp_path / "c1.txt").exists()


def test_rename_existing_target_aborts(runner: CliRunner, tmp_path: Path) -> None:
    _touch(tmp_path, "draft.txt", "final.txt")
    result = runner.invoke(
        app,
        [
            "bulk",
            "rename",
            str(tmp_path),
            "--pattern",
            "^draft$|^draft",
            "--replace",
            "final",
            "--apply",
        ],
    )
    assert result.exit_code == 1
    assert (tmp_path / "draft.txt").read_text() == "draft.txt"


def test_rename_invalid_regex_is_usage_error(runner: CliRunner, tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        ["bulk", "rename", str(tmp_path), "--pattern", "[", "--replace", "x"],
    )
    assert result.exit_code == 2


def test_move_apply_and_undo_round_trip(runner: CliRunner, tmp_path: Path) -> None:
    src_dir = tmp_path / "incoming"
    src_dir.mkdir()
    dest = tmp_path / "archive"
    _touch(src_dir, "one.log", "two.log", "keep.txt")

    preview = runner.invoke(
        app,
        ["bulk", "move", str(src_dir), "--dest", str(dest), "--glob", "*.log"],
    )
    assert preview.exit_code == 0
    assert "Dry-run" in preview.output
    assert (src_dir / "one.log").exists()
    assert not dest.exists()

    result = runner.invoke(
        app,
        [
            "bulk",
            "move",
            str(src_dir),
            "--dest",
            str(dest),
            "--glob",
            "*.log",
            "--apply",
        ],
    )
    assert result.exit_code == 0
    assert (dest / "one.log").exists()
    assert (dest / "two.log").exists()
    assert (src_dir / "keep.txt").exists()
    assert not (src_dir / "one.log").exists()

    manifests = list(dest.glob("toolbelt-undo-*.json"))
    assert len(manifests) == 1
    undo = runner.invoke(app, ["bulk", "undo", str(manifests[0]), "--apply"])
    assert undo.exit_code == 0
    assert (src_dir / "one.log").exists()
    assert not (dest / "one.log").exists()


def test_move_collision_aborts(runner: CliRunner, tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    dest = tmp_path / "dest"
    src_dir.mkdir()
    dest.mkdir()
    _touch(src_dir, "clash.txt")
    _touch(dest, "clash.txt")
    result = runner.invoke(
        app,
        ["bulk", "move", str(src_dir), "--dest", str(dest), "--apply"],
    )
    assert result.exit_code == 1
    assert (src_dir / "clash.txt").exists()


def test_undo_is_dry_run_by_default(runner: CliRunner, tmp_path: Path) -> None:
    _touch(tmp_path, "x_1.txt")
    runner.invoke(
        app,
        [
            "bulk",
            "rename",
            str(tmp_path),
            "--pattern",
            "^x_",
            "--replace",
            "y_",
            "--apply",
        ],
    )
    manifest = next(tmp_path.glob("toolbelt-undo-*.json"))
    preview = runner.invoke(app, ["bulk", "undo", str(manifest)])
    assert preview.exit_code == 0
    assert "Dry-run" in preview.output
    assert (tmp_path / "y_1.txt").exists()
    assert manifest.exists()


def test_undo_conflict_makes_no_changes(runner: CliRunner, tmp_path: Path) -> None:
    _touch(tmp_path, "a_1.txt", "a_2.txt")
    runner.invoke(
        app,
        [
            "bulk",
            "rename",
            str(tmp_path),
            "--pattern",
            "^a_",
            "--replace",
            "b_",
            "--apply",
        ],
    )
    manifest = next(tmp_path.glob("toolbelt-undo-*.json"))
    (tmp_path / "b_1.txt").unlink()
    result = runner.invoke(app, ["bulk", "undo", str(manifest), "--apply"])
    assert result.exit_code == 1
    assert (tmp_path / "b_2.txt").exists()
    assert not (tmp_path / "a_2.txt").exists()


def test_undo_rejects_non_manifest(runner: CliRunner, tmp_path: Path) -> None:
    bogus = tmp_path / "not-a-manifest.json"
    bogus.write_text('{"foo": 1}')
    result = runner.invoke(app, ["bulk", "undo", str(bogus), "--apply"])
    assert result.exit_code == 1
