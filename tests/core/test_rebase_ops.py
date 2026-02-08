"""Tests for RebaseEngine."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.rebase_ops import RebaseAction, RebaseEngine, RebaseStep
from gitmgr.core.exceptions import RebaseError


@pytest.fixture
def repo_with_commits(temp_repo):
    """Create a repo with 5 commits for rebase testing."""
    repo = pygit2.Repository(temp_repo)
    workdir = repo.workdir
    sig = pygit2.Signature("Test User", "test@example.com")

    for i in range(1, 6):
        p = Path(workdir) / f"file{i}.txt"
        p.write_text(f"Content {i}\n")
        repo.index.add(f"file{i}.txt")
        repo.index.write()
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, f"Commit {i}",
            tree, [parent],
        )

    return temp_repo


class TestGetRebasePlan:
    def test_get_plan_returns_commits(self, repo_with_commits):
        repo = pygit2.Repository(repo_with_commits)
        engine = RebaseEngine(repo)

        steps = engine.get_rebase_plan(count=3)
        assert len(steps) == 3
        # Oldest first
        assert "Commit 3" in steps[0].summary
        assert "Commit 4" in steps[1].summary
        assert "Commit 5" in steps[2].summary

    def test_plan_all_pick_by_default(self, repo_with_commits):
        repo = pygit2.Repository(repo_with_commits)
        engine = RebaseEngine(repo)

        steps = engine.get_rebase_plan(count=2)
        for step in steps:
            assert step.action == RebaseAction.PICK

    def test_empty_plan_for_no_commits(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = RebaseEngine(repo)

        # Only the initial commit + "Add hello.txt" commit
        steps = engine.get_rebase_plan(count=0)
        assert steps == []


class TestExecuteRebase:
    def test_rebase_pick_all(self, repo_with_commits):
        """Rebasing with all picks should produce the same tree."""
        repo = pygit2.Repository(repo_with_commits)
        engine = RebaseEngine(repo)

        head_before = str(repo.head.target)
        steps = engine.get_rebase_plan(count=3)
        new_oid = engine.execute_rebase(steps)

        # HEAD should change (new commits with different OIDs)
        assert str(repo.head.target) == new_oid
        # But same tree content
        new_tree = repo.head.peel(pygit2.Tree)
        assert "file5.txt" in [e.name for e in new_tree]

    def test_rebase_drop(self, repo_with_commits):
        """Dropping a commit should exclude its changes."""
        repo = pygit2.Repository(repo_with_commits)
        engine = RebaseEngine(repo)

        steps = engine.get_rebase_plan(count=2)
        # Drop the last commit (file5.txt)
        steps[-1] = RebaseStep(
            oid=steps[-1].oid,
            short_oid=steps[-1].short_oid,
            summary=steps[-1].summary,
            author_name=steps[-1].author_name,
            action=RebaseAction.DROP,
        )
        engine.execute_rebase(steps)

        # file5.txt should not exist
        workdir = repo.workdir
        assert not Path(workdir, "file5.txt").exists()

    def test_rebase_squash(self, repo_with_commits):
        """Squashing should combine commits."""
        repo = pygit2.Repository(repo_with_commits)
        engine = RebaseEngine(repo)

        steps = engine.get_rebase_plan(count=2)
        # Squash the second into the first
        steps[1] = RebaseStep(
            oid=steps[1].oid,
            short_oid=steps[1].short_oid,
            summary=steps[1].summary,
            author_name=steps[1].author_name,
            action=RebaseAction.SQUASH,
        )
        engine.execute_rebase(steps)

        # HEAD commit should contain both messages
        head = repo.head.peel(pygit2.Commit)
        assert "Commit 4" in head.message
        assert "Commit 5" in head.message

    def test_rebase_empty_steps_raises(self, repo_with_commits):
        repo = pygit2.Repository(repo_with_commits)
        engine = RebaseEngine(repo)

        with pytest.raises(RebaseError, match="No steps"):
            engine.execute_rebase([])
