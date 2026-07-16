"""Tests for the root CLI application."""

from __future__ import annotations

from typer.testing import CliRunner

from toolbelt import __version__
from toolbelt.cli import app


def test_version_flag(runner: CliRunner) -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_help_lists_all_commands(runner: CliRunner) -> None:
    result = runner.invoke(app, ["-h"])
    assert result.exit_code == 0
    for command in ("seq", "bulk", "watch", "dedup", "logs"):
        assert command in result.output


def test_no_args_shows_help(runner: CliRunner) -> None:
    result = runner.invoke(app, [])
    assert "Usage" in result.output
