"""Diff computation between working directory, index, and commits.

Returns DiffFileInfo/DiffHunkInfo/DiffLineInfo dataclasses.
"""

from __future__ import annotations

from typing import Optional

import pygit2
from loguru import logger

from gitmgr.core.datatypes import (
    DiffFileInfo,
    DiffHunkInfo,
    DiffLineInfo,
    FileStatus,
)
from gitmgr.core.exceptions import RepositoryError

# Map pygit2 delta status to our FileStatus
_DELTA_STATUS_MAP = {
    pygit2.GIT_DELTA_ADDED: FileStatus.ADDED,
    pygit2.GIT_DELTA_DELETED: FileStatus.DELETED,
    pygit2.GIT_DELTA_MODIFIED: FileStatus.MODIFIED,
    pygit2.GIT_DELTA_RENAMED: FileStatus.RENAMED,
    pygit2.GIT_DELTA_COPIED: FileStatus.COPIED,
    pygit2.GIT_DELTA_TYPECHANGE: FileStatus.TYPECHANGE,
    pygit2.GIT_DELTA_CONFLICTED: FileStatus.CONFLICTED,
    pygit2.GIT_DELTA_UNTRACKED: FileStatus.UNTRACKED,
}


_DIFF_ALGORITHM_FLAGS = {
    "patience": pygit2.GIT_DIFF_PATIENCE,
    "minimal": pygit2.GIT_DIFF_MINIMAL,
}


class DiffEngine:
    """Computes diffs between various git trees/index/workdir."""

    def __init__(self, repo: pygit2.Repository, diff_algorithm: str = "myers"):
        self._repo = repo
        self._algorithm = diff_algorithm

    def _algo_flags(self) -> int:
        """Return pygit2 diff flags for the configured algorithm."""
        return _DIFF_ALGORITHM_FLAGS.get(self._algorithm, 0)

    def diff_workdir(
        self,
        ignore_whitespace: bool = False,
        context_lines: int = 3,
    ) -> list[DiffFileInfo]:
        """Diff between the index and the working directory (unstaged changes).

        Equivalent to `git diff` (no flags).
        """
        self._repo.index.read()
        flags = (
            pygit2.GIT_DIFF_INCLUDE_UNTRACKED
            | pygit2.GIT_DIFF_RECURSE_UNTRACKED_DIRS
            | self._algo_flags()
        )
        if ignore_whitespace:
            flags |= pygit2.GIT_DIFF_IGNORE_WHITESPACE
        diff = self._repo.index.diff_to_workdir(
            flags=flags,
            context_lines=context_lines,
        )
        return self._diff_to_file_infos(diff)

    def diff_staged(
        self,
        ignore_whitespace: bool = False,
        context_lines: int = 3,
    ) -> list[DiffFileInfo]:
        """Diff between HEAD and the index (staged changes).

        Equivalent to `git diff --cached`.
        """
        flags = self._algo_flags()
        if ignore_whitespace:
            flags |= pygit2.GIT_DIFF_IGNORE_WHITESPACE
        if self._repo.head_is_unborn:
            diff = self._repo.index.diff_to_tree(
                flags=flags, context_lines=context_lines,
            )
        else:
            head_tree = self._repo.head.peel(pygit2.Tree)
            diff = self._repo.index.diff_to_tree(
                head_tree, flags=flags, context_lines=context_lines,
            )
        return self._diff_to_file_infos(diff)

    def diff_commit(
        self,
        oid_str: str,
        context_lines: int = 3,
        ignore_whitespace: bool = False,
    ) -> list[DiffFileInfo]:
        """Diff a commit against its first parent.

        For the initial commit, diffs against an empty tree.
        """
        oid = pygit2.Oid(hex=oid_str)
        commit = self._repo.get(oid)
        if commit is None or not isinstance(commit, pygit2.Commit):
            raise RepositoryError(f"Commit not found: {oid_str}")

        flags = self._algo_flags()
        if ignore_whitespace:
            flags |= pygit2.GIT_DIFF_IGNORE_WHITESPACE

        if commit.parents:
            parent_tree = commit.parents[0].tree
        else:
            # Initial commit - diff against empty tree
            parent_tree = self._repo.TreeBuilder().write()
            parent_tree = self._repo.get(parent_tree)

        diff = parent_tree.diff_to_tree(
            commit.tree, flags=flags, context_lines=context_lines,
        )
        return self._diff_to_file_infos(diff)

    def diff_between_commits(
        self,
        oid_a: str,
        oid_b: str,
        context_lines: int = 3,
        ignore_whitespace: bool = False,
    ) -> list[DiffFileInfo]:
        """Diff between two commits."""
        commit_a = self._repo.get(pygit2.Oid(hex=oid_a))
        commit_b = self._repo.get(pygit2.Oid(hex=oid_b))
        if not isinstance(commit_a, pygit2.Commit):
            raise RepositoryError(f"Commit not found: {oid_a}")
        if not isinstance(commit_b, pygit2.Commit):
            raise RepositoryError(f"Commit not found: {oid_b}")

        flags = self._algo_flags()
        if ignore_whitespace:
            flags |= pygit2.GIT_DIFF_IGNORE_WHITESPACE

        diff = commit_a.tree.diff_to_tree(
            commit_b.tree, flags=flags, context_lines=context_lines,
        )
        return self._diff_to_file_infos(diff)

    def diff_file_workdir(
        self,
        path: str,
        ignore_whitespace: bool = False,
        context_lines: int = 3,
    ) -> Optional[DiffFileInfo]:
        """Get the working directory diff for a single file."""
        all_diffs = self.diff_workdir(
            ignore_whitespace=ignore_whitespace, context_lines=context_lines,
        )
        for d in all_diffs:
            if d.new_path == path or d.old_path == path:
                return d
        return None

    def diff_file_staged(
        self,
        path: str,
        ignore_whitespace: bool = False,
        context_lines: int = 3,
    ) -> Optional[DiffFileInfo]:
        """Get the staged diff for a single file."""
        all_diffs = self.diff_staged(
            ignore_whitespace=ignore_whitespace, context_lines=context_lines,
        )
        for d in all_diffs:
            if d.new_path == path or d.old_path == path:
                return d
        return None

    def _diff_to_file_infos(self, diff: pygit2.Diff) -> list[DiffFileInfo]:
        """Convert a pygit2 Diff into a list of DiffFileInfo."""
        files = []
        for patch in diff:
            delta = patch.delta
            status = _DELTA_STATUS_MAP.get(
                delta.status, FileStatus.MODIFIED
            )

            hunks = []
            if not delta.is_binary:
                for hunk in patch.hunks:
                    lines = []
                    for line in hunk.lines:
                        lines.append(
                            DiffLineInfo(
                                origin=line.origin,
                                content=line.content,
                                old_lineno=line.old_lineno,
                                new_lineno=line.new_lineno,
                            )
                        )
                    hunks.append(
                        DiffHunkInfo(
                            header=hunk.header.rstrip("\n"),
                            old_start=hunk.old_start,
                            old_lines=hunk.old_lines,
                            new_start=hunk.new_start,
                            new_lines=hunk.new_lines,
                            lines=lines,
                        )
                    )

            additions = sum(
                1 for h in hunks for ln in h.lines if ln.origin == "+"
            )
            deletions = sum(
                1 for h in hunks for ln in h.lines if ln.origin == "-"
            )

            files.append(
                DiffFileInfo(
                    old_path=delta.old_file.path,
                    new_path=delta.new_file.path,
                    status=status,
                    is_binary=delta.is_binary,
                    hunks=hunks,
                    additions=additions,
                    deletions=deletions,
                )
            )
        return files
