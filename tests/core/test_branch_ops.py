"""Tests for BranchEngine."""

import datetime

import pygit2
import pytest

from gitmgr.core.branch_ops import BranchEngine
from gitmgr.core.exceptions import BranchError


class TestCreateBranch:
    def test_create_branch(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = BranchEngine(repo)

        info = engine.create_branch("feature")
        assert info.name == "feature"
        assert not info.is_head
        assert not info.is_remote
        assert "feature" in repo.branches.local

    def test_create_branch_at_oid(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = BranchEngine(repo)

        # Create branch at first commit
        walker = repo.walk(repo.head.target, pygit2.GIT_SORT_TIME)
        commits = list(walker)
        first_oid = str(commits[-1].id)

        info = engine.create_branch("old-branch", target_oid=first_oid)
        assert info.target_oid == first_oid

    def test_create_duplicate_branch_raises(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = BranchEngine(repo)

        engine.create_branch("feature")
        with pytest.raises(BranchError):
            engine.create_branch("feature")


class TestCheckoutBranch:
    def test_checkout_branch(self, temp_repo_with_branches):
        repo = pygit2.Repository(temp_repo_with_branches)
        engine = BranchEngine(repo)

        engine.checkout_branch("feature")
        assert repo.head.shorthand == "feature"

    def test_checkout_nonexistent_raises(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = BranchEngine(repo)

        with pytest.raises(BranchError):
            engine.checkout_branch("nonexistent")


class TestRenameBranch:
    def test_rename_branch(self, temp_repo_with_branches):
        repo = pygit2.Repository(temp_repo_with_branches)
        engine = BranchEngine(repo)

        engine.rename_branch("feature", "feature-v2")
        assert "feature-v2" in repo.branches.local
        assert "feature" not in repo.branches.local


class TestAutoStash:
    def test_checkout_with_auto_stash_dirty(self, temp_repo_with_branches):
        """Dirty repo auto-stashes and checks out successfully."""
        repo = pygit2.Repository(temp_repo_with_branches)
        engine = BranchEngine(repo)

        # Working copy is already dirty (hello.txt modified + newfile.txt untracked)
        result = engine.checkout_branch_with_auto_stash("feature")

        assert repo.head.shorthand == "feature"
        assert result["stashed_from"] == "main"
        assert result["auto_stash_oid"] is not None
        # Working directory should be clean after auto-stash
        status = repo.status()
        dirty = {
            p for p, f in status.items()
            if f != pygit2.GIT_STATUS_CURRENT
            and not (f & pygit2.GIT_STATUS_IGNORED)
        }
        assert len(dirty) == 0

    def test_checkout_with_auto_stash_clean(self, temp_repo_with_branches):
        """Clean repo returns no stash info."""
        repo = pygit2.Repository(temp_repo_with_branches)
        engine = BranchEngine(repo)

        # Reset working copy to clean state
        repo.checkout_head(strategy=pygit2.GIT_CHECKOUT_FORCE)
        from pathlib import Path
        newfile = Path(repo.workdir) / "newfile.txt"
        if newfile.exists():
            newfile.unlink()

        result = engine.checkout_branch_with_auto_stash("feature")

        assert repo.head.shorthand == "feature"
        assert result["stashed_from"] is None
        assert result["auto_stash_oid"] is None

    def test_checkout_with_auto_stash_disabled(self, temp_repo_with_branches):
        """auto_stash=False skips stashing."""
        repo = pygit2.Repository(temp_repo_with_branches)
        engine = BranchEngine(repo)

        result = engine.checkout_branch_with_auto_stash(
            "feature", auto_stash=False,
        )

        assert repo.head.shorthand == "feature"
        assert result["stashed_from"] is None
        assert result["auto_stash_oid"] is None


class TestDeleteBranch:
    def test_delete_branch(self, temp_repo_with_branches):
        repo = pygit2.Repository(temp_repo_with_branches)
        engine = BranchEngine(repo)

        engine.delete_branch("feature")
        assert "feature" not in repo.branches.local

    def test_delete_current_branch_raises(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = BranchEngine(repo)

        with pytest.raises(BranchError, match="current branch"):
            engine.delete_branch("main")


class TestBranchLastCommitDate:
    def test_get_branch_last_commit_date(self, temp_repo_with_branches):
        """The last commit date on a branch is a datetime."""
        repo = pygit2.Repository(temp_repo_with_branches)
        engine = BranchEngine(repo)

        dt = engine.get_branch_last_commit_date("feature")
        assert isinstance(dt, datetime.datetime)
        assert dt.tzinfo is not None  # should be timezone-aware


class TestIsBranchMerged:
    def test_is_branch_merged_true(self, temp_repo_with_branches):
        """Branch at same commit as main is considered merged."""
        repo = pygit2.Repository(temp_repo_with_branches)
        engine = BranchEngine(repo)

        # feature was created at the same commit as main
        assert engine.is_branch_merged("feature", "main") is True

    def test_is_branch_merged_false(self, temp_repo_with_branches):
        """Branch with an extra commit is not merged into main."""
        repo = pygit2.Repository(temp_repo_with_branches)
        engine = BranchEngine(repo)

        # Checkout feature and add a commit
        engine.checkout_branch("feature")
        from pathlib import Path
        feature_file = Path(repo.workdir) / "feature.txt"
        feature_file.write_text("feature work\n")
        repo.index.add("feature.txt")
        repo.index.write()
        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/feature", sig, sig, "Feature commit", tree, [parent]
        )

        assert engine.is_branch_merged("feature", "main") is False


class TestListStaleBranches:
    def test_list_stale_branches(self, temp_repo_with_branches):
        """With days=0 every non-HEAD branch should be stale."""
        repo = pygit2.Repository(temp_repo_with_branches)
        engine = BranchEngine(repo)

        stale = engine.list_stale_branches(days=0)
        # HEAD is main, so "feature" should appear as stale
        names = [s.branch.name for s in stale]
        assert "feature" in names

        # Verify StaleBranchInfo fields
        feature_stale = [s for s in stale if s.branch.name == "feature"][0]
        assert isinstance(feature_stale.last_commit_date, datetime.datetime)
        assert feature_stale.days_stale >= 0
