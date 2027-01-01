"""Remote operations: fetch, push, pull.

All operations accept optional progress callbacks for UI integration.
"""

from __future__ import annotations

from gitmgr.core import subprocess_env

import threading
from typing import Callable, Optional

import pygit2
from loguru import logger

from gitmgr.core.credentials import make_credentials_callback
from gitmgr.core.exceptions import RemoteError
from gitmgr.core.git_cli import GitCommandError, has_staged_changes, move_head
from gitmgr.core.remote_url_parser import redact_url


def clone_repository(
    url: str,
    path: str,
    progress_cb: Optional[Callable[[int, int, int], None]] = None,
    message_cb: Optional[Callable[[str], None]] = None,
    username: Optional[str] = None,
    password: Optional[str] = None,
    preferred_ssh_key: Optional[str] = None,
) -> str:
    """Clone a remote repository.

    Args:
        url: Remote URL (HTTPS or SSH).
        path: Local directory to clone into.
        progress_cb: Callback(received_objects, total_objects, received_bytes).
        message_cb: Callback for status messages.

    Returns:
        Path to the cloned repository root.

    Raises:
        RemoteError: If clone fails.
    """
    cred_cb = make_credentials_callback(
        username=username, password=password,
        preferred_ssh_key=preferred_ssh_key,
    )
    callbacks = pygit2.RemoteCallbacks(credentials=cred_cb)

    if progress_cb:
        def transfer_progress(stats):
            progress_cb(
                stats.received_objects, stats.total_objects, stats.received_bytes,
            )
        callbacks.transfer_progress = transfer_progress

    try:
        if message_cb:
            message_cb(f"Cloning {redact_url(url)}...")
        repo = pygit2.clone_repository(url, path, callbacks=callbacks)
        if message_cb:
            message_cb("Clone complete")
        logger.info("Cloned {} to {}", redact_url(url), path)
        return repo.workdir or path
    except pygit2.GitError as exc:
        raise RemoteError(f"Clone failed: {exc}") from exc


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
        preferred_ssh_key: Optional[str] = None,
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

        callbacks = self._make_callbacks(
            progress_cb, message_cb, username, password, preferred_ssh_key,
        )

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
        preferred_ssh_key: Optional[str] = None,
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

        callbacks = self._make_callbacks(
            progress_cb, message_cb, username, password, preferred_ssh_key,
        )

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
        rebase: bool = False,
        preferred_ssh_key: Optional[str] = None,
    ) -> dict:
        """Pull from a remote (fetch + merge/fast-forward/rebase).

        Args:
            remote_name: Name of the remote to pull from.
            progress_cb: Callback for transfer progress.
            message_cb: Callback for status messages.
            username: Optional username for authentication.
            password: Optional password for authentication.
            rebase: If True, rebase local commits onto remote instead of merging.

        Returns:
            Dict with pull results.

        Raises:
            RemoteError: If the pull fails.
        """
        # Step 1: Fetch
        fetch_result = self.fetch(
            remote_name, progress_cb, message_cb, username, password,
            preferred_ssh_key=preferred_ssh_key,
        )

        # Step 2: Merge or rebase the tracking branch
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

        merge_result, _ = self._repo.merge_analysis(remote_oid)

        if merge_result & pygit2.GIT_MERGE_ANALYSIS_UP_TO_DATE:
            if message_cb:
                message_cb("Already up to date")
            return {**fetch_result, "merge": "up_to_date"}

        if merge_result & pygit2.GIT_MERGE_ANALYSIS_FASTFORWARD:
            # Fast-forward (same for merge and rebase)
            with self._lock:
                self._move_head(remote_oid)
            if message_cb:
                message_cb("Fast-forwarded")
            logger.info("Pull fast-forward to {}", str(remote_oid)[:8])
            return {**fetch_result, "merge": "fast_forward"}

        if merge_result & pygit2.GIT_MERGE_ANALYSIS_NORMAL:
            if rebase:
                return self._pull_rebase(
                    fetch_result, remote_oid, remote_name, branch_name, message_cb
                )

            # Regular merge
            if message_cb:
                message_cb("Merging...")
            with self._lock:
                if has_staged_changes(self._repo):
                    raise RemoteError(
                        "You have staged changes. Commit or stash them, then pull again."
                    )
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

    def _move_head(self, oid: pygit2.Oid) -> None:
        """Move HEAD to *oid* without overwriting uncommitted changes."""
        try:
            move_head(self._repo, oid)
        except GitCommandError as exc:
            raise RemoteError(
                "Your uncommitted changes would be overwritten, so nothing was "
                f"changed. Commit or stash them, then pull again.\n\n{exc}"
            ) from exc

    def _was_integrated(self, remote_oid: pygit2.Oid, branch: str) -> bool:
        """True if *remote_oid* was ever part of the local *branch*.

        Like ``git push --force-if-includes``: a background fetch updates the
        tracking ref without the user seeing the new commits, so the tracking
        ref alone doesn't show that overwriting them is intended.
        """
        ref = self._repo.references[f"refs/heads/{branch}"]
        tips = dict.fromkeys([ref.target, *(entry.oid_new for entry in ref.log())])
        for tip in tips:
            if tip == remote_oid:
                return True
            try:
                if self._repo.descendant_of(tip, remote_oid):
                    return True
            except (KeyError, pygit2.GitError):
                continue  # An old reflog entry whose commit is gone
        return False

    def _pull_rebase(
        self,
        fetch_result: dict,
        remote_oid: pygit2.Oid,
        remote_name: str,
        branch_name: str,
        message_cb: Optional[Callable[[str], None]] = None,
    ) -> dict:
        """Rebase local commits onto the remote tracking branch.

        Uses merge_commits (cherry-pick approach) since pygit2 doesn't
        expose the libgit2 rebase API directly.
        """
        if message_cb:
            message_cb("Rebasing...")

        head_oid = self._repo.head.target

        with self._lock:
            # Find the merge base
            merge_base = self._repo.merge_base(head_oid, remote_oid)
            if merge_base is None:
                raise RemoteError("Cannot rebase: no common ancestor")

            # Collect local commits to replay (from merge base to HEAD)
            local_commits = []
            walker = self._repo.walk(
                head_oid, pygit2.GIT_SORT_TOPOLOGICAL | pygit2.GIT_SORT_REVERSE
            )
            walker.hide(merge_base)
            for commit in walker:
                local_commits.append(commit)

            if not local_commits:
                # No local commits to replay — just fast-forward
                self._move_head(remote_oid)
                if message_cb:
                    message_cb("Fast-forwarded (no local commits)")
                return {**fetch_result, "merge": "fast_forward"}

            # Replay each local commit onto the remote tip
            current_oid = remote_oid
            sig = self._repo.default_signature

            for commit in local_commits:
                current_commit = self._repo.get(current_oid)
                index = self._repo.merge_commits(current_commit, commit)

                if index.conflicts:
                    conflict_paths = []
                    for entry in index.conflicts:
                        for e in entry:
                            if e is not None:
                                conflict_paths.append(e.path)
                                break
                    raise RemoteError(
                        f"Rebase conflict at {str(commit.id)[:8]}: "
                        f"{', '.join(conflict_paths)}. "
                        "Use merge instead, or resolve manually."
                    )

                tree_oid = index.write_tree(self._repo)
                current_oid = self._repo.create_commit(
                    None,  # Don't update any ref yet
                    commit.author,
                    sig,
                    commit.message,
                    tree_oid,
                    [current_oid],
                )

            # Update HEAD to the rebased result
            self._move_head(current_oid)

        replayed = len(local_commits)
        if message_cb:
            message_cb(f"Rebased ({replayed} commit(s) replayed)")
        logger.info(
            "Pull rebase {} commit(s) onto {}/{}",
            replayed, remote_name, branch_name,
        )
        return {**fetch_result, "merge": "rebased", "replayed": replayed}

    def push_with_lease(
        self,
        remote_name: str = "origin",
        refspec: Optional[str] = None,
        progress_cb: Optional[Callable[[int, int, int], None]] = None,
        message_cb: Optional[Callable[[str], None]] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        preferred_ssh_key: Optional[str] = None,
    ) -> dict:
        """Force push, unless that would drop commits this branch never had.

        Fetches first, then refuses if the remote branch moved during that
        fetch, if its tip was never part of the local branch (someone else's
        commits that an earlier fetch already downloaded), or if it moves
        again before the push is sent.

        Returns:
            Dict with push results.

        Raises:
            RemoteError: If remote changed or push fails.
        """
        try:
            remote = self._repo.remotes[remote_name]
        except KeyError:
            raise RemoteError(f"Remote not found: {remote_name}")

        if self._repo.head_is_unborn:
            raise RemoteError("Cannot push: HEAD is unborn")

        branch = self._repo.head.shorthand
        tracking_ref = f"refs/remotes/{remote_name}/{branch}"

        # Record pre-fetch OID of the tracking ref
        pre_fetch_oid = None
        try:
            pre_fetch_oid = self._repo.references[tracking_ref].target
        except KeyError:
            pass  # No tracking ref yet — first push

        # Fetch to get latest remote state
        self.fetch(
            remote_name, progress_cb=None, message_cb=None,
            username=username, password=password,
            preferred_ssh_key=preferred_ssh_key,
        )

        # Compare: if tracking ref changed during fetch, someone else pushed
        if pre_fetch_oid is not None:
            try:
                post_fetch_oid = self._repo.references[tracking_ref].target
            except KeyError:
                post_fetch_oid = None

            if post_fetch_oid != pre_fetch_oid:
                raise RemoteError(
                    f"Remote ref {tracking_ref} changed "
                    f"(was {str(pre_fetch_oid)[:8]}, "
                    f"now {str(post_fetch_oid)[:8]}). "
                    "Pull and retry."
                )

        try:
            expected_oid = self._repo.references[tracking_ref].target
        except KeyError:
            expected_oid = None
        if expected_oid is not None and not self._was_integrated(expected_oid, branch):
            raise RemoteError(
                f"{remote_name}/{branch} has commits that were never part of your "
                f"branch (tip {str(expected_oid)[:8]}). Force pushing would delete "
                "them. Pull and retry."
            )

        # Safe to force-push
        if refspec is None:
            refspec = f"+refs/heads/{branch}:refs/heads/{branch}"

        callbacks = self._make_callbacks(
            progress_cb, message_cb, username, password, preferred_ssh_key,
        )

        def check_lease(updates) -> None:
            for update in updates:
                # src is what the remote has now (all zeros: no such branch).
                seen = update.src if any(update.src.raw) else None
                if update.dst_refname == f"refs/heads/{branch}" and seen != expected_oid:
                    raise RemoteError(
                        f"{remote_name}/{branch} changed just now. Pull and retry."
                    )

        callbacks.push_negotiation = check_lease

        try:
            if message_cb:
                message_cb(f"Force pushing to {remote_name} (with lease)...")

            remote.push([refspec], callbacks=callbacks)

            result = {
                "remote": remote_name,
                "refspec": refspec,
                "force_with_lease": True,
            }

            if message_cb:
                message_cb(f"Force pushed to {remote_name}")

            logger.info("Force push (with lease) to {}: {}", remote_name, refspec)
            return result

        except pygit2.GitError as exc:
            raise RemoteError(
                f"Force push to {remote_name} failed: {exc}"
            ) from exc

    def add_remote(self, name: str, url: str) -> None:
        """Add a new remote."""
        with self._lock:
            try:
                self._repo.remotes.create(name, url)
                logger.info("Added remote: {} -> {}", name, redact_url(url))
            except (pygit2.AlreadyExistsError, ValueError) as exc:
                if "already exists" in str(exc):
                    raise RemoteError(f"Remote '{name}' already exists")
                raise RemoteError(f"Failed to add remote: {exc}") from exc
            except pygit2.GitError as exc:
                raise RemoteError(f"Failed to add remote: {exc}") from exc

    def edit_remote_url(self, name: str, new_url: str) -> None:
        """Change the URL of an existing remote."""
        with self._lock:
            try:
                self._repo.remotes.set_url(name, new_url)
                logger.info("Updated remote {} URL to {}", name, redact_url(new_url))
            except pygit2.GitError as exc:
                raise RemoteError(f"Failed to edit remote URL: {exc}") from exc

    def remove_remote(self, name: str) -> None:
        """Remove a remote."""
        with self._lock:
            try:
                self._repo.remotes.delete(name)
                logger.info("Removed remote: {}", name)
            except pygit2.GitError as exc:
                raise RemoteError(f"Failed to remove remote: {exc}") from exc

    def delete_remote_branch(self, remote_name: str, branch_name: str) -> None:
        """Delete a branch from the remote."""
        import subprocess
        try:
            result = subprocess_env.run(
                ["git", "push", "--delete", "--", remote_name, branch_name],
                cwd=self._repo.workdir,
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode != 0:
                raise RemoteError(
                    f"Failed to delete remote branch: {result.stderr.strip()}"
                )
            logger.info("Deleted remote branch {}/{}", remote_name, branch_name)
        except subprocess.TimeoutExpired:
            raise RemoteError("Delete remote branch timed out")

    def prune_remote(self, remote_name: str) -> None:
        """Prune stale remote-tracking branches."""
        import subprocess
        try:
            result = subprocess_env.run(
                ["git", "remote", "prune", "--", remote_name],
                cwd=self._repo.workdir,
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode != 0:
                raise RemoteError(
                    f"Failed to prune remote: {result.stderr.strip()}"
                )
            logger.info("Pruned remote: {}", remote_name)
        except subprocess.TimeoutExpired:
            raise RemoteError("Prune remote timed out")

    def _make_callbacks(
        self,
        progress_cb: Optional[Callable] = None,
        message_cb: Optional[Callable] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        preferred_ssh_key: Optional[str] = None,
    ) -> pygit2.RemoteCallbacks:
        """Create pygit2 RemoteCallbacks with credential and progress support."""
        cred_cb = make_credentials_callback(
            username=username, password=password,
            preferred_ssh_key=preferred_ssh_key,
        )

        callbacks = pygit2.RemoteCallbacks(credentials=cred_cb)

        def push_update_reference(refname, message):
            # libgit2 reports a ref the server refused only through this call.
            if message is not None:
                raise RemoteError(f"The remote rejected {refname}: {message}")

        callbacks.push_update_reference = push_update_reference

        if progress_cb:
            def transfer_progress(stats):
                progress_cb(
                    stats.received_objects,
                    stats.total_objects,
                    stats.received_bytes,
                )

            callbacks.transfer_progress = transfer_progress

        return callbacks
