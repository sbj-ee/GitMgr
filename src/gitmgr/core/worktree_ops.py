"""Git worktree operations via subprocess."""

from __future__ import annotations

import subprocess
from gitmgr.core import subprocess_env
import threading

from loguru import logger

from gitmgr.core.datatypes import WorktreeInfo
from gitmgr.core.exceptions import WorktreeError


class WorktreeEngine:
    """Manage Git worktrees via subprocess (pygit2 has limited support)."""

    def __init__(self, repo_path: str):
        self._repo_path = repo_path
        self._lock = threading.RLock()

    def list_worktrees(self) -> list[WorktreeInfo]:
        """List all worktrees."""
        with self._lock:
            try:
                result = subprocess_env.run(
                    ["git", "worktree", "list", "--porcelain"],
                    cwd=self._repo_path,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
            except FileNotFoundError:
                raise WorktreeError("git not found in PATH")

            if result.returncode != 0:
                raise WorktreeError(f"git worktree list failed: {result.stderr}")

            return self._parse_worktree_list(result.stdout)

    def _parse_worktree_list(self, output: str) -> list[WorktreeInfo]:
        """Parse porcelain output into WorktreeInfo list."""
        worktrees = []
        current = {}

        for line in output.strip().split("\n"):
            line = line.strip()
            if not line:
                if current:
                    worktrees.append(
                        WorktreeInfo(
                            path=current.get("worktree", ""),
                            branch=current.get("branch", "").replace(
                                "refs/heads/", ""
                            ),
                            head_oid=current.get("HEAD", ""),
                            is_bare="bare" in current,
                            is_locked="locked" in current,
                        )
                    )
                    current = {}
                continue

            if line.startswith("worktree "):
                current["worktree"] = line[9:]
            elif line.startswith("HEAD "):
                current["HEAD"] = line[5:]
            elif line.startswith("branch "):
                current["branch"] = line[7:]
            elif line == "bare":
                current["bare"] = True
            elif line == "locked":
                current["locked"] = True
            elif line == "detached":
                current["branch"] = "(detached)"

        # Handle last worktree if no trailing newline
        if current:
            worktrees.append(
                WorktreeInfo(
                    path=current.get("worktree", ""),
                    branch=current.get("branch", "").replace("refs/heads/", ""),
                    head_oid=current.get("HEAD", ""),
                    is_bare="bare" in current,
                    is_locked="locked" in current,
                )
            )

        return worktrees

    def add_worktree(
        self, path: str, branch: str, create_branch: bool = False
    ) -> WorktreeInfo:
        """Add a new worktree.

        Args:
            path: Path where the worktree will be created.
            branch: Branch name to checkout.
            create_branch: If True, create the branch.

        Returns:
            WorktreeInfo for the newly created worktree.

        Raises:
            WorktreeError: If the operation fails.
        """
        with self._lock:
            cmd = ["git", "worktree", "add"]
            if create_branch:
                cmd.extend(["-b", branch, path])
            else:
                cmd.extend([path, branch])

            try:
                result = subprocess_env.run(
                    cmd,
                    cwd=self._repo_path,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
            except FileNotFoundError:
                raise WorktreeError("git not found in PATH")

            if result.returncode != 0:
                raise WorktreeError(f"git worktree add failed: {result.stderr}")

            logger.debug("Added worktree at {} for branch {}", path, branch)

            # Return info about the new worktree
            worktrees = self.list_worktrees()
            for wt in worktrees:
                if wt.path == path or wt.path.rstrip("/") == path.rstrip("/"):
                    return wt

            # Fallback if we can't find it in the list
            return WorktreeInfo(
                path=path,
                branch=branch,
                head_oid="",
                is_bare=False,
                is_locked=False,
            )

    def remove_worktree(self, path: str, force: bool = False) -> None:
        """Remove a worktree.

        Args:
            path: Path to the worktree to remove.
            force: If True, remove even with uncommitted changes.

        Raises:
            WorktreeError: If the operation fails.
        """
        with self._lock:
            cmd = ["git", "worktree", "remove"]
            if force:
                cmd.append("--force")
            cmd.append(path)

            try:
                result = subprocess_env.run(
                    cmd,
                    cwd=self._repo_path,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
            except FileNotFoundError:
                raise WorktreeError("git not found in PATH")

            if result.returncode != 0:
                raise WorktreeError(f"git worktree remove failed: {result.stderr}")

            logger.debug("Removed worktree at {}", path)

    def prune_worktrees(self) -> None:
        """Prune stale worktree admin files.

        Raises:
            WorktreeError: If the operation fails.
        """
        with self._lock:
            try:
                result = subprocess_env.run(
                    ["git", "worktree", "prune"],
                    cwd=self._repo_path,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
            except FileNotFoundError:
                raise WorktreeError("git not found in PATH")

            if result.returncode != 0:
                logger.warning("git worktree prune failed: {}", result.stderr)
            else:
                logger.debug("Pruned worktrees")
