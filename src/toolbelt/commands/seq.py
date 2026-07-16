"""``tb seq`` — inspect and renumber file sequences."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.table import Table

from toolbelt import exitcodes
from toolbelt.console import console, err_console
from toolbelt.core import manifest as manifests
from toolbelt.core.fsops import two_phase_rename
from toolbelt.core.sequences import (
    RenumberCollisionError,
    Sequence,
    detect_sequences,
    format_frame_ranges,
    plan_renumber,
)

app = typer.Typer(
    no_args_is_help=True,
    help="Inspect and renumber file sequences (name.####.ext).",
)


@app.command("check")
def check(
    directory: Annotated[
        Path,
        typer.Argument(exists=True, file_okay=False, help="Directory to scan."),
    ],
    json_output: Annotated[
        bool, typer.Option("--json", help="Emit machine-readable JSON.")
    ] = False,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Exit 1 if any sequence has missing frames, duplicate "
            "frames, or mixed padding.",
        ),
    ] = False,
) -> None:
    """Detect file sequences and report missing frames and padding issues."""
    sequences = detect_sequences(directory)
    has_issues = any(
        seq.missing or seq.duplicate_frames or seq.mixed_padding for seq in sequences
    )

    if json_output:
        payload = [
            {
                "sequence": seq.label,
                "directory": str(seq.directory),
                "frames": len(seq.frames),
                "first": seq.first,
                "last": seq.last,
                "padding": seq.padding,
                "mixed_padding": seq.mixed_padding,
                "missing": seq.missing,
                "duplicate_frames": seq.duplicate_frames,
            }
            for seq in sequences
        ]
        typer.echo(json.dumps(payload, indent=2))
    elif not sequences:
        console.print("No file sequences found.")
    else:
        table = Table(title=f"Sequences in {directory}")
        table.add_column("Sequence", overflow="fold")
        table.add_column("Frames", justify="right")
        table.add_column("Range")
        table.add_column("Missing", overflow="fold")
        table.add_column("Issues", overflow="fold")
        for seq in sequences:
            issues = []
            if seq.mixed_padding:
                issues.append("mixed padding")
            if seq.duplicate_frames:
                issues.append(
                    f"duplicates: {format_frame_ranges(seq.duplicate_frames)}"
                )
            table.add_row(
                seq.label,
                str(len(seq.frames)),
                f"{seq.first}-{seq.last}",
                format_frame_ranges(seq.missing) or "-",
                "; ".join(issues) or "-",
            )
        console.print(table)

    if strict and has_issues:
        raise typer.Exit(exitcodes.ISSUES)


@app.command("rename")
def rename(
    directory: Annotated[
        Path,
        typer.Argument(
            exists=True, file_okay=False, help="Directory holding the sequence."
        ),
    ],
    start: Annotated[
        int, typer.Option("--start", "-s", help="New first frame number.")
    ],
    padding: Annotated[
        int | None,
        typer.Option(
            "--padding",
            "-p",
            min=1,
            help="New zero-padding width; keeps the current width when omitted.",
        ),
    ] = None,
    name: Annotated[
        str | None,
        typer.Option(
            "--name",
            help="Which sequence to rename when the directory holds several; "
            "matched against the stem or printf-style label.",
        ),
    ] = None,
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Perform the rename instead of previewing."),
    ] = False,
) -> None:
    """Renumber a sequence, preserving gaps. Dry-run unless --apply is given."""
    sequences = detect_sequences(directory)
    if not sequences:
        err_console.print("[red]No file sequences found.[/red]")
        raise typer.Exit(exitcodes.ISSUES)
    target = _select_sequence(sequences, name)

    try:
        pairs = plan_renumber(target, start=start, padding=padding)
    except RenumberCollisionError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(exitcodes.ISSUES) from exc
    if not pairs:
        console.print("Nothing to rename; sequence already matches.")
        return

    table = Table(title=f"Renumber {target.label}")
    table.add_column("From", overflow="fold")
    table.add_column("To", overflow="fold")
    for src, dst in pairs:
        table.add_row(src.name, dst.name)
    console.print(table)

    if not apply:
        console.print(
            "[yellow]Dry-run:[/yellow] nothing was renamed. "
            "Re-run with --apply to execute."
        )
        return

    manifest = manifests.new_manifest("seq rename", directory)
    manifest.operations = [
        manifests.Operation(op="rename", src=str(src.resolve()), dst=str(dst.resolve()))
        for src, dst in pairs
    ]
    two_phase_rename(pairs)
    manifest_path = manifests.write_manifest(manifest, directory)
    console.print(
        f'Renamed {len(pairs)} files. Undo with: tb bulk undo "{manifest_path}" --apply'
    )


def _select_sequence(sequences: list[Sequence], name: str | None) -> Sequence:
    """Pick the sequence to operate on, erroring when ambiguous."""
    if name is None:
        if len(sequences) == 1:
            return sequences[0]
        labels = ", ".join(seq.label for seq in sequences)
        err_console.print(
            f"[red]Multiple sequences found ({labels}); pick one with --name.[/red]"
        )
        raise typer.Exit(exitcodes.ISSUES)
    matches = [
        seq
        for seq in sequences
        if name in (seq.label, seq.stem) or seq.stem.startswith(name)
    ]
    if len(matches) == 1:
        return matches[0]
    reason = "matches multiple sequences" if matches else "matches no sequence"
    err_console.print(f"[red]--name {name!r} {reason}.[/red]")
    raise typer.Exit(exitcodes.ISSUES)
