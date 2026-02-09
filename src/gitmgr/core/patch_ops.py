"""Patch creation and application."""

from __future__ import annotations

import threading
from datetime import datetime, timezone

import pygit2
from loguru import logger

from gitmgr.core.exceptions import PatchError


class PatchEngine:
    """Create and apply Git patches."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def create_patch(self, oid_str: str) -> str:
        """Generate a patch string from a single commit.

        Returns a standard Git-format patch including headers.
        """
        oid = pygit2.Oid(hex=oid_str)
        commit = self._repo.get(oid)
        if commit is None or not isinstance(commit, pygit2.Commit):
            raise PatchError(f"Commit not found: {oid_str}")

        if commit.parents:
            parent_tree = commit.parents[0].tree
        else:
            empty_tree_oid = self._repo.TreeBuilder().write()
            parent_tree = self._repo.get(empty_tree_oid)

        diff = parent_tree.diff_to_tree(commit.tree)
        patch_body = diff.patch or ""

        # Build standard patch header
        author = commit.author
        dt = datetime.fromtimestamp(author.time, tz=timezone.utc)
        date_str = dt.strftime("%a, %d %b %Y %H:%M:%S %z")
        subject = commit.message.split("\n", 1)[0]
        body = commit.message.split("\n", 1)[1].strip() if "\n" in commit.message else ""

        lines = [
            f"From {oid_str} Mon Sep 17 00:00:00 2001",
            f"From: {author.name} <{author.email}>",
            f"Date: {date_str}",
            f"Subject: [PATCH] {subject}",
            "",
        ]
        if body:
            lines.append(body)
            lines.append("")
        lines.append("---")
        lines.append("")
        lines.append(patch_body)

        return "\n".join(lines)

    def create_patch_range(
        self, oid_start: str, oid_end: str,
    ) -> list[tuple[str, str]]:
        """Generate patches for a range of commits.

        Walks from oid_end back to oid_start (exclusive), returns
        patches in chronological order (oldest first).

        Returns:
            List of (oid_hex, patch_text) tuples.
        """
        start_oid = pygit2.Oid(hex=oid_start)
        end_oid = pygit2.Oid(hex=oid_end)

        walker = self._repo.walk(
            end_oid, pygit2.GIT_SORT_TOPOLOGICAL | pygit2.GIT_SORT_REVERSE,
        )
        walker.hide(start_oid)

        patches = []
        for commit in walker:
            patch_text = self.create_patch(str(commit.id))
            patches.append((str(commit.id), patch_text))

        return patches

    def apply_patch(self, patch_text: str) -> None:
        """Apply a patch to the working directory.

        Raises:
            PatchError: If the patch cannot be applied.
        """
        with self._lock:
            try:
                diff = pygit2.Diff.parse_diff(patch_text)
                self._repo.apply(diff)
                self._repo.index.read()
                logger.info("Applied patch successfully")
            except pygit2.GitError as exc:
                raise PatchError(f"Failed to apply patch: {exc}") from exc
