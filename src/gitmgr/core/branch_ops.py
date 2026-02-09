"""Branch creation, checkout, rename, and deletion."""

from __future__ import annotations

import datetime
import threading
from datetime import timezone, timedelta

import pygit2
from loguru import logger

from gitmgr.core.datatypes import BranchInfo, StaleBranchInfo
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

    def set_upstream(self, branch_name: str, upstream_ref: str = "") -> None:
        """Set or clear the upstream tracking for a local branch.

        Args:
            branch_name: Local branch name.
            upstream_ref: Remote ref (e.g. "origin/main") or "" to clear.

        Raises:
            BranchError: If branch or upstream doesn't exist.
        """
        with self._lock:
            try:
                branch = self._repo.branches[branch_name]
            except KeyError:
                raise BranchError(f"Branch not found: {branch_name}")

            if upstream_ref:
                try:
                    remote_branch = self._repo.branches.remote[upstream_ref]
                except KeyError:
                    raise BranchError(
                        f"Remote branch not found: {upstream_ref}"
                    )
                branch.upstream = remote_branch
                logger.debug(
                    "Set upstream for '{}' to '{}'", branch_name, upstream_ref,
                )
            else:
                branch.upstream = None
                logger.debug("Cleared upstream for '{}'", branch_name)

    def checkout_remote_branch(
        self, remote_ref: str, local_name: str | None = None,
    ) -> BranchInfo:
        """Create and checkout a local branch tracking a remote branch.

        Args:
            remote_ref: Full remote ref (e.g. "origin/feature").
            local_name: Local branch name. Defaults to the branch part.

        Returns:
            BranchInfo for the new local branch.

        Raises:
            BranchError: If remote branch doesn't exist or local conflicts.
        """
        with self._lock:
            parts = remote_ref.split("/", 1)
            if len(parts) != 2:
                raise BranchError(f"Invalid remote ref format: {remote_ref}")
            remote_name, branch_name = parts

            if local_name is None:
                local_name = branch_name

            try:
                remote_branch = self._repo.branches.remote[remote_ref]
            except KeyError:
                raise BranchError(f"Remote branch not found: {remote_ref}")

            try:
                commit = self._repo.get(remote_branch.target)
                local_branch = self._repo.branches.create(local_name, commit)
                local_branch.upstream = remote_branch

                ref = self._repo.references[f"refs/heads/{local_name}"]
                self._repo.checkout(ref)
                self._repo.set_head(ref.name)

                logger.info(
                    "Checked out '{}' as local '{}'", remote_ref, local_name,
                )
                return BranchInfo(
                    name=local_name,
                    is_head=True,
                    is_remote=False,
                    upstream=remote_ref,
                    target_oid=str(local_branch.target),
                )
            except (pygit2.AlreadyExistsError, pygit2.GitError) as exc:
                raise BranchError(
                    f"Failed to checkout remote branch: {exc}"
                ) from exc

    # ── Stale branch detection ────────────────────────────────────────

    def get_branch_last_commit_date(self, name: str) -> datetime.datetime:
        """Get the date of the tip commit on a branch."""
        try:
            branch = self._repo.branches[name]
            commit = self._repo.get(branch.target)
            if commit is None or not isinstance(commit, pygit2.Commit):
                raise BranchError(f"Cannot read tip commit for branch: {name}")
            sig = commit.committer
            tz = timezone(timedelta(minutes=sig.offset))
            return datetime.datetime.fromtimestamp(sig.time, tz=tz)
        except KeyError:
            raise BranchError(f"Branch not found: {name}")

    def is_branch_merged(self, name: str, into: str = "main") -> bool:
        """Check if a branch is fully merged into the target branch.

        Returns True if the merge base of the two branches equals
        the branch's tip (i.e., all commits are reachable from target).
        """
        try:
            branch = self._repo.branches[name]
            target = self._repo.branches[into]
        except KeyError:
            return False

        try:
            merge_base = self._repo.merge_base(branch.target, target.target)
        except pygit2.GitError:
            return False

        if merge_base is None:
            return False
        return merge_base == branch.target

    def list_stale_branches(
        self,
        days: int = 90,
        merged_into: str | None = None,
    ) -> list[StaleBranchInfo]:
        """List branches that are old or already merged.

        Args:
            days: Consider branches stale if their last commit is older than this.
            merged_into: If set, also flag branches fully merged into this branch.

        Returns:
            List of StaleBranchInfo, skipping the current HEAD branch.
        """
        now = datetime.datetime.now(tz=timezone.utc)
        threshold = now - timedelta(days=days)
        stale = []

        head_name = None
        try:
            if not self._repo.head_is_unborn and not self._repo.head_is_detached:
                head_name = self._repo.head.shorthand
        except pygit2.GitError:
            pass

        for name in self._repo.branches.local:
            if name == head_name:
                continue

            try:
                last_date = self.get_branch_last_commit_date(name)
            except BranchError:
                continue

            is_old = last_date < threshold
            is_merged = False
            if merged_into:
                is_merged = self.is_branch_merged(name, merged_into)

            if is_old or is_merged:
                days_stale = (now - last_date).days
                branch = self._repo.branches[name]
                info = BranchInfo(
                    name=name,
                    is_head=False,
                    is_remote=False,
                    target_oid=str(branch.target),
                )
                stale.append(StaleBranchInfo(
                    branch=info,
                    last_commit_date=last_date,
                    is_merged=is_merged,
                    days_stale=days_stale,
                ))

        return stale
