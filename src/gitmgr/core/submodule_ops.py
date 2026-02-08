"""Submodule operations.

Lists and updates Git submodules within a repository.
"""

from __future__ import annotations

import os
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

    def update_submodule(self, name: str, init: bool = True) -> None:
        """Update a submodule (fetch + checkout).

        Args:
            name: The submodule name.
            init: Whether to initialize if not already done.

        Raises:
            RepositoryError: If the update fails.
        """
        with self._lock:
            try:
                sub = self._repo.submodules[name]
                sub.update(init=init)
                logger.info("Updated submodule: {}", name)
            except (pygit2.GitError, KeyError) as exc:
                raise RepositoryError(
                    f"Failed to update submodule '{name}': {exc}"
                ) from exc
