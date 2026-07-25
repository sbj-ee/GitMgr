"""Tests for universal undo stack."""

from __future__ import annotations

import pygit2
import pytest

from gitmgr.core.branch_ops import BranchEngine
from gitmgr.core.commit_ops import CommitEngine
from gitmgr.core.exceptions import UndoError
from gitmgr.core.staging import StagingEngine
from gitmgr.core.undo_ops import UndoEngine, UndoKind, UndoStack


@pytest.fixture
def repo_with_branch(tmp_path):
    repo = pygit2.init_repository(str(tmp_path), initial_head="main")
    sig = pygit2.Signature("Test", "test@example.com")

    (tmp_path / "file.txt").write_text("one\n")
    repo.index.add("file.txt")
    repo.index.write()
    tree = repo.index.write_tree()
    oid1 = repo.create_commit("refs/heads/main", sig, sig, "first", tree, [])
    repo.checkout_head(strategy=pygit2.GIT_CHECKOUT_FORCE)

    BranchEngine(repo).create_branch("feature")
    return repo, str(oid1)


def test_undo_commit_soft(repo_with_branch):
    repo, _ = repo_with_branch
    stack = UndoStack()
    stack.record(UndoEngine.record_head(repo, "Commit", reset_mode="soft"))

    CommitEngine(repo).create_commit("second commit")

    message = UndoEngine.apply_undo(repo, stack)
    assert "Undid" in message
    assert not stack.can_undo()
    assert repo.head.peel(pygit2.Commit).message.startswith("first")


def test_undo_branch_delete_recreates_branch(repo_with_branch):
    repo, _ = repo_with_branch
    stack = UndoStack()
    stack.record(UndoEngine.record_branch_delete(repo, "feature"))

    BranchEngine(repo).delete_branch("feature")
    assert "feature" not in repo.branches.local

    UndoEngine.apply_undo(repo, stack)
    assert "feature" in repo.branches.local


def test_undo_discard_restores_file(tmp_path):
    repo = pygit2.init_repository(str(tmp_path), initial_head="main")
    sig = pygit2.Signature("Test", "test@example.com")

    (tmp_path / "file.txt").write_text("original\n")
    repo.index.add("file.txt")
    repo.index.write()
    tree = repo.index.write_tree()
    repo.create_commit("refs/heads/main", sig, sig, "init", tree, [])
    repo.checkout_head(strategy=pygit2.GIT_CHECKOUT_FORCE)

    stack = UndoStack()
    stack.record(UndoEngine.record_snapshot(repo, "discard", "file.txt"))

    (tmp_path / "file.txt").write_text("changed\n")
    StagingEngine(repo).discard_file("file.txt")
    assert (tmp_path / "file.txt").read_text() == "original\n"

    UndoEngine.apply_undo(repo, stack)
    assert (tmp_path / "file.txt").read_text() == "original\n"


def test_undo_stack_limit():
    stack = UndoStack()
    stack.MAX_SIZE = 3
    from gitmgr.core.undo_ops import UndoEntry

    for i in range(5):
        stack.record(
            UndoEntry(description=f"op{i}", kind=UndoKind.HEAD_MIXED, head_oid="")
        )
    assert stack.peek().description == "op4"
    stack.pop()
    assert stack.peek().description == "op3"


def test_apply_undo_rejects_empty_stack(repo_with_branch):
    repo, _ = repo_with_branch
    stack = UndoStack()
    with pytest.raises(UndoError, match="Nothing to undo"):
        UndoEngine.apply_undo(repo, stack)
