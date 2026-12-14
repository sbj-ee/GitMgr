"""Submodule operations.

Lists and updates Git submodules within a repository.
"""

from __future__ import annotations

import os
import subprocess
from gitmgr.core import subprocess_env
import threading

import pygit2
from loguru import logger

from gitmgr.core.datatypes import SubmoduleInfo
from gitmgr.core.exceptions import RepositoryError


class SubmoduleEngine:
    """Handles submodule operations."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def list_submodules(self) -> list[SubmoduleInfo]:
        """List all submodules in the repository.

        Returns:
            List of SubmoduleInfo objects.
        """
        results = []
        try:
            names = self._repo.listall_submodules()
        except Exception:
            return results

        for name in names:
            try:
                sub = self._repo.submodules[name]
                head_oid = str(sub.head_id) if sub.head_id else None
                # Check if the submodule workdir exists (initialized)
                workdir = self._repo.workdir or ""
                sub_path = os.path.join(workdir, sub.path)
                is_init = os.path.isdir(os.path.join(sub_path, ".git"))
                results.append(SubmoduleInfo(
                    name=sub.name,
                    path=sub.path,
                    url=sub.url or "",
                    head_oid=head_oid,
                    is_initialized=is_init,
                ))
            except Exception as exc:
                logger.warning("Failed to read submodule '{}': {}", name, exc)

        return results

    def init_submodule(self, name: str) -> None:
        """Initialize a submodule.

        Args:
            name: The submodule name.

        Raises:
            RepositoryError: If initialization fails.
        """
        with self._lock:
            try:
                sub = self._repo.submodules[name]
                sub.init()
                logger.info("Initialized submodule: {}", name)
            except (pygit2.GitError, KeyError) as exc:
                raise RepositoryError(
                    f"Failed to init submodule '{name}': {exc}"
                ) from exc

    def deinit_submodule(self, name: str, force: bool = False) -> None:
        """Deinit a submodule, removing its working directory.

        Args:
            name: The submodule name.
            force: If True, force deinit even with local changes.

        Raises:
            RepositoryError: If deinit fails.
        """
        cmd = ["git", "submodule", "deinit"]
        if force:
            cmd.append("-f")
        cmd.append(name)
        result = subprocess_env.run(
            cmd, cwd=self._repo.workdir,
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode != 0:
            raise RepositoryError(
                f"Failed to deinit submodule '{name}': {result.stderr.strip()}"
            )
        logger.info("Deinitialized submodule: {}", name)

    def update_submodule(self, name: str, init: bool = True, recursive: bool = False) -> None:
        """Update a submodule (fetch + checkout).

        Args:
            name: The submodule name.
            init: Whether to initialize if not already done.
            recursive: Whether to recursively update nested submodules.

        Raises:
            RepositoryError: If the update fails.
        """
        if recursive:
            # Use subprocess for recursive update (pygit2 doesn't support it)
            cmd = ["git", "submodule", "update"]
            if init:
                cmd.append("--init")
            cmd.append("--recursive")
            cmd.append(name)
            result = subprocess_env.run(
                cmd, cwd=self._repo.workdir,
                capture_output=True, text=True, timeout=120,
            )
            if result.returncode != 0:
                raise RepositoryError(
                    f"Failed to recursively update submodule '{name}': {result.stderr.strip()}"
                )
            logger.info("Recursively updated submodule: {}", name)
        else:
            with self._lock:
                try:
                    sub = self._repo.submodules[name]
                    sub.update(init=init)
                    logger.info("Updated submodule: {}", name)
                except (pygit2.GitError, KeyError) as exc:
                    raise RepositoryError(
                        f"Failed to update submodule '{name}': {exc}"
                    ) from exc
