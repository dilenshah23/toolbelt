"""Tests for ``tb logs tail`` and the tailing core."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from toolbelt.cli import app
from toolbelt.core.tailer import follow_lines, read_last_lines

SAMPLE = """\
2026-01-01 INFO service started
2026-01-01 DEBUG loading config
2026-01-01 WARNING disk usage at 85%
2026-01-01 ERROR connection refused
2026-01-01 INFO retrying
"""


def _write_log(tmp_path: Path) -> Path:
    path = tmp_path / "app.log"
    path.write_text(SAMPLE)
    return path


def test_read_last_lines(tmp_path: Path) -> None:
    path = _write_log(tmp_path)
    assert read_last_lines(path, 2) == [
        "2026-01-01 ERROR connection refused",
        "2026-01-01 INFO retrying",
    ]
    assert len(read_last_lines(path, 100)) == 5
    assert read_last_lines(path, 0) == []


def test_follow_lines_yields_appended_and_handles_truncation(
    tmp_path: Path,
) -> None:
    path = tmp_path / "grow.log"
    path.write_text("existing\n")
    gen = follow_lines(path, interval=0.01)

    with path.open("a") as handle:
        handle.write("appended one\n")
    assert next(gen) == "appended one"

    path.write_text("fresh\n")
    assert next(gen) == "fresh"


def test_tail_prints_lines(runner: CliRunner, tmp_path: Path) -> None:
    path = _write_log(tmp_path)
    result = runner.invoke(app, ["logs", "tail", str(path), "--no-follow"])
    assert result.exit_code == 0
    assert "service started" in result.output
    assert "connection refused" in result.output


def test_tail_respects_line_count(runner: CliRunner, tmp_path: Path) -> None:
    path = _write_log(tmp_path)
    result = runner.invoke(app, ["logs", "tail", str(path), "-n", "1", "--no-follow"])
    assert result.exit_code == 0
    assert "retrying" in result.output
    assert "service started" not in result.output


def test_tail_grep_filters(runner: CliRunner, tmp_path: Path) -> None:
    path = _write_log(tmp_path)
    result = runner.invoke(
        app,
        ["logs", "tail", str(path), "--grep", "ERROR", "--no-follow"],
    )
    assert result.exit_code == 0
    assert "connection refused" in result.output
    assert "service started" not in result.output


def test_tail_highlight_keeps_content(runner: CliRunner, tmp_path: Path) -> None:
    path = _write_log(tmp_path)
    result = runner.invoke(
        app,
        ["logs", "tail", str(path), "--highlight", "disk", "--no-follow"],
    )
    assert result.exit_code == 0
    assert "disk usage" in result.output


def test_tail_invalid_regex_is_usage_error(runner: CliRunner, tmp_path: Path) -> None:
    path = _write_log(tmp_path)
    result = runner.invoke(
        app, ["logs", "tail", str(path), "--grep", "[", "--no-follow"]
    )
    assert result.exit_code == 2
