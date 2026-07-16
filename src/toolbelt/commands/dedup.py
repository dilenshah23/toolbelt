"""``tb dedup`` — find duplicate files by content."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.filesize import decimal
from rich.table import Table

from toolbelt.console import console
from toolbelt.core.hashing import find_duplicates


def dedup(
    directory: Annotated[
        Path,
        typer.Argument(exists=True, file_okay=False, help="Directory to scan."),
    ],
    recursive: Annotated[
        bool,
        typer.Option("--recursive/--no-recursive", help="Scan subdirectories."),
    ] = True,
    json_output: Annotated[
        bool, typer.Option("--json", help="Emit machine-readable JSON.")
    ] = False,
    include_empty: Annotated[
        bool,
        typer.Option("--include-empty", help="Also group zero-byte files."),
    ] = False,
    delete: Annotated[
        bool,
        typer.Option(
            "--delete",
            help="Delete all but the first file of each duplicate group.",
        ),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option("--yes", "-y", help="Skip the deletion confirmation prompt."),
    ] = False,
) -> None:
    """Find duplicate files via size prefilter plus SHA-256 comparison."""
    groups = find_duplicates(
        directory, recursive=recursive, include_empty=include_empty
    )

    if json_output:
        payload = [
            {
                "digest": group.digest,
                "size": group.size,
                "wasted_bytes": group.wasted_bytes,
                "files": [str(path) for path in group.files],
            }
            for group in groups
        ]
        typer.echo(json.dumps(payload, indent=2))
    elif not groups:
        console.print("No duplicates found.")
    else:
        table = Table(title=f"Duplicates in {directory}")
        table.add_column("Size", justify="right")
        table.add_column("Files", overflow="fold")
        table.add_column("SHA-256")
        for group in groups:
            table.add_row(
                decimal(group.size),
                "\n".join(str(path) for path in group.files),
                group.digest[:16],
            )
        console.print(table)
        wasted = sum(group.wasted_bytes for group in groups)
        console.print(
            f"{len(groups)} duplicate groups, "
            f"{sum(len(g.files) for g in groups)} files, "
            f"{decimal(wasted)} reclaimable."
        )

    if delete and groups:
        victims = [path for group in groups for path in group.files[1:]]
        if not yes:
            typer.confirm(
                f"Delete {len(victims)} duplicate files "
                "(keeping the first of each group)?",
                abort=True,
            )
        freed = 0
        for path in victims:
            freed += path.stat().st_size
            path.unlink()
        console.print(f"Deleted {len(victims)} files, freed {decimal(freed)}.")
