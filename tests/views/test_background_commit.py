"""Commits and merges run in the background and report back to the window."""

import subprocess
from unittest.mock import patch

import pytest
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication

from gitmgr.views.main_window import MainWindow


def git(cwd, *args):
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def window(qtbot, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.com")
    (repo / "f").write_text("1\n")
    git(repo, "add", "f")
    git(repo, "commit", "-q", "-m", "base")
    win = MainWindow()
    qtbot.addWidget(win)
    win.open_repository(str(repo))
    return win, repo


def test_commit_and_undo(window, qtbot):
    win, repo = window
    (repo / "f").write_text("2\n")
    git(repo, "add", "f")
    threads = []
    record = win._record_undo_entry
    with patch.object(win, "_record_undo_entry", side_effect=lambda e: (
        threads.append(QThread.currentThread()), record(e)
    )):
        win._on_commit("second", False)
        assert win._commit_panel._busy
        qtbot.waitUntil(lambda: not win._commit_running, timeout=10000)
    assert threads == [QApplication.instance().thread()]
    assert not win._commit_panel._busy
    assert git(repo, "log", "-1", "--format=%s") == "second"
    assert win._undo_stack().peek().description == "Commit"


def test_failing_hook_is_shown_and_leaves_no_undo_entry(window, qtbot):
    win, repo = window
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho no good >&2\nexit 1\n")
    hook.chmod(0o755)
    win._commit_panel.set_message_draft("second")
    with patch("gitmgr.views.main_window.QMessageBox.warning") as warning:
        win._on_commit("second", False)
        qtbot.waitUntil(lambda: warning.called, timeout=10000)
    assert "no good" in warning.call_args.args[2]
    assert win._commit_panel.message == "second"
    assert not win._undo_stack().can_undo()


def test_merge(window, qtbot):
    win, repo = window
    git(repo, "checkout", "-q", "-b", "topic")
    (repo / "f").write_text("2\n")
    git(repo, "commit", "-qam", "topic")
    git(repo, "checkout", "-q", "main")
    win._on_merge_branch("topic")
    qtbot.waitUntil(lambda: not win._merge_running, timeout=10000)
    assert (repo / "f").read_text() == "2\n"
    assert win._undo_stack().can_undo()


def test_delete_stale_branches(window):
    win, repo = window
    git(repo, "branch", "old")
    from gitmgr.core.branch_ops import BranchEngine

    stale = [b for b in BranchEngine(win._repo.pygit2_repo).list_stale_branches(
        days=0, merged_into="main") if b.branch.name == "old"]
    assert stale
    with patch.object(BranchEngine, "list_stale_branches", return_value=stale), \
         patch.object(win, "_confirm_destructive", return_value=True):
        win._on_delete_stale_branches()
    assert git(repo, "branch", "--format=%(refname:short)") == "main"
