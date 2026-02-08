"""Tests for ReflogEngine."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.reflog_ops import ReflogEngine
from gitmgr.core.exceptions import RepositoryError


class TestListEntries:
    def test_list_head_reflog(self, temp_repo_with_files):
        """HEAD reflog should have entries after commits."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = ReflogEngine(repo)

        entries = engine.list_entries()
        assert len(entries) >= 1
        assert entries[0].oid  # Most recent entry has a valid OID
        assert entries[0].committer_name

    def test_list_empty_reflog(self, temp_repo):
        """Reflog for a non-existent ref returns empty list."""
        repo = pygit2.Repository(temp_repo)
        engine = ReflogEngine(repo)

        entries = engine.list_entries(ref="refs/heads/nonexistent")
        assert entries == []

    def test_list_reflog_max_count(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = ReflogEngine(repo)

        entries = engine.list_entries(max_count=1)
        assert len(entries) <= 1


class TestUndoTo:
    def test_mixed_reset(self, temp_repo_with_files):
        """Mixed reset should move HEAD but keep changes in workdir."""
        repo = pygit2.Repository(temp_repo_with_files)
        repo.config["user.name"] = "Test User"
        repo.config["user.email"] = "test@example.com"

        # Get initial HEAD
        initial_head = str(repo.head.target)

        # Make a new commit
        repo.index.add("hello.txt")
        repo.index.write()
        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        new_oid = repo.create_commit(
            "refs/heads/main", sig, sig, "Extra commit",
            tree, [repo.head.target],
        )

        assert str(repo.head.target) == str(new_oid)

        # Reset back
        engine = ReflogEngine(repo)
        engine.undo_to(initial_head, hard=False)

        assert str(repo.head.target) == initial_head

    def test_hard_reset(self, temp_repo_with_files):
        """Hard reset should discard working directory changes."""
        repo = pygit2.Repository(temp_repo_with_files)
        repo.config["user.name"] = "Test User"
        repo.config["user.email"] = "test@example.com"
        workdir = repo.workdir

        initial_head = str(repo.head.target)

        # Make and commit a change
        Path(workdir, "hello.txt").write_text("changed content\n")
        repo.index.add("hello.txt")
        repo.index.write()
        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        repo.create_commit(
            "refs/heads/main", sig, sig, "Extra commit",
            tree, [repo.head.target],
        )

        # Hard reset back
        engine = ReflogEngine(repo)
        engine.undo_to(initial_head, hard=True)

        assert str(repo.head.target) == initial_head
        # File should be restored to initial state
        content = Path(workdir, "hello.txt").read_text()
        assert "changed content" not in content

    def test_undo_to_nonexistent_raises(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = ReflogEngine(repo)

        with pytest.raises(RepositoryError):
            engine.undo_to("0" * 40)
