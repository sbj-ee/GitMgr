"""Remote operations: fetch, push, pull.

All operations accept optional progress callbacks for UI integration.
"""

from __future__ import annotations

import threading
from typing import Callable, Optional

import pygit2
from loguru import logger

from gitmgr.core.credentials import make_credentials_callback
from gitmgr.core.exceptions import RemoteError


class RemoteEngine:
    """Handles fetch, push, and pull operations."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def fetch(
        self,
        remote_name: str = "origin",
        progress_cb: Optional[Callable[[int, int, int], None]] = None,
        message_cb: Optional[Callable[[str], None]] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> dict:
        """Fetch from a remote.

        Args:
            remote_name: Name of the remote to fetch from.
            progress_cb: Callback(received_objects, total_objects, received_bytes).
            message_cb: Callback for status messages.

        Returns:
            Dict with fetch results.

        Raises:
            RemoteError: If the fetch fails.
        """
        try:
            remote = self._repo.remotes[remote_name]
        except KeyError:
            raise RemoteError(f"Remote not found: {remote_name}")

        callbacks = self._make_callbacks(progress_cb, message_cb, username, password)

        try:
            if message_cb:
                message_cb(f"Fetching from {remote_name}...")

            stats = remote.fetch(callbacks=callbacks)

            result = {
                "remote": remote_name,
                "received_objects": stats.received_objects if stats else 0,
                "total_objects": stats.total_objects if stats else 0,
                "received_bytes": stats.received_bytes if stats else 0,
            }

            if message_cb:
                message_cb(
                    f"Fetched {result['received_objects']} objects "
                    f"({result['received_bytes']} bytes)"
                )

            logger.info("Fetch from {}: {} objects", remote_name, result["received_objects"])
            return result

        except pygit2.GitError as exc:
            raise RemoteError(f"Fetch from {remote_name} failed: {exc}") from exc

    def push(
        self,
        remote_name: str = "origin",
        refspec: Optional[str] = None,
        force: bool = False,
        progress_cb: Optional[Callable[[int, int, int], None]] = None,
        message_cb: Optional[Callable[[str], None]] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> dict:
        """Push to a remote.

        Args:
            remote_name: Name of the remote to push to.
            refspec: Refspec to push (e.g. "refs/heads/main:refs/heads/main").
                     If None, pushes the current branch.
            force: Whether to force-push.
            progress_cb: Callback(current, total, bytes).
            message_cb: Callback for status messages.

        Returns:
            Dict with push results.

        Raises:
            RemoteError: If the push fails.
        """
        try:
            remote = self._repo.remotes[remote_name]
        except KeyError:
            raise RemoteError(f"Remote not found: {remote_name}")

        if refspec is None:
            if self._repo.head_is_unborn:
                raise RemoteError("Cannot push: HEAD is unborn")
            branch = self._repo.head.shorthand
            prefix = "+" if force else ""
            refspec = f"{prefix}refs/heads/{branch}:refs/heads/{branch}"

        callbacks = self._make_callbacks(progress_cb, message_cb, username, password)

        try:
            if message_cb:
                message_cb(f"Pushing to {remote_name}...")

            remote.push([refspec], callbacks=callbacks)

            result = {
                "remote": remote_name,
                "refspec": refspec,
            }

            if message_cb:
                message_cb(f"Pushed to {remote_name}")

            logger.info("Push to {}: {}", remote_name, refspec)
            return result

        except pygit2.GitError as exc:
            raise RemoteError(f"Push to {remote_name} failed: {exc}") from exc

    def pull(
        self,
        remote_name: str = "origin",
        progress_cb: Optional[Callable[[int, int, int], None]] = None,
        message_cb: Optional[Callable[[str], None]] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> dict:
        """Pull from a remote (fetch + merge/fast-forward).

        Args:
            remote_name: Name of the remote to pull from.
            progress_cb: Callback for transfer progress.
            message_cb: Callback for status messages.

        Returns:
            Dict with pull results.

        Raises:
            RemoteError: If the pull fails.
        """
        # Step 1: Fetch
        fetch_result = self.fetch(
            remote_name, progress_cb, message_cb, username, password
        )

        # Step 2: Merge the tracking branch
        if self._repo.head_is_unborn:
            raise RemoteError("Cannot pull: HEAD is unborn")

        branch_name = self._repo.head.shorthand
        remote_ref = f"refs/remotes/{remote_name}/{branch_name}"

        try:
            remote_oid = self._repo.references[remote_ref].target
        except KeyError:
            raise RemoteError(
                f"No remote tracking branch: {remote_ref}"
            )

        if message_cb:
            message_cb("Merging...")

        merge_result, _ = self._repo.merge_analysis(remote_oid)

        if merge_result & pygit2.GIT_MERGE_ANALYSIS_UP_TO_DATE:
            if message_cb:
                message_cb("Already up to date")
            return {**fetch_result, "merge": "up_to_date"}

        if merge_result & pygit2.GIT_MERGE_ANALYSIS_FASTFORWARD:
            # Fast-forward merge
            with self._lock:
                ref = self._repo.references.get(self._repo.head.name)
                ref.set_target(remote_oid)
                self._repo.head.set_target(remote_oid)
                self._repo.checkout_head(
                    strategy=pygit2.GIT_CHECKOUT_FORCE
                    | pygit2.GIT_CHECKOUT_RECREATE_MISSING,
                )
            if message_cb:
                message_cb("Fast-forwarded")
            logger.info("Pull fast-forward to {}", str(remote_oid)[:8])
            return {**fetch_result, "merge": "fast_forward"}

        if merge_result & pygit2.GIT_MERGE_ANALYSIS_NORMAL:
            # Regular merge
            with self._lock:
                self._repo.merge(remote_oid)

                if self._repo.index.conflicts:
                    conflict_paths = [
                        entry[1].path if entry[1] else entry[2].path
                        for entry in self._repo.index.conflicts
                        if entry[1] or entry[2]
                    ]
                    if message_cb:
                        message_cb(f"Conflicts in {len(conflict_paths)} file(s)")
                    return {
                        **fetch_result,
                        "merge": "conflicts",
                        "conflicts": conflict_paths,
                    }

                # Auto-merge succeeded, create merge commit
                user = self._repo.default_signature
                tree = self._repo.index.write_tree()
                head_oid = self._repo.head.target
                self._repo.create_commit(
                    "HEAD",
                    user,
                    user,
                    f"Merge remote-tracking branch '{remote_name}/{branch_name}'",
                    tree,
                    [head_oid, remote_oid],
                )
                self._repo.state_cleanup()

            if message_cb:
                message_cb("Merged with merge commit")
            logger.info("Pull merge from {}/{}", remote_name, branch_name)
            return {**fetch_result, "merge": "merge_commit"}

        raise RemoteError("Cannot merge: unexpected merge analysis result")

    def _make_callbacks(
        self,
        progress_cb: Optional[Callable] = None,
        message_cb: Optional[Callable] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> pygit2.RemoteCallbacks:
        """Create pygit2 RemoteCallbacks with credential and progress support."""
        cred_cb = make_credentials_callback(username=username, password=password)

        callbacks = pygit2.RemoteCallbacks(credentials=cred_cb)

        if progress_cb:
            def transfer_progress(stats):
                progress_cb(
                    stats.received_objects,
                    stats.total_objects,
                    stats.received_bytes,
                )

            callbacks.transfer_progress = transfer_progress

        return callbacks
