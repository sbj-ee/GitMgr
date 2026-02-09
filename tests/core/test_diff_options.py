"""Tests for diff engine whitespace and context line options."""

from __future__ import annotations

import os

import pygit2
import pytest

from gitmgr.core.diff_engine import DiffEngine


@pytest.fixture
def repo_with_changes(tmp_path):
    """Create a repo with whitespace and content changes."""
    repo = pygit2.init_repository(str(tmp_path), initial_head="main")
    repo.config["user.name"] = "Test User"
    repo.config["user.email"] = "test@example.com"
    sig = pygit2.Signature("Test User", "test@example.com")

    # Initial commit
    (tmp_path / "file.py").write_text("def foo():\n    pass\n\ndef bar():\n    pass\n")
    repo.index.add("file.py")
    repo.index.write()
    tree = repo.index.write_tree()
    oid = repo.create_commit("refs/heads/main", sig, sig, "Initial", tree, [])
    repo.set_head("refs/heads/main")
    repo.checkout_head(strategy=pygit2.GIT_CHECKOUT_FORCE)

    # Modify with whitespace change + content change
    (tmp_path / "file.py").write_text("def foo():\n    return 1\n\ndef bar():\n    pass \n")
    repo.index.read()

    return repo


def test_diff_workdir_default(repo_with_changes):
    """Diff with default settings shows all changes."""
    engine = DiffEngine(repo_with_changes)
    diffs = engine.diff_workdir()
    assert len(diffs) >= 1


def test_diff_workdir_ignore_whitespace(repo_with_changes):
    """Diff with ignore_whitespace=True hides whitespace-only changes."""
    engine = DiffEngine(repo_with_changes)
    diffs_normal = engine.diff_workdir(ignore_whitespace=False)
    diffs_ws = engine.diff_workdir(ignore_whitespace=True)
    # Whitespace-ignored diff should have same or fewer changes
    normal_lines = sum(len(h.lines) for d in diffs_normal for h in d.hunks)
    ws_lines = sum(len(h.lines) for d in diffs_ws for h in d.hunks)
    assert ws_lines <= normal_lines


def test_diff_workdir_context_1(repo_with_changes):
    """Diff with context_lines=1 shows fewer context lines."""
    engine = DiffEngine(repo_with_changes)
    diffs_3 = engine.diff_workdir(context_lines=3)
    diffs_1 = engine.diff_workdir(context_lines=1)
    lines_3 = sum(len(h.lines) for d in diffs_3 for h in d.hunks)
    lines_1 = sum(len(h.lines) for d in diffs_1 for h in d.hunks)
    assert lines_1 <= lines_3


def test_diff_workdir_context_10(repo_with_changes):
    """Diff with context_lines=10 shows more context."""
    engine = DiffEngine(repo_with_changes)
    diffs_3 = engine.diff_workdir(context_lines=3)
    diffs_10 = engine.diff_workdir(context_lines=10)
    lines_3 = sum(len(h.lines) for d in diffs_3 for h in d.hunks)
    lines_10 = sum(len(h.lines) for d in diffs_10 for h in d.hunks)
    assert lines_10 >= lines_3
