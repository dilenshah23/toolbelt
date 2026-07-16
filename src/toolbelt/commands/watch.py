"""``tb watch`` — run a command when files in a directory change."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from typing import Annotated

import typer

from toolbelt.console import console
from toolbelt.core.watcher import Change, FolderWatcher


def watch(
    directory: Annotated[
        Path,
        typer.Argument(exists=True, file_okay=False, help="Directory to watch."),
    ],
    run: Annotated[
        str,
        typer.Option(
            "--run",
            "-r",
            help="Shell command executed after changes settle. The changed "
            "paths are exposed as TOOLBELT_CHANGES (newline-separated) and "
            "TOOLBELT_CHANGE_COUNT environment variables.",
        ),
    ],
    interval: Annotated[
        float,
        typer.Option("--interval", "-i", min=0.01, help="Poll interval in seconds."),
    ] = 1.0,
    debounce: Annotated[
        float,
        typer.Option(
            "--debounce",
            "-d",
            min=0.0,
            help="Quiet period in seconds before the command fires.",
        ),
    ] = 0.5,
    glob: Annotated[
        list[str] | None,
        typer.Option(
            "--glob",
            "-g",
            help="Only react to file names matching this glob (repeatable).",
        ),
    ] = None,
    recursive: Annotated[
        bool,
        typer.Option("--recursive/--no-recursive", help="Watch subdirectories."),
    ] = True,
    max_triggers: Annotated[
        int,
        typer.Option(
            "--max-triggers",
            min=0,
            help="Stop after this many triggers; 0 means run until Ctrl+C.",
        ),
    ] = 0,
) -> None:
    """Poll a directory and run a command when files change (stdlib polling,
    so it also works on network shares where inotify-style APIs fail)."""
    patterns = tuple(glob) if glob else ("*",)
    watcher = FolderWatcher(directory, patterns=patterns, recursive=recursive)
    console.print(
        f"Watching [bold]{directory}[/bold] "
        f"(patterns: {', '.join(patterns)}) — Ctrl+C to stop."
    )

    pending: list[Change] = []
    last_change = 0.0
    triggers = 0
    try:
        while True:
            time.sleep(interval)
            changes = watcher.poll()
            if changes:
                pending.extend(changes)
                last_change = time.monotonic()
            if pending and time.monotonic() - last_change >= debounce:
                _trigger(run, pending)
                pending = []
                triggers += 1
                if max_triggers and triggers >= max_triggers:
                    break
    except KeyboardInterrupt:
        console.print("Stopped.")


def _trigger(command: str, changes: list[Change]) -> None:
    """Report the batched changes and run the user command once."""
    for change in changes:
        console.print(f"[dim]{change.kind}: {change.path}[/dim]")
    env = os.environ.copy()
    env["TOOLBELT_CHANGES"] = "\n".join(str(c.path) for c in changes)
    env["TOOLBELT_CHANGE_COUNT"] = str(len(changes))
    result = subprocess.run(command, shell=True, env=env)
    style = "green" if result.returncode == 0 else "red"
    console.print(f"[{style}]command exited with code {result.returncode}[/{style}]")
