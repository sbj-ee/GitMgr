"""Tests for CommitEngine."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.commit_ops import CommitEngine
from gitmgr.core.exceptions import CommitError


@pytest.fixture
def repo_with_staged(temp_repo_with_files):
    """Repo with hello.txt modifications staged."""
    repo = pygit2.Repository(temp_repo_with_files)
    # Set user config
    repo.config["user.name"] = "Test User"
    repo.config["user.email"] = "test@example.com"
    repo.index.add("hello.txt")
    repo.index.write()
    return temp_repo_with_files


class TestCreateCommit:
    def test_create_commit(self, repo_with_staged):
        repo = pygit2.Repository(repo_with_staged)
        engine = CommitEngine(repo)

        oid = engine.create_commit("Test commit message")
        assert len(oid) == 40

        # Verify commit exists
        commit = repo.get(pygit2.Oid(hex=oid))
        assert commit.message == "Test commit message"

    def test_commit_updates_head(self, repo_with_staged):
        repo = pygit2.Repository(repo_with_staged)
        old_head = str(repo.head.target)

        engine = CommitEngine(repo)
        new_oid = engine.create_commit("New commit")

        assert str(repo.head.target) == new_oid
        assert new_oid != old_head

    def test_commit_has_correct_parent(self, repo_with_staged):
        repo = pygit2.Repository(repo_with_staged)
        old_head = str(repo.head.target)

        engine = CommitEngine(repo)
        new_oid = engine.create_commit("New commit")

        commit = repo.get(pygit2.Oid(hex=new_oid))
        assert str(commit.parent_ids[0]) == old_head


class TestAmendCommit:
    def test_amend_message(self, repo_with_staged):
        repo = pygit2.Repository(repo_with_staged)
        engine = CommitEngine(repo)

        # First create a commit
        engine.create_commit("Original message")
        head_before = str(repo.head.target)

        # Stage something for amend
        repo.index.add("newfile.txt")
        repo.index.write()

        oid = engine.amend_commit(message="Amended message")

        # HEAD should change
        assert str(repo.head.target) == oid
        assert oid != head_before

        commit = repo.get(pygit2.Oid(hex=oid))
        assert commit.message == "Amended message"

    def test_amend_preserves_message_when_none(self, repo_with_staged):
        repo = pygit2.Repository(repo_with_staged)
        engine = CommitEngine(repo)

        engine.create_commit("Keep this message")

        oid = engine.amend_commit()  # message=None
        commit = repo.get(pygit2.Oid(hex=oid))
        assert commit.message == "Keep this message"


class TestCherryPick:
    def test_cherry_pick_commit(self, temp_repo_with_branches):
        """Cherry-pick a commit from feature onto main."""
        repo = pygit2.Repository(temp_repo_with_branches)
        repo.config["user.name"] = "Test User"
        repo.config["user.email"] = "test@example.com"

        # Checkout feature and make a commit
        feature = repo.branches["feature"]
        repo.checkout(feature)

        workdir = repo.workdir
        Path(workdir, "feature_file.txt").write_text("Feature content\n")
        repo.index.add("feature_file.txt")
        repo.index.write()

        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        feature_oid = repo.create_commit(
            "refs/heads/feature", sig, sig, "Feature commit",
            tree, [repo.head.target],
        )

        # Switch back to main
        main = repo.branches["main"]
        repo.checkout(main)

        # Cherry-pick the feature commit
        engine = CommitEngine(repo)
        new_oid = engine.cherry_pick(str(feature_oid))

        # Verify the new commit exists with same message
        new_commit = repo.get(pygit2.Oid(hex=new_oid))
        assert new_commit.message == "Feature commit"
        assert str(new_commit.parent_ids[0]) == str(main.target)

        # Verify file exists
        assert Path(workdir, "feature_file.txt").exists()

    def test_cherry_pick_nonexistent_raises(self, repo_with_staged):
        repo = pygit2.Repository(repo_with_staged)
        repo.config["user.name"] = "Test User"
        repo.config["user.email"] = "test@example.com"
        engine = CommitEngine(repo)

        fake_oid = "0" * 40
        with pytest.raises(CommitError):
            engine.cherry_pick(fake_oid)
