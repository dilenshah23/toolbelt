"""Tests for ``tb dedup`` and the hashing core."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from toolbelt.cli import app
from toolbelt.core.hashing import find_duplicates, sha256_file

HELLO_SHA256 = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"


def test_sha256_file_known_digest(tmp_path: Path) -> None:
    path = tmp_path / "hello.txt"
    path.write_bytes(b"hello")
    assert sha256_file(path) == HELLO_SHA256


def test_find_duplicates_across_subdirectories(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("hello")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.txt").write_text("hello")
    (tmp_path / "c.txt").write_text("world")
    (tmp_path / "d.txt").write_text("hello world!")

    groups = find_duplicates(tmp_path)
    assert len(groups) == 1
    assert groups[0].size == 5
    assert groups[0].wasted_bytes == 5
    assert [path.name for path in groups[0].files] == ["a.txt", "b.txt"]


def test_same_size_different_content_not_grouped(tmp_path: Path) -> None:
    (tmp_path / "e.txt").write_text("aaaa")
    (tmp_path / "f.txt").write_text("bbbb")
    assert find_duplicates(tmp_path) == []


def test_empty_files_skipped_unless_requested(tmp_path: Path) -> None:
    (tmp_path / "empty1.txt").write_text("")
    (tmp_path / "empty2.txt").write_text("")
    assert find_duplicates(tmp_path) == []
    groups = find_duplicates(tmp_path, include_empty=True)
    assert len(groups) == 1
    assert groups[0].size == 0


def test_non_recursive_scan(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("same")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.txt").write_text("same")
    assert find_duplicates(tmp_path, recursive=False) == []


def test_cli_json_output(runner: CliRunner, tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("hello")
    (tmp_path / "b.txt").write_text("hello")
    result = runner.invoke(app, ["dedup", str(tmp_path), "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert len(payload) == 1
    assert payload[0]["digest"] == HELLO_SHA256
    assert len(payload[0]["files"]) == 2


def test_cli_table_summary(runner: CliRunner, tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("hello")
    (tmp_path / "b.txt").write_text("hello")
    result = runner.invoke(app, ["dedup", str(tmp_path)])
    assert result.exit_code == 0
    assert "1 duplicate groups" in result.output


def test_cli_no_duplicates(runner: CliRunner, tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("one")
    result = runner.invoke(app, ["dedup", str(tmp_path)])
    assert result.exit_code == 0
    assert "No duplicates found" in result.output


def test_cli_delete_requires_confirmation(runner: CliRunner, tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("hello")
    (tmp_path / "b.txt").write_text("hello")
    result = runner.invoke(app, ["dedup", str(tmp_path), "--delete"], input="n\n")
    assert result.exit_code == 1
    assert (tmp_path / "b.txt").exists()


def test_cli_delete_with_yes_keeps_first(runner: CliRunner, tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("hello")
    (tmp_path / "b.txt").write_text("hello")
    result = runner.invoke(app, ["dedup", str(tmp_path), "--delete", "--yes"])
    assert result.exit_code == 0
    assert (tmp_path / "a.txt").exists()
    assert not (tmp_path / "b.txt").exists()
