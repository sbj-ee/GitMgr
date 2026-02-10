"""Tests for TP17 history view create branch/tag context menu items."""

from __future__ import annotations

import pytest

from gitmgr.views.history_view import HistoryView


def test_create_branch_signal_exists(qtbot):
    """HistoryView should have create_branch_requested signal."""
    view = HistoryView()
    qtbot.addWidget(view)
    assert hasattr(view, "create_branch_requested")


def test_create_tag_signal_exists(qtbot):
    """HistoryView should have create_tag_requested signal."""
    view = HistoryView()
    qtbot.addWidget(view)
    assert hasattr(view, "create_tag_requested")


def test_create_branch_at_commit(tmp_path):
    """Creating a branch at a specific commit should work."""
    import pygit2
    from gitmgr.core.branch_ops import BranchEngine

    repo = pygit2.init_repository(str(tmp_path), initial_head="main")
    sig = pygit2.Signature("Test", "test@test.com")

    # Create two commits
    tree = repo.index.write_tree()
    oid1 = repo.create_commit("refs/heads/main", sig, sig, "first", tree, [])

    (tmp_path / "file.txt").write_text("content")
    repo.index.add("file.txt")
    repo.index.write()
    tree2 = repo.index.write_tree()
    oid2 = repo.create_commit("refs/heads/main", sig, sig, "second", tree2, [oid1])

    # Create branch at first commit
    engine = BranchEngine(repo)
    engine.create_branch("feature", target_oid=str(oid1))

    branch = repo.branches.get("feature")
    assert branch is not None
    assert branch.target == oid1


def test_create_tag_at_commit(tmp_path):
    """Creating a tag at a specific commit should work."""
    import pygit2
    from gitmgr.core.tag_ops import TagEngine

    repo = pygit2.init_repository(str(tmp_path), initial_head="main")
    sig = pygit2.Signature("Test", "test@test.com")

    tree = repo.index.write_tree()
    oid = repo.create_commit("refs/heads/main", sig, sig, "initial", tree, [])

    engine = TagEngine(repo)
    engine.create_lightweight("v1.0", target_oid=str(oid))

    ref = repo.references.get("refs/tags/v1.0")
    assert ref is not None
