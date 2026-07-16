"""Tests for sequence detection and renumber planning."""

from __future__ import annotations

from pathlib import Path

import pytest

from conftest import make_frames
from toolbelt.core.fsops import two_phase_rename
from toolbelt.core.sequences import (
    RenumberCollisionError,
    detect_sequences,
    format_frame_ranges,
    plan_renumber,
)


def test_detects_padded_sequence_with_gap(tmp_path: Path) -> None:
    make_frames(tmp_path, frames=(1, 2, 4, 5))
    sequences = detect_sequences(tmp_path)
    assert len(sequences) == 1
    seq = sequences[0]
    assert seq.label == "render.%04d.exr"
    assert seq.frames == [1, 2, 4, 5]
    assert seq.missing == [3]
    assert seq.padding == 4
    assert not seq.mixed_padding


def test_detects_unpadded_sequence(tmp_path: Path) -> None:
    make_frames(tmp_path, stem="plate_", ext="jpg", frames=(8, 9, 10, 11), padding=1)
    sequences = detect_sequences(tmp_path)
    assert len(sequences) == 1
    seq = sequences[0]
    assert seq.frames == [8, 9, 10, 11]
    assert seq.padding == 1
    assert not seq.mixed_padding
    assert seq.missing == []


def test_ignores_singletons_and_plain_files(tmp_path: Path) -> None:
    (tmp_path / "readme.txt").write_text("not a sequence")
    (tmp_path / "only.0001.exr").write_text("one frame")
    make_frames(tmp_path, stem="shot.", frames=(1, 2))
    sequences = detect_sequences(tmp_path)
    assert [seq.stem for seq in sequences] == ["shot."]


def test_detects_multiple_sequences(tmp_path: Path) -> None:
    make_frames(tmp_path, stem="a.", frames=(1, 2))
    make_frames(tmp_path, stem="b.", frames=(10, 11, 12))
    sequences = detect_sequences(tmp_path)
    assert [seq.stem for seq in sequences] == ["a.", "b."]


def test_mixed_padding_yields_duplicates(tmp_path: Path) -> None:
    (tmp_path / "a.001.exr").write_text("x")
    (tmp_path / "a.002.exr").write_text("x")
    (tmp_path / "a.1.exr").write_text("x")
    sequences = detect_sequences(tmp_path)
    assert len(sequences) == 1
    seq = sequences[0]
    assert seq.mixed_padding
    assert seq.duplicate_frames == [1]
    assert seq.padding == 1


def test_format_frame_ranges() -> None:
    assert format_frame_ranges([]) == ""
    assert format_frame_ranges([5]) == "5"
    assert format_frame_ranges([1, 2, 3, 7, 10, 11, 12]) == "1-3, 7, 10-12"


def test_plan_renumber_preserves_gaps(tmp_path: Path) -> None:
    make_frames(tmp_path, frames=(1, 2, 4))
    seq = detect_sequences(tmp_path)[0]
    pairs = plan_renumber(seq, start=101)
    new_names = [dst.name for _, dst in pairs]
    assert new_names == ["render.0101.exr", "render.0102.exr", "render.0104.exr"]


def test_plan_renumber_changes_padding(tmp_path: Path) -> None:
    make_frames(tmp_path, frames=(1, 2), padding=4)
    seq = detect_sequences(tmp_path)[0]
    pairs = plan_renumber(seq, start=1, padding=6)
    assert [dst.name for _, dst in pairs] == [
        "render.000001.exr",
        "render.000002.exr",
    ]


def test_plan_renumber_detects_collisions(tmp_path: Path) -> None:
    make_frames(tmp_path, stem="a.", ext="jpg", frames=(1, 2), padding=1)
    seq = detect_sequences(tmp_path)[0]
    (tmp_path / "a.3.jpg").write_text("created after detection")
    with pytest.raises(RenumberCollisionError):
        plan_renumber(seq, start=2)


def test_plan_renumber_allows_overlapping_shift(tmp_path: Path) -> None:
    make_frames(tmp_path, frames=(1, 2, 3))
    seq = detect_sequences(tmp_path)[0]
    pairs = plan_renumber(seq, start=2)
    two_phase_rename(pairs)
    names = sorted(path.name for path in tmp_path.iterdir())
    assert names == ["render.0002.exr", "render.0003.exr", "render.0004.exr"]


def test_two_phase_rename_handles_swaps(tmp_path: Path) -> None:
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("A")
    b.write_text("B")
    two_phase_rename([(a, b), (b, a)])
    assert a.read_text() == "B"
    assert b.read_text() == "A"
