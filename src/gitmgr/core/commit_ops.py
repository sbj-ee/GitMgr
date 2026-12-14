"""Commit creation and amendment operations."""

from __future__ import annotations

from gitmgr.core import subprocess_env

import threading

import pygit2
from loguru import logger

from gitmgr.core.exceptions import CommitError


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
            try:
                if author is None:
                    author = self._default_signature()
                if committer is None:
                    committer = self._default_signature()

                self._repo.index.read()
                tree_oid = self._repo.index.write_tree()

                parents = []
                if not self._repo.head_is_unborn:
                    parents = [self._repo.head.target]

                ref = "HEAD"

                if gpg_sign:
                    oid = self._create_signed_commit(
                        ref, author, committer, message, tree_oid, parents, gpg_key_id
                    )
                else:
                    oid = self._repo.create_commit(
                        ref, author, committer, message, tree_oid, parents
                    )

                logger.debug("Created commit: {}", str(oid)[:8])
                return str(oid)
            except pygit2.GitError as exc:
                raise CommitError(f"Failed to create commit: {exc}") from exc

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

                head_commit = self._repo.head.peel(pygit2.Commit)

                if message is None:
                    message = head_commit.message
                if author is None:
                    author = head_commit.author

                self._repo.index.read()
                tree_oid = self._repo.index.write_tree()

                committer = self._default_signature()

                # Create a new commit with the same parents as current HEAD
                # We pass None as ref to avoid the tip check, then update
                # HEAD manually
                parents = [pid for pid in head_commit.parent_ids]

                if gpg_sign:
                    oid = self._create_signed_commit(
                        None, author, committer, message, tree_oid, parents, gpg_key_id
                    )
                else:
                    oid = self._repo.create_commit(
                        None, author, committer, message, tree_oid, parents
                    )
                # Update HEAD to point to the new commit
                self._repo.head.set_target(oid)

                logger.debug("Amended commit: {}", str(oid)[:8])
                return str(oid)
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

    @staticmethod
    def _format_git_date(signature: pygit2.Signature) -> str:
        """Format a pygit2 signature timestamp for GIT_*_DATE env vars."""
        offset_min = signature.offset
        sign = "+" if offset_min >= 0 else "-"
        hours = abs(offset_min) // 60
        mins = abs(offset_min) % 60
        return f"{signature.time} {sign}{hours:02d}{mins:02d}"

    def _create_signed_commit_via_git(
        self,
        ref: str | None,
        author: pygit2.Signature,
        committer: pygit2.Signature,
        message: str,
        tree_oid: pygit2.Oid,
        parents: list[pygit2.Oid],
        gpg_key_id: str,
    ) -> pygit2.Oid:
        """Create a GPG-signed commit using git commit-tree -S."""
        import os
        import subprocess

        repo_path = self._repo.path if self._repo.is_bare else self._repo.workdir
        cmd = ["git", "-C", repo_path, "commit-tree", str(tree_oid)]
        for parent in parents:
            cmd.extend(["-p", str(parent)])
        if gpg_key_id:
            cmd.append(f"-S{gpg_key_id}")
        else:
            cmd.append("-S")
        cmd.extend(["-m", message])

        env = os.environ.copy()
        env["GIT_AUTHOR_NAME"] = author.name
        env["GIT_AUTHOR_EMAIL"] = author.email
        env["GIT_AUTHOR_DATE"] = self._format_git_date(author)
        env["GIT_COMMITTER_NAME"] = committer.name
        env["GIT_COMMITTER_EMAIL"] = committer.email
        env["GIT_COMMITTER_DATE"] = self._format_git_date(committer)

        result = subprocess_env.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            env=env,
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "unknown error"
            raise CommitError(f"GPG signing failed: {detail}")

        oid = pygit2.Oid(hex=result.stdout.strip())
        if ref:
            self._repo.references.create(ref, oid, force=True)

        logger.debug("Created GPG-signed commit via git: {}", str(oid)[:8])
        return oid

    def _create_signed_commit(
        self,
        ref: str | None,
        author: pygit2.Signature,
        committer: pygit2.Signature,
        message: str,
        tree_oid: pygit2.Oid,
        parents: list[pygit2.Oid],
        gpg_key_id: str,
    ) -> pygit2.Oid:
        """Create a GPG-signed commit.

        Args:
            ref: Reference to update (e.g., "HEAD").
            author: Commit author signature.
            committer: Commit committer signature.
            message: Commit message.
            tree_oid: Tree OID.
            parents: Parent commit OIDs.
            gpg_key_id: GPG key ID or empty for default.

        Returns:
            The OID of the signed commit.

        Raises:
            CommitError: If GPG signing fails.
        """
        import subprocess

        # Check if pygit2 supports commit signing directly
        if hasattr(self._repo, "create_commit_with_signature"):
            try:
                # Create commit buffer
                buf = self._repo.create_commit_string(
                    author, committer, "UTF-8", message, tree_oid, parents
                )

                # Sign with GPG
                cmd = ["gpg", "--status-fd=2", "--detach-sign", "--armor"]
                if gpg_key_id:
                    cmd.extend(["--local-user", gpg_key_id])

                result = subprocess_env.run(
                    cmd,
                    input=buf.encode("utf-8") if isinstance(buf, str) else buf,
                    capture_output=True,
                    timeout=30,
                )

                if result.returncode != 0:
                    raise CommitError(
                        f"GPG signing failed: {result.stderr.decode()}"
                    )

                signature = result.stdout.decode("utf-8")

                # Create signed commit
                oid = self._repo.create_commit_with_signature(
                    buf, signature, "gpggsig"
                )

                # Update ref if specified
                if ref:
                    self._repo.references.create(ref, oid, force=True)

                logger.debug("Created GPG-signed commit: {}", str(oid)[:8])
                return oid

            except AttributeError:
                # Fall through to git commit-tree approach
                pass

        logger.debug(
            "Using git commit-tree for GPG signing "
            "(create_commit_with_signature unavailable)"
        )
        return self._create_signed_commit_via_git(
            ref, author, committer, message, tree_oid, parents, gpg_key_id
        )
