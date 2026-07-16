"""Root command-line application for toolbelt.

Installed as both ``toolbelt`` and the short alias ``tb``.
"""

from __future__ import annotations

from typing import Annotated

import typer

from toolbelt import __version__
from toolbelt.commands import bulk, dedup, logs, seq, watch
from toolbelt.console import console

app = typer.Typer(
    name="toolbelt",
    help="Production-honed command-line utilities: sequences, batch ops "
    "with undo, folder watching, dedup, log tailing.",
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)

app.add_typer(seq.app, name="seq")
app.add_typer(bulk.app, name="bulk")
app.add_typer(logs.app, name="logs")
app.command("watch")(watch.watch)
app.command("dedup")(dedup.dedup)


def _show_version(value: bool) -> None:
    if value:
        console.print(f"toolbelt {__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            callback=_show_version,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """Production-honed command-line utilities from 15 years of pipeline work."""


def main() -> None:
    """Console-script entry point for ``toolbelt`` and ``tb``."""
    app()
