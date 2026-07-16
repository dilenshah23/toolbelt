"""Shared Rich console instances used by every command."""

from __future__ import annotations

from rich.console import Console

console = Console()
err_console = Console(stderr=True)
