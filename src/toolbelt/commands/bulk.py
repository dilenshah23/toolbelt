"""``tb bulk`` — batch file operations with previews and undo manifests."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Annotated

import typer
from rich.table import Table

from toolbelt import exitcodes
from toolbelt.console import console, err_console
from toolbelt.core import manifest as manifests
from toolbelt.core.fsops import two_phase_rename

app = typer.Typer(
    no_args_is_help=True,
    help="Batch renames and moves with dry-run previews and undo manifests.",
)

DRY_RUN_NOTE = (
    "[yellow]Dry-run:[/yellow] nothing was changed. Re-run with --apply to execute."
)


@app.command("rename")
def rename(
    directory: Annotated[
        Path,
        typer.Argument(exists=True, file_okay=False, help="Directory to scan."),
    ],
    pattern: Annotated[
        str,
        typer.Option("--pattern", "-p", help="Regex matched against file names."),
    ],
    replace: Annotated[
        str,
        typer.Option(
            "--replace",
            "-r",
            help="Replacement template; supports backrefs like \\1 and \\g<name>.",
        ),
    ],
    recursive: Annotated[
        bool,
        typer.Option("--recursive", "-R", help="Descend into subdirectories."),
    ] = False,
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Perform the renames instead of previewing."),
    ] = False,
) -> None:
    """Regex-rename files. Dry-run unless --apply; writes an undo manifest."""
    regex = _compile(pattern)
    pairs = []
    try:
        for path in _iter_files(directory, recursive):
            if regex.search(path.name) is None:
                continue
            new_name = regex.sub(replace, path.name)
            if new_name != path.name:
                pairs.append((path, path.with_name(new_name)))
    except re.error as exc:
        raise typer.BadParameter(f"invalid replacement template: {exc}") from exc

    if not pairs:
        console.print("No files matched the pattern.")
        return
    _abort_on_collisions(pairs)
    _preview(pairs, title=f"Rename {len(pairs)} files")
    if not apply:
        console.print(DRY_RUN_NOTE)
        return

    manifest = manifests.new_manifest("bulk rename", directory)
    manifest.operations = [
        manifests.Operation(op="rename", src=str(src.resolve()), dst=str(dst.resolve()))
        for src, dst in pairs
    ]
    two_phase_rename(pairs)
    manifest_path = manifests.write_manifest(manifest, directory)
    console.print(
        f'Renamed {len(pairs)} files. Undo with: tb bulk undo "{manifest_path}" --apply'
    )


@app.command("move")
def move(
    directory: Annotated[
        Path,
        typer.Argument(exists=True, file_okay=False, help="Directory to scan."),
    ],
    dest: Annotated[
        Path,
        typer.Option(
            "--dest",
            "-d",
            file_okay=False,
            help="Destination directory; created when applying.",
        ),
    ],
    glob: Annotated[
        str,
        typer.Option("--glob", "-g", help="Glob selecting files to move."),
    ] = "*",
    recursive: Annotated[
        bool,
        typer.Option("--recursive", "-R", help="Descend into subdirectories."),
    ] = False,
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Perform the moves instead of previewing."),
    ] = False,
) -> None:
    """Move matching files into another directory. Dry-run unless --apply."""
    matches = directory.rglob(glob) if recursive else directory.glob(glob)
    dest_resolved = dest.resolve()
    files = sorted(
        path
        for path in matches
        if path.is_file()
        and not path.name.startswith(manifests.MANIFEST_PREFIX)
        and path.parent.resolve() != dest_resolved
    )
    if not files:
        console.print("No files matched.")
        return

    pairs = [(path, dest / path.name) for path in files]
    _abort_on_collisions(pairs)
    _preview(pairs, title=f"Move {len(pairs)} files to {dest}")
    if not apply:
        console.print(DRY_RUN_NOTE)
        return

    dest.mkdir(parents=True, exist_ok=True)
    manifest = manifests.new_manifest("bulk move", directory)
    for src, dst in pairs:
        src_resolved = str(src.resolve())
        shutil.move(str(src), str(dst))
        manifest.operations.append(
            manifests.Operation(op="move", src=src_resolved, dst=str(dst.resolve()))
        )
    manifest_path = manifests.write_manifest(manifest, dest)
    console.print(
        f'Moved {len(pairs)} files. Undo with: tb bulk undo "{manifest_path}" --apply'
    )


@app.command("undo")
def undo(
    manifest_file: Annotated[
        Path,
        typer.Argument(exists=True, dir_okay=False, help="Undo manifest to replay."),
    ],
    apply: Annotated[
        bool,
        typer.Option("--apply", help="Perform the undo instead of previewing."),
    ] = False,
) -> None:
    """Reverse an applied operation from its manifest. Dry-run unless --apply."""
    try:
        manifest = manifests.load_manifest(manifest_file)
        pairs = manifests.plan_undo(manifest)
    except (ValueError, manifests.UndoConflictError) as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(exitcodes.ISSUES) from exc

    _preview(pairs, title=f"Undo {manifest.command} from {manifest.created_at}")
    if not apply:
        console.print(DRY_RUN_NOTE)
        return

    manifests.execute_undo(pairs)
    manifest_file.unlink()
    console.print(f"Restored {len(pairs)} files; manifest removed.")


def _compile(pattern: str) -> re.Pattern[str]:
    """Compile a user-supplied regex, mapping errors to a usage failure."""
    try:
        return re.compile(pattern)
    except re.error as exc:
        raise typer.BadParameter(f"invalid regex: {exc}") from exc


def _iter_files(directory: Path, recursive: bool) -> list[Path]:
    """List candidate files, skipping toolbelt undo manifests."""
    iterator = directory.rglob("*") if recursive else directory.glob("*")
    return sorted(
        path
        for path in iterator
        if path.is_file() and not path.name.startswith(manifests.MANIFEST_PREFIX)
    )


def _abort_on_collisions(pairs: list[tuple[Path, Path]]) -> None:
    """Exit with code 1 when a batch would overwrite or double-book a name."""
    sources = {src for src, _ in pairs}
    seen: dict[Path, Path] = {}
    collisions = []
    for src, dst in pairs:
        if dst in seen:
            collisions.append(f"{seen[dst]} and {src} both become {dst}")
        else:
            seen[dst] = src
        if dst.exists() and dst not in sources:
            collisions.append(f"{dst} already exists")
    if collisions:
        for line in collisions:
            err_console.print(f"[red]collision: {line}[/red]")
        err_console.print("[red]Aborted; no files were changed.[/red]")
        raise typer.Exit(exitcodes.ISSUES)


def _preview(pairs: list[tuple[Path, Path]], title: str) -> None:
    """Print a from/to table for the planned operations."""
    table = Table(title=title)
    table.add_column("From", overflow="fold")
    table.add_column("To", overflow="fold")
    for src, dst in pairs:
        table.add_row(str(src), str(dst))
    console.print(table)
