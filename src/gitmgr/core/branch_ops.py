"""Branch creation, checkout, rename, and deletion."""

from __future__ import annotations

import threading

import pygit2
from loguru import logger

from gitmgr.core.datatypes import BranchInfo
from gitmgr.core.exceptions import BranchError


class BranchEngine:
    """Handles branch operations."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def create_branch(self, name: str, target_oid: str | None = None) -> BranchInfo:
        """Create a new local branch.

        Args:
            name: Branch name.
            target_oid: OID to point the branch at. Defaults to HEAD.

        Returns:
            BranchInfo for the new branch.
        """
        with self._lock:
            try:
                if target_oid:
                    commit = self._repo.get(pygit2.Oid(hex=target_oid))
                else:
                    commit = self._repo.head.peel(pygit2.Commit)

                branch = self._repo.branches.create(name, commit)
                logger.debug("Created branch: {}", name)
                return BranchInfo(
                    name=name,
                    is_head=False,
                    is_remote=False,
                    target_oid=str(branch.target),
                )
            except (pygit2.GitError, pygit2.AlreadyExistsError) as exc:
                raise BranchError(f"Failed to create branch '{name}': {exc}") from exc

    def checkout_branch(self, name: str) -> None:
        """Checkout a local branch.

        Args:
            name: Branch name (without refs/heads/ prefix).
        """
        with self._lock:
            try:
                branch = self._repo.branches[name]
                ref = self._repo.references[f"refs/heads/{name}"]
                self._repo.checkout(ref)
                self._repo.set_head(ref.name)
                logger.debug("Checked out branch: {}", name)
            except KeyError:
                raise BranchError(f"Branch not found: {name}")
            except pygit2.GitError as exc:
                raise BranchError(f"Failed to checkout '{name}': {exc}") from exc

    def checkout_branch_with_auto_stash(
        self, name: str, auto_stash: bool = True,
    ) -> dict:
        """Checkout a branch, auto-stashing dirty changes if needed.

        Args:
            name: Branch name to checkout.
            auto_stash: If True, stash dirty changes before checkout.

        Returns:
            Dict with keys:
                stashed_from: branch name if changes were stashed, else None
                auto_stash_oid: OID of stash created, else None
        """
        from gitmgr.core.stash_ops import StashEngine

        result = {"stashed_from": None, "auto_stash_oid": None}

        if auto_stash:
            status = self._repo.status()
            is_dirty = any(
                flags != pygit2.GIT_STATUS_CURRENT
                and not (flags & pygit2.GIT_STATUS_IGNORED)
                for flags in status.values()
            )
            if is_dirty:
                current = (
                    self._repo.head.shorthand
                    if not self._repo.head_is_detached
                    else "HEAD"
                )
                stash_engine = StashEngine(self._repo)
                try:
                    msg = (
                        f"GitMgr auto-stash: switching from "
                        f"{current} to {name}"
                    )
                    oid = stash_engine.save(
                        message=msg, include_untracked=True,
                    )
                    result["stashed_from"] = current
                    result["auto_stash_oid"] = oid
                    logger.info(
                        "Auto-stashed changes on {} before checkout to {}",
                        current, name,
                    )
                except Exception:
                    pass  # Nothing to stash

        self.checkout_branch(name)
        return result

    def rename_branch(self, old_name: str, new_name: str) -> None:
        """Rename a local branch."""
        with self._lock:
            try:
                branch = self._repo.branches[old_name]
                branch.rename(new_name)
                logger.debug("Renamed branch {} -> {}", old_name, new_name)
            except KeyError:
                raise BranchError(f"Branch not found: {old_name}")
            except pygit2.GitError as exc:
                raise BranchError(
                    f"Failed to rename '{old_name}' to '{new_name}': {exc}"
                ) from exc

    def delete_branch(self, name: str, force: bool = False) -> None:
        """Delete a local branch.

        Args:
            name: Branch name.
            force: Force deletion even if not fully merged.
        """
        with self._lock:
            try:
                branch = self._repo.branches[name]
                if branch.is_head():
                    raise BranchError("Cannot delete the current branch")
                branch.delete()
                logger.debug("Deleted branch: {}", name)
            except KeyError:
                raise BranchError(f"Branch not found: {name}")
            except pygit2.GitError as exc:
                raise BranchError(f"Failed to delete '{name}': {exc}") from exc
