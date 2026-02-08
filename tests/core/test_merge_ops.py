"""Tests for MergeEngine."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.exceptions import MergeError
from gitmgr.core.merge_ops import MergeEngine


@pytest.fixture
def mergeable_repo(temp_repo_with_files):
    """Repo with a feature branch that has diverged from main.

    main: Initial commit -> Add hello.txt
    feature: Initial commit -> Add hello.txt -> Add feature.txt
    """
    repo = pygit2.Repository(temp_repo_with_files)

    # Discard working dir changes to hello.txt first
    hello = Path(repo.workdir) / "hello.txt"
    head_tree = repo.head.peel(pygit2.Tree)
    entry = head_tree["hello.txt"]
    blob = repo.get(entry.id)
    hello.write_bytes(blob.data)

    # Remove untracked newfile.txt
    newfile = Path(repo.workdir) / "newfile.txt"
    if newfile.exists():
        newfile.unlink()

    # Create feature branch from current HEAD
    repo.branches.create("feature", repo.head.peel())

    # Checkout feature branch
    repo.checkout(repo.branches["feature"])

    # Add a commit on feature
    feature_file = Path(repo.workdir) / "feature.txt"
    feature_file.write_text("Feature content\n")
    repo.index.add("feature.txt")
    repo.index.write()
    sig = pygit2.Signature("Test User", "test@example.com")
    tree = repo.index.write_tree()
    parent = repo.head.target
    repo.create_commit(
        "refs/heads/feature", sig, sig, "Add feature.txt", tree, [parent]
    )

    # Switch back to main
    repo.checkout(repo.branches["main"])

    return temp_repo_with_files


class TestMergeBranch:
    def test_fast_forward_merge(self, mergeable_repo):
        repo = pygit2.Repository(mergeable_repo)
        engine = MergeEngine(repo)

        result = engine.merge_branch("feature")
        assert result["result"] == "fast_forward"

        # Feature file should now exist on main
        assert (Path(repo.workdir) / "feature.txt").exists()

    def test_merge_nonexistent_branch_raises(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = MergeEngine(repo)

        with pytest.raises(MergeError, match="not found"):
            engine.merge_branch("nonexistent")

    def test_merge_already_up_to_date(self, mergeable_repo):
        repo = pygit2.Repository(mergeable_repo)
        engine = MergeEngine(repo)

        # Fast-forward to feature first
        engine.merge_branch("feature")

        # Merge again - should be up to date
        result = engine.merge_branch("feature")
        assert result["result"] == "up_to_date"


class TestMergeWithConflicts:
    def test_merge_conflict(self, mergeable_repo):
        """Create a conflicting scenario and verify conflicts are detected."""
        repo = pygit2.Repository(mergeable_repo)

        # Add a conflicting change on main
        hello = Path(repo.workdir) / "hello.txt"
        hello.write_text("Main version\n")
        repo.index.add("hello.txt")
        repo.index.write()
        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Modify hello.txt on main",
            tree, [parent]
        )

        # Add a conflicting change on feature
        repo.checkout(repo.branches["feature"])
        hello.write_text("Feature version\n")
        repo.index.add("hello.txt")
        repo.index.write()
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/feature", sig, sig, "Modify hello.txt on feature",
            tree, [parent]
        )

        # Switch back to main and merge
        repo.checkout(repo.branches["main"])
        engine = MergeEngine(repo)
        result = engine.merge_branch("feature")

        assert result["result"] == "conflicts"
        assert "hello.txt" in result["conflicts"]


class TestMergeAbort:
    def test_abort_merge(self, mergeable_repo):
        repo = pygit2.Repository(mergeable_repo)
        engine = MergeEngine(repo)

        # Create a conflict scenario (same as above)
        hello = Path(repo.workdir) / "hello.txt"
        hello.write_text("Main version\n")
        repo.index.add("hello.txt")
        repo.index.write()
        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Main change",
            tree, [parent]
        )

        repo.checkout(repo.branches["feature"])
        hello.write_text("Feature version\n")
        repo.index.add("hello.txt")
        repo.index.write()
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/feature", sig, sig, "Feature change",
            tree, [parent]
        )

        repo.checkout(repo.branches["main"])
        engine.merge_branch("feature")

        # Abort should restore to pre-merge state
        engine.abort()

        content = hello.read_text()
        assert content == "Main version\n"


class TestGetConflicts:
    def test_no_conflicts(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = MergeEngine(repo)

        conflicts = engine.get_conflicts()
        assert conflicts == []
