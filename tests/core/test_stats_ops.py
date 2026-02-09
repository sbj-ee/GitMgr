"""Tests for repository statistics engine."""

from __future__ import annotations

import pygit2
import pytest

from gitmgr.core.stats_ops import StatsEngine


@pytest.fixture
def repo_with_commits(tmp_path):
    """Create a repo with 3 commits from 2 different authors."""
    repo = pygit2.init_repository(str(tmp_path), initial_head="main")
    sig = pygit2.Signature("Alice", "alice@example.com")
    sig2 = pygit2.Signature("Bob", "bob@example.com")

    (tmp_path / "file1.py").write_text("hello")
    repo.index.add("file1.py")
    repo.index.write()
    tree = repo.index.write_tree()
    c1 = repo.create_commit("refs/heads/main", sig, sig, "First", tree, [])

    (tmp_path / "file2.py").write_text("world")
    repo.index.add("file2.py")
    repo.index.write()
    tree2 = repo.index.write_tree()
    c2 = repo.create_commit("refs/heads/main", sig2, sig2, "Second", tree2, [c1])

    (tmp_path / "file3.py").write_text("!")
    repo.index.add("file3.py")
    repo.index.write()
    tree3 = repo.index.write_tree()
    repo.create_commit("refs/heads/main", sig, sig, "Third", tree3, [c2])

    repo.set_head("refs/heads/main")
    return repo


def test_compute_stats_basic(repo_with_commits):
    """Stats engine counts commits, files, and contributors correctly."""
    engine = StatsEngine(repo_with_commits)
    stats = engine.compute_stats()
    assert stats.total_commits == 3
    assert stats.tracked_files == 3
    assert len(stats.contributors) == 2
    # Alice has 2 commits, Bob has 1
    assert stats.contributors[0].name == "Alice"
    assert stats.contributors[0].commit_count == 2
    assert stats.contributors[1].name == "Bob"
    assert stats.total_branches >= 1
    assert stats.first_commit_date is not None
    assert stats.last_commit_date is not None
    assert stats.repository_size_mb > 0


def test_compute_stats_empty_repo(tmp_path):
    """Stats engine handles unborn HEAD gracefully."""
    repo = pygit2.init_repository(str(tmp_path), initial_head="main")
    engine = StatsEngine(repo)
    stats = engine.compute_stats()
    assert stats.total_commits == 0
    assert stats.tracked_files == 0
    assert len(stats.contributors) == 0


def test_compute_stats_tags_counted(repo_with_commits):
    """Tags are counted in the stats."""
    repo = repo_with_commits
    head_oid = repo.head.target
    repo.references.create("refs/tags/v1.0", head_oid)

    engine = StatsEngine(repo)
    stats = engine.compute_stats()
    assert stats.total_tags == 1


def test_compute_stats_branches_counted(repo_with_commits):
    """Branches are counted in the stats."""
    repo = repo_with_commits
    head_oid = repo.head.target
    repo.branches.local.create("feature", repo.get(head_oid))

    engine = StatsEngine(repo)
    stats = engine.compute_stats()
    # main + feature
    assert stats.total_branches >= 2


def test_compute_stats_date_ordering(repo_with_commits):
    """First commit date is earlier than or equal to last commit date."""
    engine = StatsEngine(repo_with_commits)
    stats = engine.compute_stats()
    assert stats.first_commit_date is not None
    assert stats.last_commit_date is not None
    assert stats.first_commit_date <= stats.last_commit_date
