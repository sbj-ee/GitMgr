"""Tests for file operation methods in StagingEngine."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.staging import StagingEngine
from gitmgr.core.exceptions import StagingError


class TestRenameFile:
    """Tests for renaming files."""

    def test_rename_file(self, temp_repo_with_files):
        """Create a file, commit it, rename it, verify old gone and new exists."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # hello.txt already exists and is committed
        # Rename it
        engine.rename_file("hello.txt", "goodbye.txt")

        # Verify old file is gone from workdir
        assert not (Path(temp_repo_with_files) / "hello.txt").exists()

        # Verify new file exists in workdir
        assert (Path(temp_repo_with_files) / "goodbye.txt").exists()

        # Verify in index: old is removed, new is added
        status = repo.status()
        assert "goodbye.txt" in status
        assert status["goodbye.txt"] & pygit2.GIT_STATUS_INDEX_NEW

    def test_rename_file_not_found_raises(self, temp_repo_with_files):
        """Renaming a nonexistent file should raise."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        with pytest.raises(StagingError, match="File not found"):
            engine.rename_file("nonexistent.txt", "newname.txt")

    def test_rename_file_to_subdirectory(self, temp_repo_with_files):
        """Rename a file into a new subdirectory (creates dirs)."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        engine.rename_file("hello.txt", "subdir/hello.txt")

        assert not (Path(temp_repo_with_files) / "hello.txt").exists()
        assert (Path(temp_repo_with_files) / "subdir" / "hello.txt").exists()

        status = repo.status()
        assert "subdir/hello.txt" in status

    @pytest.mark.parametrize(
        "paths",
        [
            ("hello.txt", "linked/hello.txt"),
            ("hello.txt", "linked/new/hello.txt"),
            ("linked/outside.txt", "moved.txt"),
            ("hello.txt", "../outside.txt"),
        ],
    )
    def test_rename_refuses_paths_outside_working_tree(
        self, temp_repo_with_files, tmp_path, paths
    ):
        root = Path(temp_repo_with_files)
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "outside.txt").write_text("original")
        (root / "linked").symlink_to(outside, target_is_directory=True)
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        with pytest.raises(StagingError, match="symbolic link|outside the repository"):
            engine.rename_file(*paths)

        assert (root / "hello.txt").exists()
        assert sorted(p.name for p in outside.iterdir()) == ["outside.txt"]
        assert (outside / "outside.txt").read_text() == "original"
        assert not (tmp_path / "outside.txt").exists()
        assert not (root / "moved.txt").exists()

    def test_rename_moves_a_symlink_itself(self, temp_repo_with_files, tmp_path):
        root = Path(temp_repo_with_files)
        target = tmp_path / "target.txt"
        target.write_text("original")
        (root / "link").symlink_to(target)
        engine = StagingEngine(pygit2.Repository(temp_repo_with_files))

        engine.rename_file("link", "moved-link")

        assert not (root / "link").is_symlink()
        assert (root / "moved-link").is_symlink()
        assert (root / "moved-link").readlink() == target
        assert target.read_text() == "original"


class TestDeleteFile:
    """Tests for deleting files."""

    def test_delete_file(self, temp_repo_with_files):
        """Create a file, commit it, delete it, verify removed."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # hello.txt is committed
        engine.delete_file("hello.txt")

        # Verify file is gone from workdir
        assert not (Path(temp_repo_with_files) / "hello.txt").exists()

        # Verify in index: marked as deleted
        status = repo.status()
        flags = status.get("hello.txt", 0)
        assert flags & pygit2.GIT_STATUS_INDEX_DELETED

    def test_delete_file_not_in_index_no_error(self, temp_repo_with_files):
        """Deleting an untracked file should not raise."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # newfile.txt is untracked
        engine.delete_file("newfile.txt")

        # Should not crash, file should be gone
        assert not (Path(temp_repo_with_files) / "newfile.txt").exists()

    def test_delete_file_already_gone_no_error(self, temp_repo_with_files):
        """Deleting a file that's already gone from workdir should not raise."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # Manually remove the file first
        (Path(temp_repo_with_files) / "hello.txt").unlink()

        # Should not crash
        engine.delete_file("hello.txt")

        status = repo.status()
        flags = status.get("hello.txt", 0)
        assert flags & pygit2.GIT_STATUS_INDEX_DELETED


class TestUntrackFile:
    """Tests for untracking files (git rm --cached)."""

    def test_untrack_file(self, temp_repo_with_files):
        """Create and stage a file, untrack it, verify still on disk but not in index."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # Stage the untracked file
        engine.stage_file("newfile.txt")
        status = repo.status()
        assert status["newfile.txt"] & pygit2.GIT_STATUS_INDEX_NEW

        # Untrack it
        engine.untrack_file("newfile.txt")

        # File should still exist on disk
        assert (Path(temp_repo_with_files) / "newfile.txt").exists()

        # But should not be in index anymore (should be untracked again)
        status = repo.status()
        flags = status.get("newfile.txt", 0)
        assert not (flags & pygit2.GIT_STATUS_INDEX_NEW)
        assert flags & pygit2.GIT_STATUS_WT_NEW

    def test_untrack_file_not_tracked_raises(self, temp_repo_with_files):
        """Untracking a file that's not tracked should raise."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        with pytest.raises(StagingError, match="File not tracked"):
            engine.untrack_file("nonexistent.txt")

    def test_untrack_file_with_gitignore(self, temp_repo_with_files):
        """Untrack a file and add to .gitignore."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # Stage and commit newfile.txt first
        engine.stage_file("newfile.txt")
        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Add newfile.txt", tree, [parent]
        )

        # Now untrack it and add to gitignore
        engine.untrack_file("newfile.txt", add_to_gitignore=True)

        # Verify file still exists
        assert (Path(temp_repo_with_files) / "newfile.txt").exists()

        # Verify .gitignore contains the file
        gitignore_path = Path(temp_repo_with_files) / ".gitignore"
        assert gitignore_path.exists()
        content = gitignore_path.read_text()
        assert "newfile.txt" in content


class TestCheckoutFileAtCommit:
    """Tests for checking out a file from a specific commit."""

    def test_checkout_file_at_commit(self, temp_repo_with_files):
        """Commit modified hello.txt, then checkout from the original commit."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # Fixture: hello.txt committed as "Hello, World!\n", workdir modified to "Hello, GitMgr!\n"
        # Get the commit that has "Hello, World!\n"
        original_commit = str(repo.head.target)

        # Stage and commit the modified version "Hello, GitMgr!\n"
        engine.stage_file("hello.txt")
        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Update hello.txt", tree, [parent]
        )

        # Verify current workdir has the committed version
        assert (Path(temp_repo_with_files) / "hello.txt").read_text() == "Hello, GitMgr!\n"

        # Checkout from the original commit (which has "Hello, World!\n")
        engine.checkout_file_at_commit("hello.txt", original_commit)

        # Verify content is restored to original
        content = (Path(temp_repo_with_files) / "hello.txt").read_text()
        assert content == "Hello, World!\n"

        # Verify file is staged
        status = repo.status()
        flags = status.get("hello.txt", 0)
        assert flags & pygit2.GIT_STATUS_INDEX_MODIFIED

    def test_checkout_file_at_commit_not_found(self, temp_repo_with_files):
        """Checkout a file from a commit where it doesn't exist should raise."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # Get the initial commit (before hello.txt was added)
        first_commit = str(repo.head.peel(pygit2.Commit).parent_ids[0])

        with pytest.raises(StagingError, match="File not found in commit"):
            engine.checkout_file_at_commit("hello.txt", first_commit)

    def test_checkout_file_at_commit_invalid_oid(self, temp_repo_with_files):
        """Checkout with invalid commit OID should raise."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        with pytest.raises(StagingError, match="Commit not found"):
            engine.checkout_file_at_commit("hello.txt", "0" * 40)

    def test_checkout_file_at_commit_nested_path(self, temp_repo_with_files):
        """Checkout a file from a nested directory."""
        repo = pygit2.Repository(temp_repo_with_files)
        engine = StagingEngine(repo)

        # Create a nested file and commit it
        nested_dir = Path(temp_repo_with_files) / "a" / "b"
        nested_dir.mkdir(parents=True)
        nested_file = nested_dir / "nested.txt"
        nested_file.write_text("nested v1\n")

        engine.stage_file("a/b/nested.txt")
        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        commit_oid = repo.create_commit(
            "refs/heads/main", sig, sig, "Add nested file", tree, [parent]
        )

        # Modify the file
        nested_file.write_text("nested v2\n")

        # Checkout from commit
        engine.checkout_file_at_commit("a/b/nested.txt", str(commit_oid))

        # Verify content is restored
        content = nested_file.read_text()
        assert content == "nested v1\n"
