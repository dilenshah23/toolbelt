"""``tb logs`` — log-file helpers."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated

import typer
from rich.text import Text

from toolbelt.console import console
from toolbelt.core.tailer import follow_lines, read_last_lines

app = typer.Typer(no_args_is_help=True, help="Log-file helpers.")

LEVEL_STYLES = (
    (re.compile(r"\b(ERROR|CRITICAL|FATAL)\b", re.IGNORECASE), "bold red"),
    (re.compile(r"\b(WARN|WARNING)\b", re.IGNORECASE), "yellow"),
    (re.compile(r"\bINFO\b", re.IGNORECASE), "cyan"),
    (re.compile(r"\b(DEBUG|TRACE)\b", re.IGNORECASE), "dim"),
)
HIGHLIGHT_STYLE = "bold reverse"


@app.command("tail")
def tail(
    file: Annotated[
        Path,
        typer.Argument(exists=True, dir_okay=False, help="Log file to tail."),
    ],
    lines: Annotated[
        int,
        typer.Option("--lines", "-n", min=0, help="Initial lines to print."),
    ] = 10,
    grep: Annotated[
        str | None,
        typer.Option("--grep", "-g", help="Only show lines matching this regex."),
    ] = None,
    highlight: Annotated[
        str | None,
        typer.Option("--highlight", "-H", help="Emphasize matches of this regex."),
    ] = None,
    follow: Annotated[
        bool,
        typer.Option(
            "--follow/--no-follow",
            "-f",
            help="Keep reading as the file grows; handles truncation.",
        ),
    ] = True,
    interval: Annotated[
        float,
        typer.Option("--interval", min=0.01, help="Poll interval in seconds."),
    ] = 0.25,
) -> None:
    """Tail a log file with level coloring, filtering, and highlighting."""
    grep_re = _compile(grep)
    highlight_re = _compile(highlight)

    for line in read_last_lines(file, lines):
        _emit(line, grep_re, highlight_re)
    if not follow:
        return
    try:
        for line in follow_lines(file, interval=interval):
            _emit(line, grep_re, highlight_re)
    except KeyboardInterrupt:
        pass


def _compile(pattern: str | None) -> re.Pattern[str] | None:
    """Compile an optional user regex, mapping errors to a usage failure."""
    if pattern is None:
        return None
    try:
        return re.compile(pattern)
    except re.error as exc:
        raise typer.BadParameter(f"invalid regex: {exc}") from exc


def _emit(
    line: str,
    grep_re: re.Pattern[str] | None,
    highlight_re: re.Pattern[str] | None,
) -> None:
    """Print one line with level coloring and optional highlighting."""
    if grep_re is not None and grep_re.search(line) is None:
        return
    text = Text(line)
    for level_re, style in LEVEL_STYLES:
        if level_re.search(line) is not None:
            text.stylize(style)
            break
    if highlight_re is not None:
        text.highlight_regex(highlight_re.pattern, HIGHLIGHT_STYLE)
    console.print(text)
