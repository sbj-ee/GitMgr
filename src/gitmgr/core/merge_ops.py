"""Merge and conflict resolution operations."""

from __future__ import annotations

import threading

import pygit2
from loguru import logger

from gitmgr.core.exceptions import MergeConflictError, MergeError
from gitmgr.core.git_cli import (
    GitCommandError,
    has_staged_changes,
    move_head,
    reset_merge,
    run_git,
    write_worktree_file,
)


class MergeEngine:
    """Handles merge operations and conflict detection."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def merge_branch(self, branch_name: str) -> dict:
        """Merge a branch into the current HEAD.

        Args:
            branch_name: Name of the branch to merge.

        Returns:
            Dict with merge result: {"result": "up_to_date"|"fast_forward"|"merged"|"conflicts",
                                      "conflicts": list[str] if conflicts}

        Raises:
            MergeError: If the merge fails.
            MergeConflictError: If conflicts are detected.
        """
        with self._lock:
            try:
                # Resolve branch to OID
                branch = self._repo.branches.get(branch_name)
                if branch is None:
                    raise MergeError(f"Branch '{branch_name}' not found")

                their_oid = branch.target
                analysis, preference = self._repo.merge_analysis(their_oid)

                if analysis & pygit2.GIT_MERGE_ANALYSIS_UP_TO_DATE:
                    logger.info("Merge {}: already up to date", branch_name)
                    return {"result": "up_to_date"}

                if analysis & pygit2.GIT_MERGE_ANALYSIS_FASTFORWARD:
                    return self._fast_forward(their_oid, branch_name)

                if analysis & pygit2.GIT_MERGE_ANALYSIS_NORMAL:
                    return self._normal_merge(their_oid, branch_name)

                raise MergeError("Cannot merge: unexpected analysis result")
            except (MergeError, MergeConflictError):
                raise
            except pygit2.GitError as exc:
                raise MergeError(f"Merge failed: {exc}") from exc

    def _fast_forward(self, their_oid: pygit2.Oid, branch_name: str) -> dict:
        """Perform a fast-forward merge."""
        try:
            move_head(self._repo, their_oid)
        except GitCommandError as exc:
            raise MergeError(
                "Your uncommitted changes would be overwritten, so nothing was "
                f"changed. Commit or stash them, then merge again.\n\n{exc}"
            ) from exc
        logger.info("Fast-forwarded to {}", branch_name)
        return {"result": "fast_forward"}

    def _normal_merge(self, their_oid: pygit2.Oid, branch_name: str) -> dict:
        """Perform a normal merge, potentially with conflicts."""
        if has_staged_changes(self._repo):
            raise MergeError(
                "You have staged changes. Commit or stash them, then merge again."
            )
        self._repo.merge(their_oid)

        if self._repo.index.conflicts:
            conflict_paths = []
            for entry in self._repo.index.conflicts:
                # entry is (ancestor, ours, theirs) - any could be None
                for e in entry:
                    if e is not None:
                        conflict_paths.append(e.path)
                        break
            logger.warning("Merge conflicts in: {}", conflict_paths)
            return {"result": "conflicts", "conflicts": conflict_paths}

        # Auto-merge succeeded - create merge commit
        user = self._repo.default_signature
        tree = self._repo.index.write_tree()
        head_oid = self._repo.head.target
        message = f"Merge branch '{branch_name}'"
        self._repo.create_commit(
            "HEAD", user, user, message, tree, [head_oid, their_oid]
        )
        self._repo.state_cleanup()
        logger.info("Merged {}", branch_name)
        return {"result": "merged"}

    def abort(self) -> None:
        """Abort an in-progress merge.

        Untracked files and edits to files outside the merge are kept.

        Raises:
            MergeError: If the abort fails.
        """
        with self._lock:
            try:
                reset_merge(self._repo)
                logger.info("Merge aborted")
            except (GitCommandError, pygit2.GitError) as exc:
                raise MergeError(f"Merge abort failed: {exc}") from exc

    def get_conflicts(self) -> list[dict]:
        """Get list of conflicting files with their content.

        Returns:
            List of dicts with keys: path, ancestor, ours, theirs.
            Each content value is bytes or None.
        """
        conflicts = []
        if not self._repo.index.conflicts:
            return conflicts

        for ancestor, ours, theirs in self._repo.index.conflicts:
            path = None
            ancestor_content = None
            ours_content = None
            theirs_content = None

            if ancestor:
                path = ancestor.path
                blob = self._repo.get(ancestor.id)
                ancestor_content = blob.data if blob else None
            if ours:
                path = path or ours.path
                blob = self._repo.get(ours.id)
                ours_content = blob.data if blob else None
            if theirs:
                path = path or theirs.path
                blob = self._repo.get(theirs.id)
                theirs_content = blob.data if blob else None

            if path:
                conflicts.append({
                    "path": path,
                    "ancestor": ancestor_content,
                    "ours": ours_content,
                    "theirs": theirs_content,
                })

        return conflicts

    def resolve_all_ours(self, paths: list[str]) -> None:
        """Resolve all conflicts using 'ours' version."""
        for path in paths:
            conflicts = self.get_conflicts()
            for c in conflicts:
                if c["path"] == path and c["ours"] is not None:
                    self.resolve_conflict(path, c["ours"])
                    break

    def resolve_all_theirs(self, paths: list[str]) -> None:
        """Resolve all conflicts using 'theirs' version."""
        for path in paths:
            conflicts = self.get_conflicts()
            for c in conflicts:
                if c["path"] == path and c["theirs"] is not None:
                    self.resolve_conflict(path, c["theirs"])
                    break

    def resolve_conflict(self, path: str, content: bytes) -> None:
        """Mark a conflict as resolved by writing the resolved content.

        Args:
            path: File path to resolve.
            content: The resolved file content.

        Raises:
            MergeError: If the resolution fails.
        """
        with self._lock:
            try:
                # A conflicted symlink is resolved to a symlink, not to a file
                # holding its target.
                symlink = False
                try:
                    sides = self._repo.index.conflicts[path]
                except (KeyError, TypeError):
                    sides = ()
                for side in sides:
                    if (
                        side is not None
                        and side.mode == pygit2.enums.FileMode.LINK
                        and self._repo[side.id].data == content
                    ):
                        symlink = True

                write_worktree_file(self._repo, path, content, symlink=symlink)
                run_git(self._repo, ["add", "-f", "--", path])
                # Put the checked-out form (e.g. LFS content) in the worktree.
                run_git(self._repo, ["restore", "--worktree", "--", path])
                self._repo.index.read()
                logger.info("Resolved conflict: {}", path)
            except (GitCommandError, pygit2.GitError, OSError) as exc:
                raise MergeError(
                    f"Failed to resolve conflict in {path}: {exc}"
                ) from exc
