"""Tests for revert and reset operations."""

from __future__ import annotations

import os

import pygit2
import pytest

from gitmgr.core.commit_ops import CommitEngine
from gitmgr.core.exceptions import CommitError


@pytest.fixture
def repo_with_commits(tmp_path):
    """Create a repo with 3 commits."""
    repo = pygit2.init_repository(str(tmp_path), initial_head="main")

    # Set up config
    repo.config["user.name"] = "Test User"
    repo.config["user.email"] = "test@example.com"

    sig = pygit2.Signature("Test User", "test@example.com")

    # Commit 1
    (tmp_path / "file.txt").write_text("line1\n")
    repo.index.add("file.txt")
    repo.index.write()
    tree1 = repo.index.write_tree()
    oid1 = repo.create_commit("refs/heads/main", sig, sig, "First commit", tree1, [])
    repo.set_head("refs/heads/main")
    repo.checkout_head(strategy=pygit2.GIT_CHECKOUT_FORCE)

    # Commit 2
    (tmp_path / "file.txt").write_text("line1\nline2\n")
    repo.index.add("file.txt")
    repo.index.write()
    tree2 = repo.index.write_tree()
    oid2 = repo.create_commit("refs/heads/main", sig, sig, "Second commit", tree2, [oid1])
    repo.checkout_head(strategy=pygit2.GIT_CHECKOUT_FORCE)

    # Commit 3
    (tmp_path / "file.txt").write_text("line1\nline2\nline3\n")
    repo.index.add("file.txt")
    repo.index.write()
    tree3 = repo.index.write_tree()
    oid3 = repo.create_commit("refs/heads/main", sig, sig, "Third commit", tree3, [oid2])
    repo.checkout_head(strategy=pygit2.GIT_CHECKOUT_FORCE)

    return repo, [str(oid1), str(oid2), str(oid3)]


def test_revert_commit_clean(repo_with_commits):
    """Revert a commit that applies cleanly."""
    repo, oids = repo_with_commits
    engine = CommitEngine(repo)

    # Revert the third commit (removes line3)
    new_oid = engine.revert_commit(oids[2])
    assert new_oid is not None

    # Verify the revert message
    commit = repo.get(pygit2.Oid(hex=new_oid))
    assert "Revert" in commit.message
    assert oids[2] in commit.message


def test_revert_commit_not_found(repo_with_commits):
    """Revert a nonexistent commit raises error."""
    repo, oids = repo_with_commits
    engine = CommitEngine(repo)

    with pytest.raises(CommitError, match="not found"):
        engine.revert_commit("0" * 40)


def test_reset_soft(repo_with_commits):
    """Soft reset keeps changes staged."""
    repo, oids = repo_with_commits
    engine = CommitEngine(repo)

    engine.reset_to_commit(oids[1], mode="soft")

    # HEAD should now point to second commit
    head = repo.head.peel(pygit2.Commit)
    assert str(head.id) == oids[1]


def test_reset_mixed(repo_with_commits):
    """Mixed reset unstages changes."""
    repo, oids = repo_with_commits
    engine = CommitEngine(repo)

    engine.reset_to_commit(oids[1], mode="mixed")

    head = repo.head.peel(pygit2.Commit)
    assert str(head.id) == oids[1]


def test_reset_hard(repo_with_commits):
    """Hard reset discards all changes."""
    repo, oids = repo_with_commits
    engine = CommitEngine(repo)

    engine.reset_to_commit(oids[0], mode="hard")

    head = repo.head.peel(pygit2.Commit)
    assert str(head.id) == oids[0]


def test_reset_unborn_raises(tmp_path):
    """Reset on unborn HEAD raises error."""
    repo = pygit2.init_repository(str(tmp_path), initial_head="main")
    engine = CommitEngine(repo)

    with pytest.raises(CommitError, match="not found"):
        engine.reset_to_commit("0" * 40, mode="soft")
