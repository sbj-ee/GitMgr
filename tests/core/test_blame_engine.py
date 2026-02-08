"""Tests for BlameEngine."""

import pygit2
import pytest

from gitmgr.core.blame_engine import BlameEngine


class TestBlameFile:
    def test_blame_committed_file(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = BlameEngine(repo)

        result = engine.blame_file("hello.txt")

        assert len(result) >= 1
        assert result[0].line_number == 1
        assert result[0].author_name == "Test User"
        assert result[0].content == "Hello, World!"
        assert len(result[0].commit_oid) > 0

    def test_blame_nonexistent_file(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = BlameEngine(repo)

        result = engine.blame_file("nonexistent.txt")
        assert result == []

    def test_blame_has_correct_line_numbers(self, temp_repo):
        """Create a multi-line file and verify line numbers."""
        repo = pygit2.Repository(temp_repo)
        from pathlib import Path

        # Create a multi-line file
        multi = Path(repo.workdir) / "multi.txt"
        multi.write_text("line1\nline2\nline3\n")
        repo.index.add("multi.txt")
        repo.index.write()

        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Add multi.txt", tree, [parent]
        )

        engine = BlameEngine(repo)
        result = engine.blame_file("multi.txt")

        assert len(result) == 3
        assert result[0].line_number == 1
        assert result[1].line_number == 2
        assert result[2].line_number == 3
        assert result[0].content == "line1"
        assert result[1].content == "line2"
        assert result[2].content == "line3"
