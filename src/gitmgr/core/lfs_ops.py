"""Git LFS detection and operations."""

from __future__ import annotations

import os
import subprocess
from gitmgr.core import subprocess_env

from loguru import logger

from gitmgr.core.datatypes import LFSFileInfo
from gitmgr.core.exceptions import LFSError


class LFSEngine:
    """Handles Git LFS operations via subprocess."""

    def __init__(self, repo_path: str):
        self._repo_path = repo_path

    def is_lfs_installed(self) -> bool:
        """Check if git-lfs is available on the system."""
        try:
            result = subprocess_env.run(
                ["git", "lfs", "version"],
                capture_output=True, text=True, timeout=10,
            )
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False

    def is_lfs_configured(self) -> bool:
        """Check if the repository has LFS tracking configured."""
        gitattributes = os.path.join(self._repo_path, ".gitattributes")
        if not os.path.isfile(gitattributes):
            return False
        try:
            with open(gitattributes) as f:
                content = f.read()
            return "filter=lfs" in content
        except OSError:
            return False

    def list_lfs_files(self) -> list[LFSFileInfo]:
        """List all LFS-tracked files in the repository.

        Returns:
            List of LFSFileInfo with path, oid, and size.

        Raises:
            LFSError: If the command fails.
        """
        try:
            result = subprocess_env.run(
                ["git", "lfs", "ls-files", "--long"],
                capture_output=True, text=True, timeout=30,
                cwd=self._repo_path,
            )
        except FileNotFoundError:
            raise LFSError("git not found in PATH")
        except subprocess.TimeoutExpired:
            raise LFSError("git lfs ls-files timed out")

        if result.returncode != 0:
            raise LFSError(f"git lfs ls-files failed: {result.stderr.strip()}")

        files = []
        for line in result.stdout.strip().splitlines():
            if not line.strip():
                continue
            # Format: "<oid> <status> <path>"
            parts = line.split(None, 2)
            if len(parts) >= 3:
                oid = parts[0]
                path = parts[2]
                files.append(LFSFileInfo(path=path, oid=oid, size=0))
        return files

    def install_lfs(self) -> None:
        """Run `git lfs install` in the repository."""
        try:
            result = subprocess_env.run(
                ["git", "lfs", "install"],
                capture_output=True, text=True, timeout=30,
                cwd=self._repo_path,
            )
        except FileNotFoundError:
            raise LFSError("git not found in PATH")

        if result.returncode != 0:
            raise LFSError(f"git lfs install failed: {result.stderr.strip()}")
        logger.info("Installed Git LFS in {}", self._repo_path)

    def track_pattern(self, pattern: str) -> None:
        """Run `git lfs track` for a file pattern."""
        try:
            result = subprocess_env.run(
                ["git", "lfs", "track", pattern],
                capture_output=True, text=True, timeout=30,
                cwd=self._repo_path,
            )
        except FileNotFoundError:
            raise LFSError("git not found in PATH")

        if result.returncode != 0:
            raise LFSError(f"git lfs track failed: {result.stderr.strip()}")
        logger.info("Tracking '{}' with LFS", pattern)

    def lfs_status(self) -> dict:
        """Get LFS status for the repository.

        Returns a dict with 'installed', 'configured', 'tracked_count' keys.
        """
        installed = self.is_lfs_installed()
        configured = self.is_lfs_configured()
        tracked_count = 0
        if installed and configured:
            try:
                files = self.list_lfs_files()
                tracked_count = len(files)
            except LFSError:
                pass
        return {
            "installed": installed,
            "configured": configured,
            "tracked_count": tracked_count,
        }
