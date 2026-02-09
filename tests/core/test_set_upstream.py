"""Tests for branch upstream and remote checkout operations."""

from __future__ import annotations

import pygit2
import pytest

from gitmgr.core.branch_ops import BranchEngine
from gitmgr.core.exceptions import BranchError


@pytest.fixture
def repo_with_remote(tmp_path):
    """Create a repo with a remote tracking branch."""
    # Create the "remote" repo
    remote_path = tmp_path / "remote"
    remote_path.mkdir()
    remote_repo = pygit2.init_repository(str(remote_path), bare=True, initial_head="main")

    # Create the local repo as a clone
    local_path = tmp_path / "local"
    local_path.mkdir()
    local_repo = pygit2.init_repository(str(local_path), initial_head="main")
    local_repo.remotes.create("origin", str(remote_path))

    sig = pygit2.Signature("Test", "test@test.com")
    (local_path / "file.txt").write_text("hello")
    local_repo.index.add("file.txt")
    local_repo.index.write()
    tree = local_repo.index.write_tree()
    c1 = local_repo.create_commit("refs/heads/main", sig, sig, "Initial", tree, [])
    local_repo.set_head("refs/heads/main")

    # Create the remote tracking ref manually
    local_repo.references.create("refs/remotes/origin/main", c1)

    # Create another remote branch
    local_repo.references.create("refs/remotes/origin/feature", c1)

    return local_repo


def test_set_upstream(repo_with_remote):
    """Setting upstream creates tracking relationship."""
    engine = BranchEngine(repo_with_remote)
    engine.set_upstream("main", "origin/main")
    branch = repo_with_remote.branches["main"]
    assert branch.upstream is not None
    assert branch.upstream.branch_name == "origin/main"


def test_clear_upstream(repo_with_remote):
    """Clearing upstream removes tracking."""
    engine = BranchEngine(repo_with_remote)
    engine.set_upstream("main", "origin/main")
    engine.set_upstream("main", "")
    branch = repo_with_remote.branches["main"]
    assert branch.upstream is None


def test_checkout_remote_branch_creates_local(repo_with_remote):
    """Checking out a remote branch creates a local branch."""
    engine = BranchEngine(repo_with_remote)
    result = engine.checkout_remote_branch("origin/feature")
    assert result.name == "feature"
    assert "feature" in list(repo_with_remote.branches.local)
