"""Tests for StagingEngine."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.staging import StagingEngine
from gitmgr.core.exceptions import StagingError


class TestStageFile:
    """Tests for staging entire files."""

    def test_stage_modified_file(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        engine.stage_file("hello.txt")

        # Verify the file is now staged
        status = repo.status()
        flags = status.get("hello.txt", 0)
        assert flags & pygit2.GIT_STATUS_INDEX_MODIFIED

    def test_stage_untracked_file(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        engine.stage_file("newfile.txt")

        status = repo.status()
        flags = status.get("newfile.txt", 0)
        assert flags & pygit2.GIT_STATUS_INDEX_NEW

    def test_stage_deleted_file(self, temp_repo_with_files):
        """Staging a deleted file should remove it from the index."""
        repo_path = temp_repo_with_files
        (Path(repo_path) / "hello.txt").unlink()

        repo = pygit2.Repository(repo_path)
        engine = StagingEngine(repo)
        engine.stage_file("hello.txt")

        status = repo.status()
        flags = status.get("hello.txt", 0)
        assert flags & pygit2.GIT_STATUS_INDEX_DELETED


class TestUnstageFile:
    """Tests for unstaging files."""

    def test_unstage_modified_file(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # Stage first
        engine.stage_file("hello.txt")
        # Verify staged
        flags = repo.status().get("hello.txt", 0)
        assert flags & pygit2.GIT_STATUS_INDEX_MODIFIED

        # Unstage
        engine.unstage_file("hello.txt")

        # Should no longer be in index (but still modified in workdir)
        flags = repo.status().get("hello.txt", 0)
        assert not (flags & pygit2.GIT_STATUS_INDEX_MODIFIED)
        assert flags & pygit2.GIT_STATUS_WT_MODIFIED

    def test_unstage_new_file(self, temp_repo_with_files):
        """Unstaging a newly added file removes it from the index."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        engine.stage_file("newfile.txt")
        engine.unstage_file("newfile.txt")

        flags = repo.status().get("newfile.txt", 0)
        assert not (flags & pygit2.GIT_STATUS_INDEX_NEW)
        assert flags & pygit2.GIT_STATUS_WT_NEW


class TestStageAll:
    """Tests for staging all changes."""

    def test_stage_all(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        engine.stage_all()

        status = repo.status()
        for filepath, flags in status.items():
            # Everything should be in the index now
            wt_flags = (
                pygit2.GIT_STATUS_WT_MODIFIED
                | pygit2.GIT_STATUS_WT_NEW
                | pygit2.GIT_STATUS_WT_DELETED
            )
            assert not (flags & wt_flags), f"{filepath} still has workdir changes"


class TestUnstageAll:
    """Tests for unstaging all changes."""

    def test_unstage_all(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        engine.stage_all()
        engine.unstage_all()

        status = repo.status()
        for filepath, flags in status.items():
            index_flags = (
                pygit2.GIT_STATUS_INDEX_NEW
                | pygit2.GIT_STATUS_INDEX_MODIFIED
                | pygit2.GIT_STATUS_INDEX_DELETED
            )
            assert not (flags & index_flags), f"{filepath} still staged"


class TestStageHunk:
    """Tests for staging individual hunks."""

    def test_stage_hunk(self, temp_repo_with_files):
        """Stage a single hunk of a modified file."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # hello.txt is modified (Hello, World! -> Hello, GitMgr!)
        engine.stage_hunk("hello.txt", 0)

        # File should now be staged
        status = repo.status()
        flags = status.get("hello.txt", 0)
        assert flags & pygit2.GIT_STATUS_INDEX_MODIFIED

    def test_stage_hunk_invalid_index_raises(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        with pytest.raises(StagingError, match="out of range"):
            engine.stage_hunk("hello.txt", 99)

    def test_stage_hunk_no_diff_raises(self, temp_repo):
        """Staging a hunk for a file with no diff should raise."""
        repo = pygit2.Repository(temp_repo)
        engine = StagingEngine(repo)

        with pytest.raises(StagingError, match="No diff found"):
            engine.stage_hunk("nonexistent.txt", 0)


class TestUnstageHunk:
    """Tests for unstaging individual hunks."""

    def test_unstage_hunk(self, temp_repo_with_files):
        """Unstage a single hunk that was previously staged."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # Stage the file first
        engine.stage_file("hello.txt")
        flags = repo.status().get("hello.txt", 0)
        assert flags & pygit2.GIT_STATUS_INDEX_MODIFIED

        # Unstage the hunk
        engine.unstage_hunk("hello.txt", 0)

        # Should no longer be staged
        flags = repo.status().get("hello.txt", 0)
        assert not (flags & pygit2.GIT_STATUS_INDEX_MODIFIED)
        assert flags & pygit2.GIT_STATUS_WT_MODIFIED

    def test_unstage_hunk_invalid_index_raises(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # Stage the file first so there's something to unstage
        engine.stage_file("hello.txt")

        with pytest.raises(StagingError, match="out of range"):
            engine.unstage_hunk("hello.txt", 99)


class TestStageLines:
    """Tests for staging individual lines within a hunk."""

    @pytest.fixture
    def multiline_repo(self, temp_repo):
        """Create a repo with a multi-line file with several changes."""
        repo = pygit2.Repository(temp_repo)
        workdir = repo.workdir

        # Create and commit a multi-line file
        p = Path(workdir) / "multi.txt"
        p.write_text("line1\nline2\nline3\nline4\nline5\n")
        repo.index.add("multi.txt")
        repo.index.write()

        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Add multi.txt", tree, [parent]
        )

        # Modify multiple lines in the working directory
        p.write_text("line1\nLINE2\nline3\nLINE4\nline5\n")

        return temp_repo

    def test_stage_selected_lines(self, multiline_repo):
        """Stage only one changed line, leaving the other unstaged."""
        repo = pygit2.Repository(multiline_repo)
        engine = StagingEngine(repo)

        # Get the diff to find line indices
        repo.index.read()
        diff = repo.index.diff_to_workdir(
            flags=pygit2.GIT_DIFF_INCLUDE_UNTRACKED,
        )
        patch = None
        for p in diff:
            if p.delta.new_file.path == "multi.txt":
                patch = p
                break
        assert patch is not None

        # Find the "+" lines (LINE2 and LINE4 additions)
        hunk = list(patch.hunks)[0]
        plus_indices = [
            i for i, line in enumerate(hunk.lines) if line.origin == "+"
        ]
        assert len(plus_indices) >= 1

        # Stage only the first "+" line
        engine.stage_lines("multi.txt", 0, {plus_indices[0]})

        # File should be both staged and modified (partially staged)
        status = repo.status()
        flags = status.get("multi.txt", 0)
        assert flags & pygit2.GIT_STATUS_INDEX_MODIFIED
        assert flags & pygit2.GIT_STATUS_WT_MODIFIED

    def test_stage_lines_invalid_hunk_raises(self, multiline_repo):
        repo = pygit2.Repository(multiline_repo)
        engine = StagingEngine(repo)

        with pytest.raises(StagingError, match="out of range"):
            engine.stage_lines("multi.txt", 99, {0})


class TestUnstageLines:
    """Tests for unstaging individual lines."""

    @pytest.fixture
    def staged_multiline_repo(self, temp_repo):
        """Create a repo with a multi-line staged change."""
        repo = pygit2.Repository(temp_repo)
        workdir = repo.workdir

        p = Path(workdir) / "multi.txt"
        p.write_text("line1\nline2\nline3\nline4\nline5\n")
        repo.index.add("multi.txt")
        repo.index.write()

        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Add multi.txt", tree, [parent]
        )

        # Modify and stage the changes
        p.write_text("line1\nLINE2\nline3\nLINE4\nline5\n")
        repo.index.add("multi.txt")
        repo.index.write()

        return temp_repo

    def test_unstage_selected_lines(self, staged_multiline_repo):
        """Unstage only the first modification, keeping the second staged."""
        repo = pygit2.Repository(staged_multiline_repo)
        engine = StagingEngine(repo)

        # Get the staged diff to find line indices
        repo.index.read()
        head_tree = repo.head.peel(pygit2.Tree)
        diff = repo.index.diff_to_tree(head_tree)

        patch = None
        for p in diff:
            if p.delta.new_file.path == "multi.txt":
                patch = p
                break
        assert patch is not None

        # Find the first "-" and "+" pair (line2 -> LINE2)
        hunk = list(patch.hunks)[0]
        first_minus = None
        first_plus = None
        for i, line in enumerate(hunk.lines):
            if line.origin == "-" and first_minus is None:
                first_minus = i
            elif line.origin == "+" and first_plus is None:
                first_plus = i
                break

        assert first_minus is not None
        assert first_plus is not None

        # Unstage both the "-" and "+" that form the first modification
        engine.unstage_lines("multi.txt", 0, {first_minus, first_plus})

        # File should still be partially staged (LINE4 change remains staged)
        status = repo.status()
        flags = status.get("multi.txt", 0)
        assert flags & pygit2.GIT_STATUS_INDEX_MODIFIED
        assert flags & pygit2.GIT_STATUS_WT_MODIFIED


class TestDiscardHunk:
    """Tests for discarding individual hunks from the working directory."""

    @pytest.fixture
    def multi_hunk_repo(self, temp_repo):
        """Create a repo with a file that has two hunks when modified."""
        repo = pygit2.Repository(temp_repo)
        workdir = repo.workdir

        # Create a file with well-separated sections (to get multiple hunks)
        p = Path(workdir) / "multi.txt"
        lines = []
        lines.append("section-one-start")
        lines.append("original-line-A")
        lines.append("section-one-end")
        for i in range(10):
            lines.append(f"separator-{i}")
        lines.append("section-two-start")
        lines.append("original-line-B")
        lines.append("section-two-end")
        p.write_text("\n".join(lines) + "\n")

        repo.index.add("multi.txt")
        repo.index.write()
        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Add multi.txt", tree, [parent]
        )

        # Modify both sections to create two hunks
        lines[1] = "CHANGED-line-A"
        lines[-2] = "CHANGED-line-B"
        p.write_text("\n".join(lines) + "\n")

        return temp_repo

    def test_discard_hunk_basic(self, multi_hunk_repo):
        """Discard the first hunk, keeping the second hunk's changes."""
        repo = pygit2.Repository(multi_hunk_repo)
        engine = StagingEngine(repo)

        # Verify we have 2 hunks
        repo.index.read()
        diff = repo.index.diff_to_workdir(
            flags=pygit2.GIT_DIFF_INCLUDE_UNTRACKED,
        )
        patch = None
        for p in diff:
            if p.delta.new_file.path == "multi.txt":
                patch = p
                break
        assert patch is not None
        assert len(list(patch.hunks)) == 2

        # Discard the first hunk (section-one change)
        engine.discard_hunk("multi.txt", 0)

        # Read the file content
        content = (Path(multi_hunk_repo) / "multi.txt").read_text()

        # First section should be reverted to original
        assert "original-line-A" in content
        assert "CHANGED-line-A" not in content
        # Second section should still have changes
        assert "CHANGED-line-B" in content
        assert "original-line-B" not in content

    def test_discard_hunk_invalid_index(self, multi_hunk_repo):
        """Discarding an out-of-range hunk should raise StagingError."""
        repo = pygit2.Repository(multi_hunk_repo)
        engine = StagingEngine(repo)

        with pytest.raises(StagingError, match="out of range"):
            engine.discard_hunk("multi.txt", 99)

    def test_discard_hunk_no_diff(self, temp_repo):
        """Discarding a hunk for a file with no diff should raise."""
        repo = pygit2.Repository(temp_repo)
        engine = StagingEngine(repo)

        with pytest.raises(StagingError, match="No diff found"):
            engine.discard_hunk("nonexistent.txt", 0)


class TestDiscardLines:
    """Tests for discarding individual lines from the working directory."""

    @pytest.fixture
    def multiline_repo(self, temp_repo):
        """Create a repo with a multi-line file with several changes."""
        repo = pygit2.Repository(temp_repo)
        workdir = repo.workdir

        p = Path(workdir) / "multi.txt"
        p.write_text("line1\nline2\nline3\nline4\nline5\n")
        repo.index.add("multi.txt")
        repo.index.write()

        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Add multi.txt", tree, [parent]
        )

        # Modify multiple lines in the working directory
        p.write_text("line1\nLINE2\nline3\nLINE4\nline5\n")

        return temp_repo

    def test_discard_lines_basic(self, multiline_repo):
        """Discard only the first '+' line change, keeping the other."""
        repo = pygit2.Repository(multiline_repo)
        engine = StagingEngine(repo)

        # Get the diff to find line indices
        repo.index.read()
        diff = repo.index.diff_to_workdir(
            flags=pygit2.GIT_DIFF_INCLUDE_UNTRACKED,
        )
        patch = None
        for p in diff:
            if p.delta.new_file.path == "multi.txt":
                patch = p
                break
        assert patch is not None

        hunk = list(patch.hunks)[0]
        # Find the first "+" line (LINE2 addition) and its paired "-" line
        plus_indices = [
            i for i, line in enumerate(hunk.lines) if line.origin == "+"
        ]
        minus_indices = [
            i for i, line in enumerate(hunk.lines) if line.origin == "-"
        ]
        assert len(plus_indices) >= 2
        assert len(minus_indices) >= 2

        # Discard only the first modification (line2 -> LINE2)
        engine.discard_lines("multi.txt", 0, {minus_indices[0], plus_indices[0]})

        content = (Path(multiline_repo) / "multi.txt").read_text()
        # First change should be reverted (line2 restored)
        assert "line2" in content
        assert "LINE2" not in content
        # Second change should remain (LINE4 still present)
        assert "LINE4" in content
        assert "line4" not in content.replace("LINE4", "")

    def test_discard_lines_invalid_hunk(self, multiline_repo):
        """Discarding lines with an out-of-range hunk should raise."""
        repo = pygit2.Repository(multiline_repo)
        engine = StagingEngine(repo)

        with pytest.raises(StagingError, match="out of range"):
            engine.discard_lines("multi.txt", 99, {0})


class TestDiscardFile:
    """Tests for discarding working directory changes."""

    def test_discard_modified_file(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        engine.discard_file("hello.txt")

        content = (Path(temp_repo_with_files) / "hello.txt").read_text()
        assert content == "Hello, World!\n"

    def test_discard_untracked_file(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        engine.discard_file("newfile.txt")

        assert not (Path(temp_repo_with_files) / "newfile.txt").exists()

    def test_discard_nonexistent_untracked(self, temp_repo_with_files):
        """Discarding a file that doesn't exist in index or HEAD should not crash."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)
        # newfile.txt is untracked but exists - remove it first to test edge case
        (Path(temp_repo_with_files) / "newfile.txt").unlink()
        # Should not raise
        engine.discard_file("newfile.txt")
