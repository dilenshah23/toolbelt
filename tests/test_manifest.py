"""Tests for undo manifest serialization and planning."""

from __future__ import annotations

from pathlib import Path

import pytest

from toolbelt.core.manifest import (
    Operation,
    UndoConflictError,
    load_manifest,
    new_manifest,
    plan_undo,
    write_manifest,
)


def test_write_and_load_round_trip(tmp_path: Path) -> None:
    manifest = new_manifest("bulk rename", tmp_path)
    manifest.operations.append(
        Operation(op="rename", src=str(tmp_path / "a.txt"), dst=str(tmp_path / "b.txt"))
    )
    path = write_manifest(manifest, tmp_path)
    assert path.exists()

    loaded = load_manifest(path)
    assert loaded.command == "bulk rename"
    assert loaded.root == str(tmp_path.resolve())
    assert len(loaded.operations) == 1
    assert loaded.operations[0].op == "rename"


def test_load_rejects_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{not json")
    with pytest.raises(ValueError, match="not valid JSON"):
        load_manifest(path)


def test_load_rejects_foreign_json(tmp_path: Path) -> None:
    path = tmp_path / "other.json"
    path.write_text('{"name": "something else"}')
    with pytest.raises(ValueError, match="not a toolbelt undo manifest"):
        load_manifest(path)


def test_plan_undo_reverses_in_reverse_order(tmp_path: Path) -> None:
    first = tmp_path / "one.txt"
    second = tmp_path / "two.txt"
    first_moved = tmp_path / "one.moved"
    second_moved = tmp_path / "two.moved"
    first_moved.write_text("1")
    second_moved.write_text("2")

    manifest = new_manifest("bulk move", tmp_path)
    manifest.operations = [
        Operation(op="move", src=str(first), dst=str(first_moved)),
        Operation(op="move", src=str(second), dst=str(second_moved)),
    ]
    pairs = plan_undo(manifest)
    assert pairs == [(second_moved, second), (first_moved, first)]


def test_plan_undo_conflicts(tmp_path: Path) -> None:
    src = tmp_path / "original.txt"
    dst = tmp_path / "renamed.txt"
    manifest = new_manifest("bulk rename", tmp_path)
    manifest.operations = [Operation(op="rename", src=str(src), dst=str(dst))]

    with pytest.raises(UndoConflictError, match="no longer exists"):
        plan_undo(manifest)

    dst.write_text("moved")
    src.write_text("occupied")
    with pytest.raises(UndoConflictError, match="already exists"):
        plan_undo(manifest)
