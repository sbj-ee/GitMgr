"""Tests for StashEngine."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.exceptions import StashError
from gitmgr.core.stash_ops import StashEngine


@pytest.fixture
def stashable_repo(temp_repo_with_files):
    """A repo with uncommitted changes suitable for stashing."""
    return temp_repo_with_files


class TestStashSave:
    def test_save_stash(self, stashable_repo):
        repo = pygit2.Repository(stashable_repo)
        engine = StashEngine(repo)

        oid = engine.save(message="test stash")
        assert oid is not None
        assert len(oid) > 0

    def test_save_stash_cleans_workdir(self, stashable_repo):
        repo = pygit2.Repository(stashable_repo)
        engine = StashEngine(repo)

        engine.save(message="test stash")

        # Working directory should be clean after stash
        content = (Path(stashable_repo) / "hello.txt").read_text()
        assert content == "Hello, World!\n"

    def test_save_stash_includes_untracked(self, stashable_repo):
        repo = pygit2.Repository(stashable_repo)
        engine = StashEngine(repo)

        engine.save(message="with untracked", include_untracked=True)

        # Untracked file should be gone
        assert not (Path(stashable_repo) / "newfile.txt").exists()

    def test_save_nothing_to_stash(self, temp_repo):
        """Stashing a clean repo should fail."""
        repo = pygit2.Repository(temp_repo)
        engine = StashEngine(repo)

        with pytest.raises(StashError):
            engine.save(message="nothing")


class TestStashApply:
    def test_apply_stash(self, stashable_repo):
        repo = pygit2.Repository(stashable_repo)
        engine = StashEngine(repo)

        engine.save(message="test stash")

        # Verify clean
        content = (Path(stashable_repo) / "hello.txt").read_text()
        assert content == "Hello, World!\n"

        # Apply should restore changes
        engine.apply(0)
        content = (Path(stashable_repo) / "hello.txt").read_text()
        assert content == "Hello, GitMgr!\n"

    def test_apply_invalid_index_raises(self, stashable_repo):
        repo = pygit2.Repository(stashable_repo)
        engine = StashEngine(repo)

        with pytest.raises(StashError):
            engine.apply(99)


class TestStashPop:
    def test_pop_stash(self, stashable_repo):
        repo = pygit2.Repository(stashable_repo)
        engine = StashEngine(repo)

        engine.save(message="test stash")
        engine.pop(0)

        # Changes should be restored
        content = (Path(stashable_repo) / "hello.txt").read_text()
        assert content == "Hello, GitMgr!\n"


class TestStashDrop:
    def test_drop_stash(self, stashable_repo):
        repo = pygit2.Repository(stashable_repo)
        engine = StashEngine(repo)

        engine.save(message="test stash")

        # Drop should succeed
        engine.drop(0)

        # Applying should now fail (stash was dropped)
        with pytest.raises(StashError):
            engine.apply(0)

    def test_drop_invalid_index_raises(self, stashable_repo):
        repo = pygit2.Repository(stashable_repo)
        engine = StashEngine(repo)

        with pytest.raises(StashError):
            engine.drop(99)
