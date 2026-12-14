"""Diff computation between working directory, index, and commits.

Returns DiffFileInfo/DiffHunkInfo/DiffLineInfo dataclasses.
"""

from __future__ import annotations

import os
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


# Files over this size are listed but not diffed line by line; generating
# and showing a patch for a multi-megabyte file takes seconds.
DEFAULT_MAX_DIFF_BYTES = 1024 * 1024

# Formats that are binary even when libgit2's check (a NUL byte near the
# start) misses it: PDFs, for example, often begin with plain ASCII and were
# diffed as hundreds of thousands of "text" lines.
BINARY_EXTENSIONS = frozenset({
    # documents
    "pdf", "epub", "mobi", "azw", "azw3", "doc", "docx", "xls", "xlsx",
    "ppt", "pptx", "odt", "ods", "odp", "odg", "pages", "numbers", "key",
    # archives and packages
    "zip", "gz", "tgz", "bz2", "xz", "zst", "7z", "rar", "tar", "jar", "war",
    "whl", "deb", "rpm", "apk", "dmg", "iso", "pkg",
    # images (SVG is text and stays diffable)
    "png", "jpg", "jpeg", "gif", "bmp", "ico", "icns", "webp", "tif", "tiff",
    "psd", "heic", "avif", "raw", "cr2", "nef",
    # audio and video
    "mp3", "wav", "flac", "ogg", "m4a", "aac", "mp4", "m4v", "mov", "avi",
    "mkv", "webm",
    # fonts
    "ttf", "otf", "woff", "woff2", "eot",
    # compiled code and databases
    "exe", "dll", "so", "dylib", "o", "a", "lib", "class", "pyc", "pyo",
    "wasm", "sqlite", "sqlite3", "db",
})


def has_binary_extension(path: str | None) -> bool:
    """True if the path's extension names a known binary format."""
    if not path:
        return False
    _root, ext = os.path.splitext(path)
    return ext[1:].lower() in BINARY_EXTENSIONS


_DIFF_ALGORITHM_FLAGS = {
    "patience": pygit2.GIT_DIFF_PATIENCE,
    "minimal": pygit2.GIT_DIFF_MINIMAL,
}


class DiffEngine:
    """Computes diffs between various git trees/index/workdir."""

    def __init__(
        self,
        repo: pygit2.Repository,
        diff_algorithm: str = "myers",
        max_file_bytes: int | None = DEFAULT_MAX_DIFF_BYTES,
    ):
        self._repo = repo
        self._algorithm = diff_algorithm
        # None or <= 0 disables the size limit.
        self._max_file_bytes = max_file_bytes if max_file_bytes and max_file_bytes > 0 else None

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

    def _side_size(self, diff_file) -> int:
        """Size in bytes of one side of a delta, without loading the blob."""
        if diff_file is None or not diff_file.path:
            return 0
        if diff_file.size:
            return diff_file.size
        oid = diff_file.id
        if oid is not None and not oid.raw == b"\0" * len(oid.raw):
            try:
                odb = self._repo.odb
                if hasattr(odb, "read_header"):  # pygit2 >= 1.19.2
                    return odb.read_header(oid)[1]
                return self._repo[oid].size  # older pygit2: loads the object
            except (KeyError, ValueError, pygit2.GitError):
                pass
        workdir = self._repo.workdir
        if workdir:  # Working-tree side that has not been hashed yet
            try:
                return os.path.getsize(os.path.join(workdir, diff_file.path))
            except OSError:
                pass
        return 0

    def _diff_to_file_infos(self, diff: pygit2.Diff) -> list[DiffFileInfo]:
        """Convert a pygit2 Diff into a list of DiffFileInfo.

        Known binary formats and files over the size limit are listed
        without generating a patch, which is what made such commits slow.
        """
        files = []
        for index, delta in enumerate(diff.deltas):
            status = _DELTA_STATUS_MAP.get(delta.status, FileStatus.MODIFIED)
            old_path = delta.old_file.path
            new_path = delta.new_file.path

            if has_binary_extension(new_path or old_path):
                files.append(DiffFileInfo(
                    old_path=old_path, new_path=new_path, status=status,
                    is_binary=True,
                ))
                continue

            if self._max_file_bytes is not None:
                size = max(self._side_size(delta.old_file),
                           self._side_size(delta.new_file))
                if size > self._max_file_bytes:
                    logger.debug(f"Skipping diff of {new_path}: {size} bytes")
                    files.append(DiffFileInfo(
                        old_path=old_path, new_path=new_path, status=status,
                        is_too_large=True, size=size,
                    ))
                    continue

            patch = diff[index]
            if patch is None:  # Unmodified entry; nothing to show
                files.append(DiffFileInfo(
                    old_path=old_path, new_path=new_path, status=status,
                ))
                continue
            delta = patch.delta

            hunks = []
            if not delta.is_binary:
                for hunk in patch.hunks:
                    lines = [
                        DiffLineInfo(
                            origin=line.origin,
                            content=line.content,
                            old_lineno=line.old_lineno,
                            new_lineno=line.new_lineno,
                        )
                        for line in hunk.lines
                    ]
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
