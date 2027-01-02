"""Session undo stack for reversible Git operations.

Tower-style undo records repository state before mutating operations and
restores it on demand (typically bound to Ctrl+Z).
"""

from __future__ import annotations

from gitmgr.core import subprocess_env
from dataclasses import dataclass
from enum import Enum

import pygit2
from loguru import logger

from gitmgr.core.exceptions import UndoError
from gitmgr.core.git_cli import reset_merge, run_git
from gitmgr.core.pygit2_compat import REPOSITORY_STATE_NONE
from gitmgr.core.snapshot_ops import SnapshotEngine


class UndoKind(str, Enum):
    """Types of undo actions."""

    HEAD_SOFT = "head_soft"
    HEAD_MIXED = "head_mixed"
    HEAD_HARD = "head_hard"
    HEAD_KEEP = "head_keep"  # also restores files, but never local edits
    BRANCH_DELETE = "branch_delete"
    TAG_DELETE = "tag_delete"
    STASH_DROP = "stash_drop"
    SNAPSHOT = "snapshot"


@dataclass
class UndoEntry:
    """A single reversible operation."""

    description: str
    kind: UndoKind
    head_oid: str = ""
    branch_name: str = ""
    target_oid: str = ""
    tag_name: str = ""
    tag_message: str = ""
    tag_annotated: bool = False
    stash_commit_oid: str = ""
    stash_message: str = ""
    snapshot_ref: str = ""


class UndoStack:
    """Per-repository-session undo history."""

    MAX_SIZE = 50

    def __init__(self) -> None:
        self._entries: list[UndoEntry] = []

    def clear(self) -> None:
        self._entries.clear()

    def can_undo(self) -> bool:
        return bool(self._entries)

    def peek(self) -> UndoEntry | None:
        return self._entries[-1] if self._entries else None

    def record(self, entry: UndoEntry) -> None:
        self._entries.append(entry)
        if len(self._entries) > self.MAX_SIZE:
            self._entries.pop(0)

    def pop(self) -> UndoEntry:
        if not self._entries:
            raise UndoError("Nothing to undo")
        return self._entries.pop()


def current_branch_name(repo: pygit2.Repository) -> str:
    """Return the short branch name, or empty if detached/unborn."""
    if repo.head_is_unborn or repo.head_is_detached:
        return ""
    try:
        return repo.head.name.removeprefix("refs/heads/")
    except (AttributeError, pygit2.GitError):
        return ""


class UndoEngine:
    """Build and apply undo entries."""

    @staticmethod
    def record_head(
        repo: pygit2.Repository,
        description: str,
        *,
        reset_mode: str = "mixed",
    ) -> UndoEntry:
        if repo.head_is_unborn:
            raise UndoError("Cannot record undo point: HEAD is unborn")

        kind = {
            "soft": UndoKind.HEAD_SOFT,
            "mixed": UndoKind.HEAD_MIXED,
            "hard": UndoKind.HEAD_HARD,
            "keep": UndoKind.HEAD_KEEP,
        }.get(reset_mode, UndoKind.HEAD_MIXED)

        return UndoEntry(
            description=description,
            kind=kind,
            head_oid=str(repo.head.target),
            branch_name=current_branch_name(repo),
        )

    @staticmethod
    def record_branch_delete(
        repo: pygit2.Repository, branch_name: str
    ) -> UndoEntry:
        try:
            branch = repo.branches[branch_name]
            target_oid = str(branch.peel(pygit2.Commit).id)
        except KeyError as exc:
            raise UndoError(f"Branch not found: {branch_name}") from exc

        return UndoEntry(
            description=f"Delete branch '{branch_name}'",
            kind=UndoKind.BRANCH_DELETE,
            branch_name=branch_name,
            target_oid=target_oid,
        )

    @staticmethod
    def record_tag_delete(repo: pygit2.Repository, tag_name: str) -> UndoEntry:
        ref_name = f"refs/tags/{tag_name}"
        try:
            ref = repo.references[ref_name]
        except KeyError as exc:
            raise UndoError(f"Tag not found: {tag_name}") from exc

        try:
            peeled = ref.peel(pygit2.Tag)
            if isinstance(peeled, pygit2.Tag):
                return UndoEntry(
                    description=f"Delete tag '{tag_name}'",
                    kind=UndoKind.TAG_DELETE,
                    tag_name=tag_name,
                    target_oid=str(peeled.target_id),
                    tag_message=peeled.message,
                    tag_annotated=True,
                )
        except pygit2.GitError:
            pass

        return UndoEntry(
            description=f"Delete tag '{tag_name}'",
            kind=UndoKind.TAG_DELETE,
            tag_name=tag_name,
            target_oid=str(ref.target),
            tag_annotated=False,
        )

    @staticmethod
    def record_stash_drop(
        stash_commit_oid: str, index: int, message: str = ""
    ) -> UndoEntry:
        return UndoEntry(
            description=f"Drop stash@{{{index}}}",
            kind=UndoKind.STASH_DROP,
            stash_commit_oid=stash_commit_oid,
            stash_message=message or f"stash@{{{index}}}",
        )

    @staticmethod
    def record_snapshot(
        repo: pygit2.Repository,
        operation: str,
        message: str = "",
    ) -> UndoEntry:
        snapshot = SnapshotEngine(repo).create_snapshot(operation, message)
        desc = f"{operation}: {message}" if message else operation
        head_oid = "" if repo.head_is_unborn else str(repo.head.target)
        return UndoEntry(
            description=desc,
            kind=UndoKind.SNAPSHOT,
            snapshot_ref=snapshot.ref_name,
            head_oid=head_oid,
        )

    @staticmethod
    def apply_undo(repo: pygit2.Repository, stack: UndoStack) -> str:
        """Pop and apply the most recent undo entry."""
        entry = stack.pop()
        try:
            UndoEngine._apply_entry(repo, entry)
        except Exception as exc:
            stack.record(entry)
            raise UndoError(f"Undo failed: {exc}") from exc

        logger.info("Undid: {}", entry.description)
        return f"Undid: {entry.description}"

    @staticmethod
    def _apply_entry(repo: pygit2.Repository, entry: UndoEntry) -> None:
        if entry.kind in (
            UndoKind.HEAD_SOFT,
            UndoKind.HEAD_MIXED,
            UndoKind.HEAD_HARD,
            UndoKind.HEAD_KEEP,
        ):
            UndoEngine._undo_head(repo, entry)
        elif entry.kind == UndoKind.BRANCH_DELETE:
            commit = repo.get(pygit2.Oid(hex=entry.target_oid))
            if commit is None:
                raise UndoError(f"Commit not found: {entry.target_oid}")
            repo.branches.create(entry.branch_name, commit)
        elif entry.kind == UndoKind.TAG_DELETE:
            UndoEngine._undo_tag_delete(repo, entry)
        elif entry.kind == UndoKind.STASH_DROP:
            UndoEngine._undo_stash_drop(repo, entry)
        elif entry.kind == UndoKind.SNAPSHOT:
            UndoEngine._undo_snapshot(repo, entry)
        else:
            raise UndoError(f"Unknown undo kind: {entry.kind}")

    @staticmethod
    def _undo_head(repo: pygit2.Repository, entry: UndoEntry) -> None:
        if not entry.head_oid:
            raise UndoError("Missing HEAD OID for undo")

        oid = pygit2.Oid(hex=entry.head_oid)
        if entry.kind == UndoKind.HEAD_KEEP:
            if repo.state() != REPOSITORY_STATE_NONE:
                reset_merge(repo)  # --keep refuses while a merge is open
            run_git(repo, ["reset", "--keep", str(oid)])
            repo.index.read()
            return
        reset_type = {
            UndoKind.HEAD_SOFT: pygit2.GIT_RESET_SOFT,
            UndoKind.HEAD_MIXED: pygit2.GIT_RESET_MIXED,
            UndoKind.HEAD_HARD: pygit2.GIT_RESET_HARD,
        }[entry.kind]
        repo.reset(oid, reset_type)
        if repo.state() != REPOSITORY_STATE_NONE:
            repo.state_cleanup()

    @staticmethod
    def _undo_tag_delete(repo: pygit2.Repository, entry: UndoEntry) -> None:
        from gitmgr.core.tag_ops import TagEngine

        engine = TagEngine(repo)
        if entry.tag_annotated:
            engine.create_annotated(
                entry.tag_name, entry.tag_message, entry.target_oid
            )
        else:
            engine.create_lightweight(entry.tag_name, entry.target_oid)

    @staticmethod
    def _undo_stash_drop(repo: pygit2.Repository, entry: UndoEntry) -> None:
        repo_path = repo.path if repo.is_bare else repo.workdir
        cmd = [
            "git",
            "-C",
            repo_path,
            "stash",
            "store",
            "-m",
            entry.stash_message,
            entry.stash_commit_oid,
        ]
        result = subprocess_env.run(
            cmd, capture_output=True, text=True, timeout=30
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip()
            raise UndoError(detail or "git stash store failed")

    @staticmethod
    def _undo_snapshot(repo: pygit2.Repository, entry: UndoEntry) -> None:
        engine = SnapshotEngine(repo)
        engine.restore_snapshot(entry.snapshot_ref)
        if entry.head_oid:
            current = "" if repo.head_is_unborn else str(repo.head.target)
            if current != entry.head_oid:
                repo.reset(
                    pygit2.Oid(hex=entry.head_oid),
                    pygit2.GIT_RESET_MIXED,
                )
        if repo.state() != REPOSITORY_STATE_NONE:
            repo.state_cleanup()
        try:
            engine.delete_snapshot(entry.snapshot_ref)
        except Exception:
            pass
