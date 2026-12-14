"""Stash management: save, apply, pop, drop, list.

pygit2 has stash/stash_apply/stash_drop but no stash_list.
Listing is done via reflog walking in repository.py.
"""

from __future__ import annotations

import subprocess
from gitmgr.core import subprocess_env
import threading

import pygit2
from loguru import logger

from gitmgr.core.exceptions import StashError


class StashEngine:
    """Handles stash save, apply, pop, and drop operations."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def save(
        self,
        message: str = "",
        include_untracked: bool = True,
        keep_index: bool = False,
    ) -> str:
        """Save current working directory and index state to a stash.

        Args:
            message: Optional stash message.
            include_untracked: Whether to include untracked files.
            keep_index: Whether to keep the index state after stashing.

        Returns:
            OID of the created stash commit.

        Raises:
            StashError: If the stash fails (e.g. nothing to stash).
        """
        with self._lock:
            try:
                stasher = self._repo.default_signature
                oid = self._repo.stash(
                    stasher,
                    message=message or None,
                    include_untracked=include_untracked,
                    keep_index=keep_index,
                )
                logger.info("Stashed changes: {}", str(oid)[:8])
                return str(oid)
            except (pygit2.GitError, KeyError) as exc:
                raise StashError(f"Stash save failed: {exc}") from exc

    def apply(self, index: int = 0, restore_index: bool = False) -> None:
        """Apply a stash entry without removing it.

        Args:
            index: Stash index (0 = most recent).
            restore_index: Whether to restore the index state.

        Raises:
            StashError: If the apply fails.
        """
        with self._lock:
            try:
                self._repo.stash_apply(
                    index,
                    reinstate_index=restore_index,
                )
                logger.info("Applied stash@{{{}}}", index)
            except (pygit2.GitError, KeyError) as exc:
                raise StashError(f"Stash apply failed: {exc}") from exc

    def pop(self, index: int = 0, restore_index: bool = False) -> None:
        """Apply a stash entry and remove it.

        Args:
            index: Stash index (0 = most recent).
            restore_index: Whether to restore the index state.

        Raises:
            StashError: If the pop fails.
        """
        self.apply(index, restore_index=restore_index)
        self.drop(index)

    def stash_files(self, paths: list[str], message: str = "") -> str:
        """Stash only the specified files using subprocess.

        pygit2 doesn't support partial stash, so we use git stash push.

        Args:
            paths: List of file paths to stash.
            message: Optional stash message.

        Returns:
            Stash reference (e.g., "stash@{0}").

        Raises:
            StashError: If the stash fails.
        """
        with self._lock:
            try:
                cmd = ["git", "stash", "push"]
                if message:
                    cmd.extend(["-m", message])
                cmd.append("--")
                cmd.extend(paths)
                result = subprocess_env.run(
                    cmd,
                    cwd=self._repo.workdir,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                logger.info("Stashed {} files: {}", len(paths), result.stdout.strip())
                return "stash@{0}"
            except subprocess.CalledProcessError as exc:
                raise StashError(
                    f"Partial stash failed: {exc.stderr.strip()}"
                ) from exc

    def branch_from_stash(self, stash_index: int, branch_name: str) -> None:
        """Create a branch from a stash and drop it.

        Equivalent to ``git stash branch <name> stash@{N}``.

        Args:
            stash_index: Index of the stash.
            branch_name: Name for the new branch.

        Raises:
            StashError: If the operation fails.
        """
        with self._lock:
            try:
                result = subprocess_env.run(
                    [
                        "git", "stash", "branch",
                        branch_name, f"stash@{{{stash_index}}}",
                    ],
                    cwd=self._repo.workdir,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                logger.info(
                    "Created branch '{}' from stash@{{{}}}",
                    branch_name, stash_index,
                )
            except subprocess.CalledProcessError as exc:
                raise StashError(
                    f"Branch from stash failed: {exc.stderr.strip()}"
                ) from exc

    def drop(self, index: int = 0) -> None:
        """Drop a stash entry without applying it.

        Args:
            index: Stash index to drop.

        Raises:
            StashError: If the drop fails.
        """
        with self._lock:
            try:
                self._repo.stash_drop(index)
                logger.info("Dropped stash@{{{}}}", index)
            except (pygit2.GitError, KeyError) as exc:
                raise StashError(f"Stash drop failed: {exc}") from exc
