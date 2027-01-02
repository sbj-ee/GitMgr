"""Interactive rebase operations.

Provides a high-level API over pygit2's rebase functionality,
supporting pick, squash, fixup, drop, and reorder operations.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from enum import Enum, auto

import pygit2
from loguru import logger

from gitmgr.core.exceptions import RebaseError
from gitmgr.core.git_cli import GitCommandError, move_head, reset_merge
from gitmgr.core.pygit2_compat import REPOSITORY_STATE_NONE


class RebaseAction(Enum):
    """Action to perform on a commit during interactive rebase."""

    PICK = auto()
    SQUASH = auto()
    FIXUP = auto()
    DROP = auto()


@dataclass
class RebaseStep:
    """A single step in an interactive rebase plan."""

    oid: str
    short_oid: str
    summary: str
    author_name: str
    action: RebaseAction = RebaseAction.PICK


class RebaseEngine:
    """Handles interactive rebase operations."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def get_rebase_plan(
        self, onto_ref: str = "", count: int = 10
    ) -> list[RebaseStep]:
        """Build a rebase plan showing recent commits.

        Args:
            onto_ref: Branch/ref to rebase onto. Defaults to upstream
                      or HEAD~count.
            count: Number of commits to include if no onto_ref given.

        Returns:
            List of RebaseStep in chronological order (oldest first).
        """
        if self._repo.head_is_unborn:
            return []

        head = self._repo.head.peel(pygit2.Commit)

        if onto_ref:
            try:
                branch = self._repo.branches.get(onto_ref)
                if branch is not None:
                    onto_oid = branch.target
                else:
                    onto_oid = pygit2.Oid(hex=onto_ref)
            except (ValueError, pygit2.GitError) as exc:
                raise RebaseError(f"Invalid ref '{onto_ref}': {exc}") from exc
        else:
            # Walk back `count` commits from HEAD
            onto_oid = None
            sort_flags = pygit2.GIT_SORT_TOPOLOGICAL | pygit2.GIT_SORT_TIME
            walker = self._repo.walk(head.id, sort_flags)
            commits_seen = 0
            for commit in walker:
                commits_seen += 1
                if commits_seen > count:
                    onto_oid = commit.id
                    break
            if onto_oid is None:
                # Fewer than count commits - start from root
                onto_oid = head.id
                # Find the root
                walker = self._repo.walk(head.id, sort_flags)
                for commit in walker:
                    onto_oid = commit.id

        # Collect commits from onto_oid to HEAD (exclusive of onto)
        steps = []
        sort_flags = pygit2.GIT_SORT_TOPOLOGICAL | pygit2.GIT_SORT_TIME
        walker = self._repo.walk(head.id, sort_flags)
        for commit in walker:
            if commit.id == onto_oid:
                break
            steps.append(RebaseStep(
                oid=str(commit.id),
                short_oid=str(commit.short_id),
                summary=commit.message.split("\n", 1)[0],
                author_name=commit.author.name,
            ))

        steps.reverse()  # Oldest first
        return steps

    def execute_rebase(
        self, steps: list[RebaseStep], onto_ref: str = ""
    ) -> str:
        """Execute an interactive rebase with the given plan.

        Applies the rebase steps in order, handling squash and fixup
        by combining messages/commits.

        Args:
            steps: The rebase plan (from get_rebase_plan, possibly modified).
            onto_ref: The base to rebase onto.

        Returns:
            OID of the new HEAD after rebase.

        Raises:
            RebaseError: If the rebase fails or encounters conflicts.
        """
        with self._lock:
            try:
                if not steps:
                    raise RebaseError("No steps in rebase plan")

                sig = self._repo.default_signature

                # Determine the onto commit
                if onto_ref:
                    branch = self._repo.branches.get(onto_ref)
                    if branch is not None:
                        onto_commit = self._repo.get(branch.target)
                    else:
                        onto_commit = self._repo.get(
                            pygit2.Oid(hex=onto_ref)
                        )
                else:
                    # onto is the parent of the first step
                    first_oid = pygit2.Oid(hex=steps[0].oid)
                    first_commit = self._repo.get(first_oid)
                    if first_commit.parents:
                        onto_commit = first_commit.parents[0]
                    else:
                        raise RebaseError(
                            "Cannot rebase: first commit has no parent"
                        )

                current_oid = onto_commit.id

                for step in steps:
                    if step.action == RebaseAction.DROP:
                        logger.debug("Dropping {}", step.short_oid)
                        continue

                    orig_commit = self._repo.get(pygit2.Oid(hex=step.oid))
                    if orig_commit is None:
                        raise RebaseError(
                            f"Commit not found: {step.oid}"
                        )

                    # Cherry-pick the commit onto current
                    current_commit = self._repo.get(current_oid)
                    index = self._repo.merge_commits(
                        current_commit, orig_commit
                    )

                    if index.conflicts:
                        conflict_paths = []
                        for entry in index.conflicts:
                            for e in entry:
                                if e is not None:
                                    conflict_paths.append(e.path)
                                    break
                        raise RebaseError(
                            f"Rebase conflict at {step.short_oid}: "
                            f"{', '.join(conflict_paths)}"
                        )

                    tree_oid = index.write_tree(self._repo)

                    if step.action == RebaseAction.SQUASH:
                        # Combine with previous commit: merge messages
                        msg = (
                            f"{current_commit.message}\n\n"
                            f"{orig_commit.message}"
                        )
                        # Replace previous commit (use its parent)
                        parent_oid = (
                            current_commit.parent_ids[0]
                            if current_commit.parents
                            else current_oid
                        )
                        current_oid = self._create_rebased_commit(
                            tree_oid, parent_oid, orig_commit, msg, sig,
                        )
                    elif step.action == RebaseAction.FIXUP:
                        # Combine with previous commit: keep previous message
                        msg = current_commit.message
                        parent_oid = (
                            current_commit.parent_ids[0]
                            if current_commit.parents
                            else current_oid
                        )
                        current_oid = self._create_rebased_commit(
                            tree_oid, parent_oid, orig_commit, msg, sig,
                        )
                    else:
                        # PICK - create new commit on top of current
                        current_oid = self._create_rebased_commit(
                            tree_oid, current_oid, orig_commit,
                            orig_commit.message, sig,
                        )

                # Update HEAD to point to the result
                try:
                    move_head(self._repo, current_oid)
                except GitCommandError as exc:
                    raise RebaseError(
                        "Your uncommitted changes would be overwritten, so "
                        "nothing was changed. Commit or stash them, then rebase "
                        f"again.\n\n{exc}"
                    ) from exc

                logger.info("Rebase completed: {}", str(current_oid)[:8])
                return str(current_oid)

            except RebaseError:
                raise
            except pygit2.GitError as exc:
                raise RebaseError(f"Rebase failed: {exc}") from exc

    def _create_rebased_commit(
        self,
        tree_oid: pygit2.Oid,
        parent_oid: pygit2.Oid,
        orig_commit: pygit2.Commit,
        message: str,
        committer: pygit2.Signature,
    ) -> pygit2.Oid:
        """Create a rebased commit preserving the original author."""
        return self._repo.create_commit(
            None,  # Don't update any ref
            orig_commit.author,
            committer,
            message,
            tree_oid,
            [parent_oid],
        )

    def abort(self) -> None:
        """Abort an in-progress rebase.

        Raises:
            RebaseError: If the abort fails.
        """
        with self._lock:
            try:
                # execute_rebase() changes nothing until it has succeeded, so
                # with no operation in progress there is nothing to undo.
                if self._repo.state() != REPOSITORY_STATE_NONE:
                    reset_merge(self._repo)
                logger.info("Rebase aborted")
            except (GitCommandError, pygit2.GitError) as exc:
                raise RebaseError(f"Rebase abort failed: {exc}") from exc
