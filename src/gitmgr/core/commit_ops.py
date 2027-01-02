"""Commit creation and amendment operations."""

from __future__ import annotations

import os
import threading

import pygit2
from loguru import logger

from gitmgr.core.exceptions import CommitError
from gitmgr.core.git_cli import GitCommandError, run_git


class CommitEngine:
    """Handles commit creation and amendment."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def create_commit(self, message: str, author: pygit2.Signature | None = None,
                      committer: pygit2.Signature | None = None,
                      gpg_sign: bool = False, gpg_key_id: str = "") -> str:
        """Create a new commit from the current index.

        Args:
            message: The commit message.
            author: Optional author signature. Defaults to repo config.
            committer: Optional committer signature. Defaults to repo config.
            gpg_sign: If True, sign the commit with GPG.
            gpg_key_id: GPG key ID to use. Empty string uses default key.

        Returns:
            The OID of the new commit as a hex string.

        Raises:
            CommitError: If the commit fails.
        """
        with self._lock:
            return self._commit(message, author, committer, gpg_sign, gpg_key_id)

    def amend_commit(self, message: str | None = None,
                     author: pygit2.Signature | None = None,
                     gpg_sign: bool = False, gpg_key_id: str = "") -> str:
        """Amend the last commit with the current index.

        Args:
            message: New message. If None, keeps the original message.
            author: New author. If None, keeps the original author.

        Returns:
            The OID of the amended commit as a hex string.

        Raises:
            CommitError: If the amend fails or HEAD is unborn.
        """
        with self._lock:
            try:
                if self._repo.head_is_unborn:
                    raise CommitError("Cannot amend: no commits yet")

                return self._commit(
                    message, author, None, gpg_sign, gpg_key_id, amend=True
                )
            except pygit2.GitError as exc:
                raise CommitError(f"Failed to amend commit: {exc}") from exc

    def cherry_pick(self, oid_str: str) -> str:
        """Cherry-pick a commit onto the current branch.

        Args:
            oid_str: OID of the commit to cherry-pick.

        Returns:
            OID of the new commit as a hex string.

        Raises:
            CommitError: If the cherry-pick fails or results in conflicts.
        """
        with self._lock:
            try:
                if self._repo.head_is_unborn:
                    raise CommitError("Cannot cherry-pick: HEAD is unborn")

                oid = pygit2.Oid(hex=oid_str)
                commit = self._repo.get(oid)
                if commit is None or not isinstance(commit, pygit2.Commit):
                    raise CommitError(f"Commit not found: {oid_str}")

                self._repo.cherrypick(oid)

                if self._repo.index.conflicts:
                    conflict_paths = []
                    for entry in self._repo.index.conflicts:
                        for e in entry:
                            if e is not None:
                                conflict_paths.append(e.path)
                                break
                    raise CommitError(
                        f"Cherry-pick conflicts in: {', '.join(conflict_paths)}"
                    )

                # Auto-merge succeeded - create the commit
                committer = self._default_signature()
                tree_oid = self._repo.index.write_tree()
                head_oid = self._repo.head.target

                new_oid = self._repo.create_commit(
                    "HEAD",
                    commit.author,
                    committer,
                    commit.message,
                    tree_oid,
                    [head_oid],
                )
                self._repo.state_cleanup()

                logger.info(
                    "Cherry-picked {} -> {}", oid_str[:8], str(new_oid)[:8]
                )
                return str(new_oid)
            except CommitError:
                raise
            except pygit2.GitError as exc:
                raise CommitError(
                    f"Cherry-pick failed: {exc}"
                ) from exc

    def undo_last_commit(self, mode: str = "soft") -> str:
        """Undo the last commit by resetting HEAD to its parent.

        Args:
            mode: "soft" keeps changes staged, "mixed" unstages them.

        Returns:
            The parent OID as a hex string.

        Raises:
            CommitError: If HEAD is unborn or the commit has no parents.
        """
        with self._lock:
            try:
                if self._repo.head_is_unborn:
                    raise CommitError("Cannot undo: no commits yet")

                head_commit = self._repo.head.peel(pygit2.Commit)
                if not head_commit.parent_ids:
                    raise CommitError("Cannot undo the initial commit")

                parent_oid = head_commit.parent_ids[0]

                if mode == "soft":
                    self._repo.reset(parent_oid, pygit2.GIT_RESET_SOFT)
                else:
                    self._repo.reset(parent_oid, pygit2.GIT_RESET_MIXED)

                logger.info(
                    "Undo commit {} -> {} ({})",
                    str(head_commit.id)[:8], str(parent_oid)[:8], mode,
                )
                return str(parent_oid)
            except CommitError:
                raise
            except pygit2.GitError as exc:
                raise CommitError(f"Failed to undo commit: {exc}") from exc

    def revert_commit(self, oid_str: str) -> str:
        """Create an inverse commit that undoes the given commit's changes.

        Uses repo.revert() then creates commit if no conflicts.
        Returns new commit OID. Raises CommitError on conflict or failure.
        """
        with self._lock:
            try:
                oid = pygit2.Oid(hex=oid_str)
                commit = self._repo.get(oid)
                if commit is None or not isinstance(commit, pygit2.Commit):
                    raise CommitError(f"Commit not found: {oid_str}")

                self._repo.revert(commit)

                if self._repo.index.conflicts:
                    conflict_paths = []
                    for entry in self._repo.index.conflicts:
                        for e in entry:
                            if e is not None:
                                conflict_paths.append(e.path)
                                break
                    raise CommitError(
                        f"Revert conflicts in: {', '.join(conflict_paths)}"
                    )

                # Auto-revert succeeded, create commit
                committer = self._default_signature()
                tree_oid = self._repo.index.write_tree()
                head_oid = self._repo.head.target

                new_oid = self._repo.create_commit(
                    "HEAD",
                    commit.author,
                    committer,
                    f"Revert \"{commit.message.strip().splitlines()[0]}\"\n\n"
                    f"This reverts commit {oid_str}.",
                    tree_oid,
                    [head_oid],
                )
                self._repo.state_cleanup()

                logger.info("Reverted {} -> {}", oid_str[:8], str(new_oid)[:8])
                return str(new_oid)
            except CommitError:
                raise
            except pygit2.GitError as exc:
                raise CommitError(f"Revert failed: {exc}") from exc

    def reset_to_commit(self, oid_str: str, mode: str = "mixed") -> str:
        """Reset HEAD to the given commit.

        Args:
            oid_str: Target commit OID.
            mode: "soft", "mixed", or "hard".

        Returns target OID.
        Raises CommitError on failure.
        """
        with self._lock:
            try:
                oid = pygit2.Oid(hex=oid_str)
                commit = self._repo.get(oid)
                if commit is None or not isinstance(commit, pygit2.Commit):
                    raise CommitError(f"Commit not found: {oid_str}")

                reset_types = {
                    "soft": pygit2.GIT_RESET_SOFT,
                    "mixed": pygit2.GIT_RESET_MIXED,
                    "hard": pygit2.GIT_RESET_HARD,
                }
                reset_type = reset_types.get(mode)
                if reset_type is None:
                    raise CommitError(f"Invalid reset mode: {mode}")

                self._repo.reset(oid, reset_type)

                logger.info(
                    "Reset {} to {} ({})",
                    self._repo.head.shorthand, oid_str[:8], mode,
                )
                return oid_str
            except CommitError:
                raise
            except pygit2.GitError as exc:
                raise CommitError(f"Reset failed: {exc}") from exc

    def _default_signature(self) -> pygit2.Signature:
        """Get the default signature from repo config."""
        try:
            return self._repo.default_signature
        except pygit2.GitError:
            raise CommitError(
                "No user.name/user.email configured. "
                "Run: git config user.name 'Your Name' && "
                "git config user.email 'you@example.com'"
            )

    def _commit(
        self,
        message: str | None,
        author: pygit2.Signature | None,
        committer: pygit2.Signature | None,
        gpg_sign: bool,
        gpg_key_id: str,
        amend: bool = False,
    ) -> str:
        """Run ``git commit``, so the repository's hooks apply.

        An in-progress merge is concluded with both parents. If a hook or GPG
        fails, nothing is committed and CommitError carries its output.
        """
        if author is None or committer is None:
            self._default_signature()  # A clear error when it isn't configured

        args = ["commit", "--allow-empty", "--cleanup=verbatim"]
        args.append(f"-S{gpg_key_id}" if gpg_sign else "--no-gpg-sign")
        if amend:
            args.append("--amend")
        if message is None:
            args.append("--no-edit")
        else:
            args.extend(["-F", "-"])
        if author is not None:
            args.append(f"--author={author.name} <{author.email}>")
            args.append(f"--date={self._format_git_date(author)}")

        env = os.environ.copy()
        if committer is not None:
            env["GIT_COMMITTER_NAME"] = committer.name
            env["GIT_COMMITTER_EMAIL"] = committer.email
            env["GIT_COMMITTER_DATE"] = self._format_git_date(committer)

        try:
            run_git(self._repo, args, input=message, env=env)
        except GitCommandError as exc:
            raise CommitError(f"Nothing was committed.\n\n{exc}") from exc

        self._repo.index.read()
        oid = str(self._repo.head.target)
        logger.debug("{} commit: {}", "Amended" if amend else "Created", oid[:8])
        return oid

    @staticmethod
    def _format_git_date(signature: pygit2.Signature) -> str:
        """Format a pygit2 signature timestamp for git's date options."""
        offset_min = signature.offset
        sign = "+" if offset_min >= 0 else "-"
        hours = abs(offset_min) // 60
        mins = abs(offset_min) % 60
        return f"{signature.time} {sign}{hours:02d}{mins:02d}"
