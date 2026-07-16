"""Tests for ``tb watch`` and the polling watcher."""

from __future__ import annotations

import threading
import time
from pathlib import Path

from typer.testing import CliRunner

from toolbelt.cli import app
from toolbelt.core.watcher import ADDED, DELETED, MODIFIED, FolderWatcher


def test_watcher_detects_add_modify_delete(tmp_path: Path) -> None:
    watcher = FolderWatcher(tmp_path)
    target = tmp_path / "file.txt"

    target.write_text("first")
    changes = watcher.poll()
    assert [(c.kind, c.path) for c in changes] == [(ADDED, target)]

    target.write_text("first plus more content")
    changes = watcher.poll()
    assert [(c.kind, c.path) for c in changes] == [(MODIFIED, target)]

    target.unlink()
    changes = watcher.poll()
    assert [(c.kind, c.path) for c in changes] == [(DELETED, target)]

    assert watcher.poll() == []


def test_watcher_glob_filtering(tmp_path: Path) -> None:
    watcher = FolderWatcher(tmp_path, patterns=("*.py",))
    (tmp_path / "notes.txt").write_text("ignored")
    (tmp_path / "script.py").write_text("tracked")
    changes = watcher.poll()
    assert [c.path.name for c in changes] == ["script.py"]


def test_watcher_recursive_toggle(tmp_path: Path) -> None:
    sub = tmp_path / "sub"
    sub.mkdir()
    flat = FolderWatcher(tmp_path, recursive=False)
    deep = FolderWatcher(tmp_path, recursive=True)
    (sub / "nested.txt").write_text("new")
    assert flat.poll() == []
    assert len(deep.poll()) == 1


def test_watch_cli_triggers_command(runner: CliRunner, tmp_path: Path) -> None:
    watch_dir = tmp_path / "watched"
    watch_dir.mkdir()
    marker = tmp_path / "marker.txt"

    def writer() -> None:
        time.sleep(0.5)
        (watch_dir / "new.txt").write_text("change")

    thread = threading.Thread(target=writer)
    thread.start()
    result = runner.invoke(
        app,
        [
            "watch",
            str(watch_dir),
            "--run",
            f'echo ok > "{marker}"',
            "--interval",
            "0.05",
            "--debounce",
            "0.05",
            "--max-triggers",
            "1",
        ],
    )
    thread.join()
    assert result.exit_code == 0
    assert marker.exists()
    assert "command exited with code 0" in result.output
