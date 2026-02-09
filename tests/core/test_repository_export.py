"""Tests for repository archive export."""

import zipfile
from pathlib import Path

import pygit2
import pytest

from gitmgr.core.repository import GitRepository
from gitmgr.core.exceptions import RepositoryError


class TestExportArchive:
    """Tests for exporting a commit as a ZIP archive."""

    def test_export_archive(self, temp_repo_with_files):
        """Create repo with files, export as zip, verify zip contains all files."""
        repo = GitRepository(temp_repo_with_files)

        # Get the current commit OID
        commit_oid = repo.head_oid

        # Export to a zip file
        zip_path = str(Path(temp_repo_with_files).parent / "export.zip")
        repo.export_archive(commit_oid, zip_path)

        # Verify the zip file exists
        assert Path(zip_path).exists()

        # Open and verify contents
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            # Should contain hello.txt from the temp_repo_with_files fixture
            assert "hello.txt" in names

            # Verify content of hello.txt
            content = zf.read("hello.txt").decode("utf-8")
            assert content == "Hello, World!\n"

    def test_export_archive_nested(self, temp_repo):
        """Create repo with nested dirs, export, verify paths."""
        pygit2_repo = pygit2.Repository(temp_repo)
        workdir = pygit2_repo.workdir

        # Create nested directory structure
        (Path(workdir) / "dir1").mkdir()
        (Path(workdir) / "dir1" / "file1.txt").write_text("file1 content\n")
        (Path(workdir) / "dir1" / "file2.txt").write_text("file2 content\n")
        (Path(workdir) / "dir2").mkdir()
        (Path(workdir) / "dir2" / "subdir").mkdir()
        (Path(workdir) / "dir2" / "subdir" / "deep.txt").write_text("deep content\n")
        (Path(workdir) / "root.txt").write_text("root content\n")

        # Stage and commit all files
        pygit2_repo.index.add_all()
        pygit2_repo.index.write()

        sig = pygit2.Signature("Test User", "test@example.com")
        tree = pygit2_repo.index.write_tree()
        parent = pygit2_repo.head.target
        commit_oid = pygit2_repo.create_commit(
            "refs/heads/main", sig, sig, "Add nested files", tree, [parent]
        )

        # Export using GitRepository wrapper
        repo = GitRepository(temp_repo)
        zip_path = str(Path(temp_repo).parent / "nested_export.zip")
        repo.export_archive(str(commit_oid), zip_path)

        # Verify the zip file exists
        assert Path(zip_path).exists()

        # Open and verify contents
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = sorted(zf.namelist())
            expected_names = [
                "dir1/file1.txt",
                "dir1/file2.txt",
                "dir2/subdir/deep.txt",
                "root.txt",
            ]
            assert names == expected_names

            # Verify content of a nested file
            content = zf.read("dir2/subdir/deep.txt").decode("utf-8")
            assert content == "deep content\n"

            # Verify content of root file
            content = zf.read("root.txt").decode("utf-8")
            assert content == "root content\n"

    def test_export_archive_invalid_commit_raises(self, temp_repo):
        """Exporting an invalid commit OID should raise RepositoryError."""
        repo = GitRepository(temp_repo)
        zip_path = str(Path(temp_repo).parent / "invalid.zip")

        with pytest.raises(RepositoryError, match="Commit not found"):
            repo.export_archive("0" * 40, zip_path)

    def test_export_archive_empty_tree(self, temp_repo):
        """Export a commit with an empty tree."""
        repo = GitRepository(temp_repo)

        # Get the initial commit (which has an empty tree)
        pygit2_repo = pygit2.Repository(temp_repo)
        # The initial commit from fixture has empty tree
        first_commit = None
        for commit in pygit2_repo.walk(pygit2_repo.head.target):
            first_commit = commit

        zip_path = str(Path(temp_repo).parent / "empty_export.zip")
        repo.export_archive(str(first_commit.id), zip_path)

        # Verify the zip file exists
        assert Path(zip_path).exists()

        # Open and verify it's empty
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            assert len(names) == 0

    def test_export_archive_binary_files(self, temp_repo):
        """Export a commit containing binary files."""
        pygit2_repo = pygit2.Repository(temp_repo)
        workdir = pygit2_repo.workdir

        # Create a binary file
        binary_data = bytes([0, 1, 2, 3, 255, 254, 253])
        (Path(workdir) / "binary.bin").write_bytes(binary_data)

        # Stage and commit
        pygit2_repo.index.add("binary.bin")
        pygit2_repo.index.write()

        sig = pygit2.Signature("Test User", "test@example.com")
        tree = pygit2_repo.index.write_tree()
        parent = pygit2_repo.head.target
        commit_oid = pygit2_repo.create_commit(
            "refs/heads/main", sig, sig, "Add binary file", tree, [parent]
        )

        # Export
        repo = GitRepository(temp_repo)
        zip_path = str(Path(temp_repo).parent / "binary_export.zip")
        repo.export_archive(str(commit_oid), zip_path)

        # Verify
        assert Path(zip_path).exists()

        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            assert "binary.bin" in names

            # Verify binary content is preserved
            content = zf.read("binary.bin")
            assert content == binary_data
