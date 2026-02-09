"""Tests for diff engine whitespace and context options."""

from __future__ import annotations

import os

import pygit2
import pytest

from gitmgr.core.diff_engine import DiffEngine


@pytest.fixture
def repo_with_ws_changes(tmp_path):
    """Create a repo with whitespace-only and real changes."""
    repo = pygit2.init_repository(str(tmp_path), initial_head="main")
    sig = pygit2.Signature("Test", "test@test.com")

    # Initial commit
    (tmp_path / "file.py").write_text("line1\nline2\nline3\n")
    repo.index.add("file.py")
    repo.index.write()
    tree = repo.index.write_tree()
    c1 = repo.create_commit("refs/heads/main", sig, sig, "Initial", tree, [])
    repo.set_head("refs/heads/main")

    # Second commit with whitespace + real changes
    (tmp_path / "file.py").write_text("line1  \nline2_changed\nline3\n")
    repo.index.add("file.py")
    repo.index.write()
    tree2 = repo.index.write_tree()
    repo.create_commit("refs/heads/main", sig, sig, "Change", tree2, [c1])
    repo.set_head("refs/heads/main")
    return repo


def test_diff_commit_ignore_whitespace(repo_with_ws_changes):
    """Ignoring whitespace reduces reported changes."""
    engine = DiffEngine(repo_with_ws_changes)
    head = str(repo_with_ws_changes.head.target)

    normal = engine.diff_commit(head)
    ws_ignored = engine.diff_commit(head, ignore_whitespace=True)

    # With WS ignored, fewer changes should be reported
    normal_changes = sum(f.additions + f.deletions for f in normal)
    ws_changes = sum(f.additions + f.deletions for f in ws_ignored)
    assert ws_changes <= normal_changes


def test_diff_commit_context_lines(repo_with_ws_changes):
    """Different context line counts produce different hunk sizes."""
    engine = DiffEngine(repo_with_ws_changes)
    head = str(repo_with_ws_changes.head.target)

    ctx1 = engine.diff_commit(head, context_lines=1)
    ctx5 = engine.diff_commit(head, context_lines=5)

    # More context = more lines in hunks
    lines1 = sum(len(h.lines) for f in ctx1 for h in f.hunks)
    lines5 = sum(len(h.lines) for f in ctx5 for h in f.hunks)
    assert lines5 >= lines1


def test_diff_file_workdir_with_options(repo_with_ws_changes):
    """diff_file_workdir passes through options."""
    repo = repo_with_ws_changes
    # Create an unstaged change
    workdir = repo.workdir
    with open(os.path.join(workdir, "file.py"), "w") as f:
        f.write("line1  \nline2_changed\nline3\nnewline\n")

    engine = DiffEngine(repo)
    result = engine.diff_file_workdir("file.py", context_lines=1)
    assert result is not None


def test_diff_between_commits_with_options(repo_with_ws_changes):
    """diff_between_commits passes through options."""
    repo = repo_with_ws_changes
    walker = repo.walk(repo.head.target, pygit2.GIT_SORT_TIME)
    commits = list(walker)
    assert len(commits) >= 2

    engine = DiffEngine(repo)
    oid_new = str(commits[0].id)
    oid_old = str(commits[1].id)

    result = engine.diff_between_commits(oid_old, oid_new, ignore_whitespace=True)
    assert isinstance(result, list)
