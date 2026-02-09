"""Tests for remote management operations."""

from __future__ import annotations

import pygit2
import pytest

from gitmgr.core.remote_ops import RemoteEngine
from gitmgr.core.exceptions import RemoteError


@pytest.fixture
def repo_with_remote(tmp_path):
    """Create a repo with an origin remote."""
    # Create a bare "remote" repo
    bare_path = tmp_path / "bare.git"
    pygit2.init_repository(str(bare_path), bare=True, initial_head="main")

    # Create working repo with origin pointing to bare
    work_path = tmp_path / "work"
    work_path.mkdir()
    repo = pygit2.init_repository(str(work_path), initial_head="main")
    repo.remotes.create("origin", str(bare_path))

    return repo


def test_add_remote(repo_with_remote):
    """Add a new remote."""
    engine = RemoteEngine(repo_with_remote)
    engine.add_remote("upstream", "https://example.com/repo.git")

    names = [r.name for r in repo_with_remote.remotes]
    assert "upstream" in names


def test_add_remote_duplicate(repo_with_remote):
    """Adding duplicate remote raises error."""
    engine = RemoteEngine(repo_with_remote)

    with pytest.raises(RemoteError, match="already exists"):
        engine.add_remote("origin", "https://example.com/other.git")


def test_edit_remote_url(repo_with_remote):
    """Edit an existing remote's URL."""
    engine = RemoteEngine(repo_with_remote)
    engine.edit_remote_url("origin", "https://new-url.com/repo.git")

    remote = repo_with_remote.remotes["origin"]
    assert remote.url == "https://new-url.com/repo.git"


def test_remove_remote(repo_with_remote):
    """Remove a remote."""
    engine = RemoteEngine(repo_with_remote)
    engine.add_remote("upstream", "https://example.com/repo.git")
    engine.remove_remote("upstream")

    names = [r.name for r in repo_with_remote.remotes]
    assert "upstream" not in names


def test_prune_remote_runs(repo_with_remote):
    """Prune remote runs without error."""
    engine = RemoteEngine(repo_with_remote)
    # Just verify it doesn't throw — no stale refs to prune yet
    engine.prune_remote("origin")
