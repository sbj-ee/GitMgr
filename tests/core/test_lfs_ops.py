"""Tests for LFSEngine (all subprocess calls mocked)."""

import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from gitmgr.core.exceptions import LFSError
from gitmgr.core.lfs_ops import LFSEngine


@pytest.fixture
def engine(tmp_path):
    return LFSEngine(str(tmp_path))


class TestIsLfsInstalled:
    def test_is_lfs_installed_true(self, engine):
        """When git lfs version returns 0, LFS is installed."""
        mock_result = MagicMock(returncode=0)
        with patch("gitmgr.core.lfs_ops.subprocess_env.run", return_value=mock_result):
            assert engine.is_lfs_installed() is True

    def test_is_lfs_installed_false(self, engine):
        """When git lfs version returns non-zero, LFS is not installed."""
        mock_result = MagicMock(returncode=1)
        with patch("gitmgr.core.lfs_ops.subprocess_env.run", return_value=mock_result):
            assert engine.is_lfs_installed() is False

    def test_is_lfs_installed_not_found(self, engine):
        """When git is not on PATH, returns False."""
        with patch(
            "gitmgr.core.lfs_ops.subprocess_env.run",
            side_effect=FileNotFoundError("git not found"),
        ):
            assert engine.is_lfs_installed() is False

    def test_is_lfs_installed_timeout(self, engine):
        """When the command times out, returns False."""
        with patch(
            "gitmgr.core.lfs_ops.subprocess_env.run",
            side_effect=subprocess.TimeoutExpired(cmd="git", timeout=10),
        ):
            assert engine.is_lfs_installed() is False


class TestIsLfsConfigured:
    def test_is_lfs_configured_with_gitattributes(self, tmp_path):
        """When .gitattributes contains filter=lfs, returns True."""
        gitattributes = tmp_path / ".gitattributes"
        gitattributes.write_text("*.bin filter=lfs diff=lfs merge=lfs -text\n")

        engine = LFSEngine(str(tmp_path))
        assert engine.is_lfs_configured() is True

    def test_is_lfs_configured_without_gitattributes(self, tmp_path):
        """When .gitattributes does not exist, returns False."""
        engine = LFSEngine(str(tmp_path))
        assert engine.is_lfs_configured() is False

    def test_is_lfs_configured_no_filter(self, tmp_path):
        """When .gitattributes exists but has no LFS filter, returns False."""
        gitattributes = tmp_path / ".gitattributes"
        gitattributes.write_text("*.txt text\n")

        engine = LFSEngine(str(tmp_path))
        assert engine.is_lfs_configured() is False


class TestListLfsFiles:
    def test_list_lfs_files(self, engine):
        """Parse standard git lfs ls-files --long output."""
        mock_output = (
            "abc123def456789012345678901234567890abcd * path/to/file.bin\n"
            "def456abc789012345678901234567890abcd1234 * assets/image.png\n"
        )
        mock_result = MagicMock(returncode=0, stdout=mock_output)
        with patch("gitmgr.core.lfs_ops.subprocess_env.run", return_value=mock_result):
            files = engine.list_lfs_files()

        assert len(files) == 2
        assert files[0].path == "path/to/file.bin"
        assert files[0].oid == "abc123def456789012345678901234567890abcd"
        assert files[1].path == "assets/image.png"

    def test_list_lfs_files_empty(self, engine):
        """When no LFS files, returns empty list."""
        mock_result = MagicMock(returncode=0, stdout="")
        with patch("gitmgr.core.lfs_ops.subprocess_env.run", return_value=mock_result):
            files = engine.list_lfs_files()

        assert files == []

    def test_list_lfs_files_error(self, engine):
        """When git lfs ls-files fails, raises LFSError."""
        mock_result = MagicMock(
            returncode=1,
            stdout="",
            stderr="Not a git repository",
        )
        with patch("gitmgr.core.lfs_ops.subprocess_env.run", return_value=mock_result):
            with pytest.raises(LFSError, match="ls-files failed"):
                engine.list_lfs_files()

    def test_list_lfs_files_git_not_found(self, engine):
        """When git is not on PATH, raises LFSError."""
        with patch(
            "gitmgr.core.lfs_ops.subprocess_env.run",
            side_effect=FileNotFoundError("git not found"),
        ):
            with pytest.raises(LFSError, match="git not found"):
                engine.list_lfs_files()

    def test_list_lfs_files_timeout(self, engine):
        """When the command times out, raises LFSError."""
        with patch(
            "gitmgr.core.lfs_ops.subprocess_env.run",
            side_effect=subprocess.TimeoutExpired(cmd="git", timeout=30),
        ):
            with pytest.raises(LFSError, match="timed out"):
                engine.list_lfs_files()
