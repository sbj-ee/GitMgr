"""Tests for DiffEngine."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.datatypes import FileStatus
from gitmgr.core.diff_engine import DiffEngine


class TestDiffWorkdir:
    """Tests for working directory diffs."""

    def test_no_changes_no_diff(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = DiffEngine(repo)
        diffs = engine.diff_workdir()
        assert diffs == []

    def test_modified_file_diff(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)

        diffs = engine.diff_workdir()
        paths = {d.new_path for d in diffs}
        assert "hello.txt" in paths

    def test_modified_file_has_hunks(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)

        diffs = engine.diff_workdir()
        hello_diff = next(d for d in diffs if d.new_path == "hello.txt")
        assert len(hello_diff.hunks) > 0
        assert hello_diff.status == FileStatus.MODIFIED

    def test_modified_diff_has_lines(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)

        diffs = engine.diff_workdir()
        hello_diff = next(d for d in diffs if d.new_path == "hello.txt")
        hunk = hello_diff.hunks[0]
        assert len(hunk.lines) > 0

        # Should have a removal and an addition
        origins = {line.origin for line in hunk.lines}
        assert "-" in origins
        assert "+" in origins

    def test_untracked_file_in_diff(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)

        diffs = engine.diff_workdir()
        new_diff = next(
            (d for d in diffs if d.new_path == "newfile.txt"), None
        )
        assert new_diff is not None
        assert new_diff.status == FileStatus.UNTRACKED

    def test_deleted_file_diff(self, temp_repo_with_files):
        (Path(temp_repo_with_files) / "hello.txt").unlink()

        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)

        diffs = engine.diff_workdir()
        deleted = next(d for d in diffs if d.old_path == "hello.txt")
        assert deleted.status == FileStatus.DELETED


class TestDiffStaged:
    """Tests for staged (index vs HEAD) diffs."""

    def test_no_staged_no_diff(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)
        diffs = engine.diff_staged()
        assert diffs == []

    def test_staged_file_shows_in_diff(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        repo.index.add("hello.txt")
        repo.index.write()

        engine = DiffEngine(repo)
        diffs = engine.diff_staged()
        assert len(diffs) > 0
        assert any(d.new_path == "hello.txt" for d in diffs)

    def test_staged_new_file(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        repo.index.add("newfile.txt")
        repo.index.write()

        engine = DiffEngine(repo)
        diffs = engine.diff_staged()
        new_diff = next(d for d in diffs if d.new_path == "newfile.txt")
        assert new_diff.status == FileStatus.ADDED


class TestDiffCommit:
    """Tests for commit diffs."""

    def test_diff_initial_commit(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = DiffEngine(repo)

        head_oid = str(repo.head.target)
        diffs = engine.diff_commit(head_oid)
        # Initial commit with empty tree - no files
        assert diffs == []

    def test_diff_commit_with_file(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)

        head_oid = str(repo.head.target)
        diffs = engine.diff_commit(head_oid)
        assert len(diffs) == 1
        assert diffs[0].new_path == "hello.txt"
        assert diffs[0].status == FileStatus.ADDED


class TestDiffFile:
    """Tests for single-file diffs."""

    def test_diff_file_workdir(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)

        result = engine.diff_file_workdir("hello.txt")
        assert result is not None
        assert result.new_path == "hello.txt"
        assert len(result.hunks) > 0

    def test_diff_file_workdir_not_found(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)

        result = engine.diff_file_workdir("nonexistent.txt")
        assert result is None

    def test_diff_file_staged(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        repo.index.add("hello.txt")
        repo.index.write()

        engine = DiffEngine(repo)
        result = engine.diff_file_staged("hello.txt")
        assert result is not None
        assert result.new_path == "hello.txt"


class TestDiffStats:
    """Tests for diff statistics (additions/deletions)."""

    def test_modified_file_has_stats(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)

        diffs = engine.diff_workdir()
        hello_diff = next(d for d in diffs if d.new_path == "hello.txt")
        # Modified file: 1 line removed ("Hello, World!"), 1 line added ("Modified content")
        assert hello_diff.additions > 0
        assert hello_diff.deletions > 0

    def test_added_file_has_only_additions(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        # Stage the new file so it shows as ADDED with hunks
        repo.index.add("newfile.txt")
        repo.index.write()

        engine = DiffEngine(repo)
        diffs = engine.diff_staged()
        new_diff = next(d for d in diffs if d.new_path == "newfile.txt")
        assert new_diff.additions > 0
        assert new_diff.deletions == 0

    def test_deleted_file_has_only_deletions(self, temp_repo_with_files):
        (Path(temp_repo_with_files) / "hello.txt").unlink()

        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)

        diffs = engine.diff_workdir()
        deleted = next(d for d in diffs if d.old_path == "hello.txt")
        assert deleted.additions == 0
        assert deleted.deletions > 0

    def test_commit_diff_has_stats(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = DiffEngine(repo)

        head_oid = str(repo.head.target)
        diffs = engine.diff_commit(head_oid)
        # The commit added hello.txt
        assert len(diffs) == 1
        assert diffs[0].additions > 0
