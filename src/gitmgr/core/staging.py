"""File, hunk, and line-level staging and unstaging.

This module handles all staging operations against the git index:
- Stage/unstage entire files
- Stage/unstage individual hunks
- Stage/unstage individual lines (Phase 2)
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Optional

import pygit2
from loguru import logger

from gitmgr.core.exceptions import StagingError


class StagingEngine:
    """Handles staging and unstaging operations against the git index."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def stage_file(self, path: str) -> None:
        """Stage an entire file (git add <path>).

        Handles new, modified, and deleted files.
        """
        with self._lock:
            try:
                workdir = self._repo.workdir
                full_path = Path(workdir) / path
                if full_path.exists():
                    self._repo.index.add(path)
                else:
                    # File was deleted - remove from index
                    self._repo.index.remove(path)
                self._repo.index.write()
                logger.debug("Staged file: {}", path)
            except pygit2.GitError as exc:
                raise StagingError(f"Failed to stage {path}: {exc}") from exc

    def unstage_file(self, path: str) -> None:
        """Unstage a file (git reset HEAD <path>).

        Resets the index entry to match HEAD. For new files, removes
        the index entry entirely.
        """
        with self._lock:
            try:
                if self._repo.head_is_unborn:
                    # No HEAD to reset to - just remove from index
                    try:
                        self._repo.index.remove(path)
                    except pygit2.GitError:
                        pass
                else:
                    head_commit = self._repo.head.peel(pygit2.Commit)
                    try:
                        # Get the entry from HEAD's tree
                        tree_entry = head_commit.tree[path]
                        # File exists in HEAD - reset index to HEAD version
                        blob = self._repo.get(tree_entry.id)
                        ientry = pygit2.IndexEntry(
                            path, tree_entry.id, tree_entry.filemode
                        )
                        self._repo.index.add(ientry)
                    except KeyError:
                        # File doesn't exist in HEAD - it's newly added
                        try:
                            self._repo.index.remove(path)
                        except pygit2.GitError:
                            pass
                self._repo.index.write()
                logger.debug("Unstaged file: {}", path)
            except pygit2.GitError as exc:
                raise StagingError(
                    f"Failed to unstage {path}: {exc}"
                ) from exc

    def stage_all(self) -> None:
        """Stage all modified, new, and deleted files."""
        with self._lock:
            try:
                self._repo.index.add_all()
                self._repo.index.write()
                logger.debug("Staged all files")
            except pygit2.GitError as exc:
                raise StagingError(f"Failed to stage all: {exc}") from exc

    def unstage_all(self) -> None:
        """Unstage all staged files."""
        with self._lock:
            try:
                if self._repo.head_is_unborn:
                    # Remove everything from index
                    self._repo.index.clear()
                else:
                    head_commit = self._repo.head.peel(pygit2.Commit)
                    self._repo.index.read_tree(head_commit.tree)
                self._repo.index.write()
                logger.debug("Unstaged all files")
            except pygit2.GitError as exc:
                raise StagingError(
                    f"Failed to unstage all: {exc}"
                ) from exc

    def discard_file(self, path: str) -> None:
        """Discard unstaged changes to a file (git checkout -- <path>).

        For untracked files, deletes the file. For modified files,
        restores to the index version (or HEAD if not staged).
        """
        with self._lock:
            try:
                workdir = self._repo.workdir
                full_path = Path(workdir) / path

                # Check if file is untracked
                try:
                    status = self._repo.status_file(path)
                except KeyError:
                    # File doesn't exist at all - nothing to discard
                    return
                if status & pygit2.GIT_STATUS_WT_NEW:
                    # Untracked file - delete it
                    if full_path.exists():
                        full_path.unlink()
                    logger.debug("Deleted untracked file: {}", path)
                    return

                # Try to restore from index first, then from HEAD
                try:
                    entry = self._repo.index[path]
                    blob = self._repo.get(entry.id)
                    full_path.write_bytes(blob.data)
                except (KeyError, pygit2.GitError):
                    if not self._repo.head_is_unborn:
                        head_tree = self._repo.head.peel(pygit2.Tree)
                        try:
                            tree_entry = head_tree[path]
                            blob = self._repo.get(tree_entry.id)
                            full_path.write_bytes(blob.data)
                        except KeyError:
                            pass
                logger.debug("Discarded changes: {}", path)
            except pygit2.GitError as exc:
                raise StagingError(
                    f"Failed to discard {path}: {exc}"
                ) from exc

    def stage_hunk(self, path: str, hunk_index: int) -> None:
        """Stage a single hunk from the working directory diff.

        Constructs a filtered patch containing only the specified hunk,
        then applies it to the index.

        Args:
            path: File path relative to the repo root.
            hunk_index: Zero-based index of the hunk to stage.
        """
        with self._lock:
            try:
                self._repo.index.read()
                diff = self._repo.index.diff_to_workdir(
                    flags=pygit2.GIT_DIFF_INCLUDE_UNTRACKED,
                )
                patch = self._find_patch_for_path(diff, path)
                if patch is None:
                    raise StagingError(f"No diff found for {path}")

                if hunk_index < 0 or hunk_index >= len(list(patch.hunks)):
                    raise StagingError(
                        f"Hunk index {hunk_index} out of range for {path}"
                    )

                filtered = self._build_single_hunk_patch(patch, hunk_index)
                parsed = pygit2.Diff.parse_diff(filtered)
                self._repo.apply(parsed, location=pygit2.GIT_APPLY_LOCATION_INDEX)
                self._repo.index.write()
                logger.debug("Staged hunk {} of {}", hunk_index, path)
            except pygit2.GitError as exc:
                raise StagingError(
                    f"Failed to stage hunk {hunk_index} of {path}: {exc}"
                ) from exc

    def unstage_hunk(self, path: str, hunk_index: int) -> None:
        """Unstage a single hunk from the index.

        Constructs a reversed patch for the specified hunk from the staged
        diff, then applies it to the index.

        Args:
            path: File path relative to the repo root.
            hunk_index: Zero-based index of the hunk to unstage.
        """
        with self._lock:
            try:
                self._repo.index.read()

                # Get staged diff (HEAD vs index)
                if self._repo.head_is_unborn:
                    diff = self._repo.index.diff_to_tree()
                else:
                    head_tree = self._repo.head.peel(pygit2.Tree)
                    diff = self._repo.index.diff_to_tree(head_tree)

                patch = self._find_patch_for_path(diff, path)
                if patch is None:
                    raise StagingError(f"No staged diff found for {path}")

                hunks = list(patch.hunks)
                if hunk_index < 0 or hunk_index >= len(hunks):
                    raise StagingError(
                        f"Hunk index {hunk_index} out of range for {path}"
                    )

                # Build a reversed patch to undo the staged hunk
                filtered = self._build_reversed_hunk_patch(patch, hunk_index)
                parsed = pygit2.Diff.parse_diff(filtered)
                self._repo.apply(
                    parsed, location=pygit2.GIT_APPLY_LOCATION_INDEX
                )
                self._repo.index.write()
                logger.debug("Unstaged hunk {} of {}", hunk_index, path)
            except pygit2.GitError as exc:
                raise StagingError(
                    f"Failed to unstage hunk {hunk_index} of {path}: {exc}"
                ) from exc

    def stage_lines(
        self, path: str, hunk_index: int, line_indices: set[int]
    ) -> None:
        """Stage selected lines from a hunk.

        Constructs a filtered patch containing only the specified lines,
        then applies it to the index.

        Args:
            path: File path relative to the repo root.
            hunk_index: Zero-based index of the hunk.
            line_indices: Set of zero-based indices into the hunk's lines
                          to include (only + and - lines are meaningful).
        """
        with self._lock:
            try:
                self._repo.index.read()
                diff = self._repo.index.diff_to_workdir(
                    flags=pygit2.GIT_DIFF_INCLUDE_UNTRACKED,
                )
                patch = self._find_patch_for_path(diff, path)
                if patch is None:
                    raise StagingError(f"No diff found for {path}")

                hunks = list(patch.hunks)
                if hunk_index < 0 or hunk_index >= len(hunks):
                    raise StagingError(
                        f"Hunk index {hunk_index} out of range for {path}"
                    )

                filtered = self._build_filtered_hunk_patch(
                    patch, hunk_index, line_indices
                )
                parsed = pygit2.Diff.parse_diff(filtered)
                self._repo.apply(
                    parsed, location=pygit2.GIT_APPLY_LOCATION_INDEX
                )
                self._repo.index.write()
                logger.debug(
                    "Staged {} lines of hunk {} of {}",
                    len(line_indices), hunk_index, path,
                )
            except pygit2.GitError as exc:
                raise StagingError(
                    f"Failed to stage lines of hunk {hunk_index} of {path}: "
                    f"{exc}"
                ) from exc

    def unstage_lines(
        self, path: str, hunk_index: int, line_indices: set[int]
    ) -> None:
        """Unstage selected lines from a staged hunk.

        Constructs a reversed filtered patch containing only the specified
        lines, then applies it to the index.

        Args:
            path: File path relative to the repo root.
            hunk_index: Zero-based index of the hunk.
            line_indices: Set of zero-based indices into the hunk's lines
                          to include (only + and - lines are meaningful).
        """
        with self._lock:
            try:
                self._repo.index.read()

                if self._repo.head_is_unborn:
                    diff = self._repo.index.diff_to_tree()
                else:
                    head_tree = self._repo.head.peel(pygit2.Tree)
                    diff = self._repo.index.diff_to_tree(head_tree)

                patch = self._find_patch_for_path(diff, path)
                if patch is None:
                    raise StagingError(f"No staged diff found for {path}")

                hunks = list(patch.hunks)
                if hunk_index < 0 or hunk_index >= len(hunks):
                    raise StagingError(
                        f"Hunk index {hunk_index} out of range for {path}"
                    )

                filtered = self._build_reversed_filtered_hunk_patch(
                    patch, hunk_index, line_indices
                )
                parsed = pygit2.Diff.parse_diff(filtered)
                self._repo.apply(
                    parsed, location=pygit2.GIT_APPLY_LOCATION_INDEX
                )
                self._repo.index.write()
                logger.debug(
                    "Unstaged {} lines of hunk {} of {}",
                    len(line_indices), hunk_index, path,
                )
            except pygit2.GitError as exc:
                raise StagingError(
                    f"Failed to unstage lines of hunk {hunk_index} of "
                    f"{path}: {exc}"
                ) from exc

    def discard_hunk(self, path: str, hunk_index: int) -> None:
        """Discard a single hunk from the working directory.

        Constructs a reversed patch for the specified hunk from the workdir
        diff, then applies it to the working directory to undo just that hunk.

        Args:
            path: File path relative to the repo root.
            hunk_index: Zero-based index of the hunk to discard.
        """
        with self._lock:
            try:
                self._repo.index.read()
                diff = self._repo.index.diff_to_workdir(
                    flags=pygit2.GIT_DIFF_INCLUDE_UNTRACKED,
                )
                patch = self._find_patch_for_path(diff, path)
                if patch is None:
                    raise StagingError(f"No diff found for {path}")

                hunks = list(patch.hunks)
                if hunk_index < 0 or hunk_index >= len(hunks):
                    raise StagingError(
                        f"Hunk index {hunk_index} out of range for {path}"
                    )

                reversed_patch = self._build_reversed_hunk_patch(
                    patch, hunk_index
                )
                parsed = pygit2.Diff.parse_diff(reversed_patch)
                self._repo.apply(
                    parsed,
                    location=pygit2.GIT_APPLY_LOCATION_WORKDIR,
                )
                logger.debug("Discarded hunk {} of {}", hunk_index, path)
            except pygit2.GitError as exc:
                raise StagingError(
                    f"Failed to discard hunk {hunk_index} of {path}: {exc}"
                ) from exc

    def discard_lines(
        self, path: str, hunk_index: int, line_indices: set[int]
    ) -> None:
        """Discard selected lines from the working directory.

        Constructs a reversed filtered patch for the specified lines from
        the workdir diff, then applies it to the working directory.

        Args:
            path: File path relative to the repo root.
            hunk_index: Zero-based index of the hunk.
            line_indices: Set of zero-based indices into the hunk's lines
                          to discard (only + and - lines are meaningful).
        """
        with self._lock:
            try:
                self._repo.index.read()
                diff = self._repo.index.diff_to_workdir(
                    flags=pygit2.GIT_DIFF_INCLUDE_UNTRACKED,
                )
                patch = self._find_patch_for_path(diff, path)
                if patch is None:
                    raise StagingError(f"No diff found for {path}")

                hunks = list(patch.hunks)
                if hunk_index < 0 or hunk_index >= len(hunks):
                    raise StagingError(
                        f"Hunk index {hunk_index} out of range for {path}"
                    )

                filtered = self._build_reversed_filtered_hunk_patch(
                    patch, hunk_index, line_indices
                )
                parsed = pygit2.Diff.parse_diff(filtered)
                self._repo.apply(
                    parsed,
                    location=pygit2.GIT_APPLY_LOCATION_WORKDIR,
                )
                logger.debug(
                    "Discarded {} lines of hunk {} of {}",
                    len(line_indices), hunk_index, path,
                )
            except pygit2.GitError as exc:
                raise StagingError(
                    f"Failed to discard lines of hunk {hunk_index} of "
                    f"{path}: {exc}"
                ) from exc

    def _find_patch_for_path(
        self, diff: pygit2.Diff, path: str
    ) -> Optional[pygit2.Patch]:
        """Find the patch for a specific file in a diff."""
        for patch in diff:
            delta = patch.delta
            if delta.new_file.path == path or delta.old_file.path == path:
                return patch
        return None

    def _build_single_hunk_patch(
        self, patch: pygit2.Patch, hunk_index: int
    ) -> str:
        """Build a valid patch string containing only one hunk.

        This reconstructs the patch header and the specific hunk,
        producing a string that can be parsed by pygit2.Diff.parse_diff().
        """
        delta = patch.delta
        old_path = delta.old_file.path
        new_path = delta.new_file.path

        hunks = list(patch.hunks)
        hunk = hunks[hunk_index]

        lines = []
        # Diff header
        lines.append(f"diff --git a/{old_path} b/{new_path}")
        lines.append(f"--- a/{old_path}")
        lines.append(f"+++ b/{new_path}")

        # Hunk header
        lines.append(hunk.header.rstrip("\n"))

        # Hunk lines
        for line in hunk.lines:
            origin = line.origin
            content = line.content.rstrip("\n")
            if origin in ("+", "-", " "):
                lines.append(f"{origin}{content}")
            elif origin in (">", "<"):
                lines.append("\\ No newline at end of file")

        result = "\n".join(lines)
        if not result.endswith("\n"):
            result += "\n"
        return result

    def _build_reversed_hunk_patch(
        self, patch: pygit2.Patch, hunk_index: int
    ) -> str:
        """Build a reversed patch string for one hunk to undo staging.

        Swaps additions/deletions and a/b paths so the patch undoes
        the staged change when applied to the index.
        """
        delta = patch.delta
        old_path = delta.old_file.path
        new_path = delta.new_file.path

        hunks = list(patch.hunks)
        hunk = hunks[hunk_index]

        lines = []
        # Reversed diff header (swap a/b)
        lines.append(f"diff --git a/{new_path} b/{old_path}")
        lines.append(f"--- a/{new_path}")
        lines.append(f"+++ b/{old_path}")

        # Reversed hunk header (swap old/new line numbers)
        lines.append(
            f"@@ -{hunk.new_start},{hunk.new_lines} "
            f"+{hunk.old_start},{hunk.old_lines} @@"
        )

        # Reversed hunk lines (swap + and -)
        for line in hunk.lines:
            origin = line.origin
            content = line.content.rstrip("\n")
            if origin == "+":
                lines.append(f"-{content}")
            elif origin == "-":
                lines.append(f"+{content}")
            elif origin == " ":
                lines.append(f" {content}")
            elif origin in (">", "<"):
                lines.append("\\ No newline at end of file")

        result = "\n".join(lines)
        if not result.endswith("\n"):
            result += "\n"
        return result

    def _build_filtered_hunk_patch(
        self,
        patch: pygit2.Patch,
        hunk_index: int,
        selected: set[int],
    ) -> str:
        """Build a patch with only selected lines from a hunk for staging.

        For staging from workdir -> index:
        - Context lines: keep as context
        - Selected "+" lines: keep as "+" (stage the addition)
        - Non-selected "+" lines: omit (don't stage)
        - Selected "-" lines: keep as "-" (stage the deletion)
        - Non-selected "-" lines: convert to " " context (keep in index)
        """
        delta = patch.delta
        old_path = delta.old_file.path
        new_path = delta.new_file.path
        hunk = list(patch.hunks)[hunk_index]

        body_lines = []
        old_count = 0
        new_count = 0

        for i, line in enumerate(hunk.lines):
            origin = line.origin
            content = line.content.rstrip("\n")
            if origin == " ":
                body_lines.append(f" {content}")
                old_count += 1
                new_count += 1
            elif origin == "+":
                if i in selected:
                    body_lines.append(f"+{content}")
                    new_count += 1
                # Non-selected additions: omit entirely
            elif origin == "-":
                if i in selected:
                    body_lines.append(f"-{content}")
                    old_count += 1
                else:
                    body_lines.append(f" {content}")
                    old_count += 1
                    new_count += 1
            elif origin in (">", "<"):
                body_lines.append("\\ No newline at end of file")

        lines = [
            f"diff --git a/{old_path} b/{new_path}",
            f"--- a/{old_path}",
            f"+++ b/{new_path}",
            f"@@ -{hunk.old_start},{old_count} +{hunk.new_start},{new_count} @@",
        ]
        lines.extend(body_lines)

        result = "\n".join(lines)
        if not result.endswith("\n"):
            result += "\n"
        return result

    def _build_reversed_filtered_hunk_patch(
        self,
        patch: pygit2.Patch,
        hunk_index: int,
        selected: set[int],
    ) -> str:
        """Build a reversed patch with only selected lines for unstaging.

        The staged diff is HEAD->index. The reversed patch transforms
        the INDEX back toward HEAD for the selected lines.

        In the index, only context (" ") and addition ("+") lines exist.
        Deletion ("-") lines are NOT in the index.

        - Context lines: keep as context (in both old/new)
        - Selected "+" lines: reverse to "-" (remove from index)
        - Non-selected "+" lines: keep as " " context (stays in index)
        - Selected "-" lines: reverse to "+" (restore to index)
        - Non-selected "-" lines: SKIP (not in index, stays removed)
        """
        delta = patch.delta
        old_path = delta.old_file.path
        new_path = delta.new_file.path
        hunk = list(patch.hunks)[hunk_index]

        body_lines = []
        old_count = 0
        new_count = 0

        for i, line in enumerate(hunk.lines):
            origin = line.origin
            content = line.content.rstrip("\n")
            if origin == " ":
                body_lines.append(f" {content}")
                old_count += 1
                new_count += 1
            elif origin == "+":
                if i in selected:
                    body_lines.append(f"-{content}")
                    old_count += 1
                else:
                    body_lines.append(f" {content}")
                    old_count += 1
                    new_count += 1
            elif origin == "-":
                if i in selected:
                    body_lines.append(f"+{content}")
                    new_count += 1
                # Non-selected "-" lines: skip (not in index)
            elif origin in (">", "<"):
                body_lines.append("\\ No newline at end of file")

        # Reversed: swap paths and adjust start lines
        lines = [
            f"diff --git a/{new_path} b/{old_path}",
            f"--- a/{new_path}",
            f"+++ b/{old_path}",
            f"@@ -{hunk.new_start},{old_count} +{hunk.old_start},{new_count} @@",
        ]
        lines.extend(body_lines)

        result = "\n".join(lines)
        if not result.endswith("\n"):
            result += "\n"
        return result

    def rename_file(self, old_path: str, new_path: str) -> None:
        """Rename a file in workdir and update index."""
        with self._lock:
            workdir = self._repo.workdir
            old_full = os.path.join(workdir, old_path)
            new_full = os.path.join(workdir, new_path)
            if not os.path.exists(old_full):
                raise StagingError(f"File not found: {old_path}")
            os.makedirs(os.path.dirname(new_full), exist_ok=True)
            os.rename(old_full, new_full)
            self._repo.index.read()
            try:
                self._repo.index.remove(old_path)
            except (KeyError, OSError):
                pass
            self._repo.index.add(new_path)
            self._repo.index.write()
            logger.debug("Renamed {} -> {}", old_path, new_path)

    def delete_file(self, path: str) -> None:
        """Delete a file from workdir and index."""
        with self._lock:
            full_path = os.path.join(self._repo.workdir, path)
            if os.path.exists(full_path):
                os.remove(full_path)
            self._repo.index.read()
            try:
                self._repo.index.remove(path)
            except (KeyError, OSError):
                pass
            self._repo.index.write()
            logger.debug("Deleted {}", path)

    def untrack_file(self, path: str, add_to_gitignore: bool = False) -> None:
        """Remove file from index but keep in workdir (git rm --cached)."""
        with self._lock:
            self._repo.index.read()
            try:
                self._repo.index.remove(path)
            except (KeyError, OSError):
                raise StagingError(f"File not tracked: {path}")
            self._repo.index.write()
            if add_to_gitignore:
                gitignore = os.path.join(self._repo.workdir, ".gitignore")
                with open(gitignore, "a") as f:
                    f.write(f"\n{path}\n")
            logger.debug("Untracked {}", path)

    def checkout_file_at_commit(self, path: str, commit_oid: str) -> None:
        """Restore a file from a specific commit to workdir + index."""
        with self._lock:
            commit = self._repo.get(commit_oid)
            if commit is None:
                raise StagingError(f"Commit not found: {commit_oid}")
            tree = commit.peel(pygit2.Tree)
            # Walk path components manually
            parts = path.split("/")
            current = tree
            for part in parts[:-1]:
                try:
                    entry = current[part]
                except KeyError:
                    raise StagingError(f"Path not found in commit: {path}")
                current = self._repo.get(entry.id)
            try:
                blob_entry = current[parts[-1]]
            except KeyError:
                raise StagingError(f"File not found in commit: {path}")
            blob = self._repo.get(blob_entry.id)
            # Write to workdir
            full_path = os.path.join(self._repo.workdir, path)
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "wb") as f:
                f.write(blob.data)
            # Update index
            self._repo.index.read()
            self._repo.index.add(path)
            self._repo.index.write()
            logger.debug("Checked out {} from commit {}", path, commit_oid[:8])
