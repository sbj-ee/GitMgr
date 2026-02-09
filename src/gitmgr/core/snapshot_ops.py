"""Automatic snapshot operations for undo/recovery."""

from __future__ import annotations

import datetime
import threading

import pygit2
from loguru import logger

from gitmgr.core.datatypes import SnapshotInfo
from gitmgr.core.exceptions import SnapshotError

SNAPSHOT_REF_PREFIX = "refs/snapshots/"


class SnapshotEngine:
    """Create and manage automatic snapshots before destructive operations."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def create_snapshot(self, operation: str, message: str = "") -> SnapshotInfo:
        """Create a snapshot of current HEAD + index state.

        Creates a commit from the current index and stores it as a ref.

        Args:
            operation: Name of the operation (e.g., "rebase", "reset").
            message: Optional additional message.

        Returns:
            SnapshotInfo for the created snapshot.

        Raises:
            SnapshotError: If the snapshot creation fails.
        """
        with self._lock:
            try:
                now = datetime.datetime.now()
                timestamp_str = now.strftime("%Y%m%d-%H%M%S")
                ref_name = f"{SNAPSHOT_REF_PREFIX}{timestamp_str}-{operation}"

                # Build tree from current index
                self._repo.index.read()
                tree_id = self._repo.index.write_tree()

                # Get signature from config
                try:
                    sig = self._repo.default_signature
                except Exception:
                    sig = pygit2.Signature("GitMgr", "gitmgr@local")

                # Create snapshot commit
                full_msg = f"Snapshot before {operation}"
                if message:
                    full_msg += f": {message}"

                head = self._repo.head.target
                oid = self._repo.create_commit(
                    None,  # Don't update any ref
                    sig,
                    sig,
                    full_msg,
                    tree_id,
                    [head],
                )

                # Create the snapshot ref
                self._repo.references.create(ref_name, oid, force=True)
                logger.debug("Created snapshot {} -> {}", ref_name, str(oid)[:8])

                return SnapshotInfo(
                    ref_name=ref_name,
                    timestamp=now,
                    operation=operation,
                    message=full_msg,
                    commit_oid=str(oid),
                )
            except pygit2.GitError as exc:
                raise SnapshotError(f"Failed to create snapshot: {exc}") from exc

    def list_snapshots(self) -> list[SnapshotInfo]:
        """List all snapshots, newest first.

        Returns:
            List of SnapshotInfo objects, sorted by timestamp descending.
        """
        with self._lock:
            snapshots = []

            for ref_name in self._repo.references:
                if not ref_name.startswith(SNAPSHOT_REF_PREFIX):
                    continue

                try:
                    ref = self._repo.references[ref_name]
                    commit = self._repo.get(ref.target)
                    if commit is None:
                        continue

                    # Parse timestamp and operation from ref name
                    suffix = ref_name[len(SNAPSHOT_REF_PREFIX) :]
                    parts = suffix.split("-", 3)

                    try:
                        date_str = parts[0]
                        time_str = parts[1] if len(parts) > 1 else "000000"
                        operation = parts[2] if len(parts) > 2 else "unknown"
                        ts = datetime.datetime.strptime(
                            f"{date_str}-{time_str}", "%Y%m%d-%H%M%S"
                        )
                    except (ValueError, IndexError):
                        ts = datetime.datetime.now()
                        operation = suffix

                    snapshots.append(
                        SnapshotInfo(
                            ref_name=ref_name,
                            timestamp=ts,
                            operation=operation,
                            message=commit.message,
                            commit_oid=str(commit.id),
                        )
                    )
                except (KeyError, pygit2.GitError):
                    # Skip invalid refs
                    continue

            # Sort newest first
            snapshots.sort(key=lambda s: s.timestamp, reverse=True)
            return snapshots

    def restore_snapshot(self, ref_name: str) -> None:
        """Restore working tree from a snapshot commit.

        Args:
            ref_name: The snapshot reference name.

        Raises:
            SnapshotError: If the snapshot doesn't exist or restore fails.
        """
        with self._lock:
            try:
                if ref_name not in self._repo.references:
                    raise SnapshotError(f"Snapshot not found: {ref_name}")

                ref = self._repo.references[ref_name]
                commit = self._repo.get(ref.target)

                if commit is None:
                    raise SnapshotError(
                        f"Commit not found for snapshot: {ref_name}"
                    )

                # Checkout the snapshot tree into workdir
                self._repo.checkout_tree(
                    commit.peel(pygit2.Tree),
                    strategy=pygit2.GIT_CHECKOUT_FORCE,
                )

                # Update index
                self._repo.index.read_tree(commit.peel(pygit2.Tree))
                self._repo.index.write()

                logger.debug("Restored snapshot {}", ref_name)
            except pygit2.GitError as exc:
                raise SnapshotError(f"Failed to restore snapshot: {exc}") from exc

    def delete_snapshot(self, ref_name: str) -> None:
        """Delete a snapshot reference.

        Args:
            ref_name: The snapshot reference name.

        Raises:
            SnapshotError: If the snapshot doesn't exist.
        """
        with self._lock:
            try:
                if ref_name not in self._repo.references:
                    raise SnapshotError(f"Snapshot not found: {ref_name}")

                self._repo.references.delete(ref_name)
                logger.debug("Deleted snapshot {}", ref_name)
            except pygit2.GitError as exc:
                raise SnapshotError(f"Failed to delete snapshot: {exc}") from exc

    def cleanup_old_snapshots(self, days: int = 30) -> int:
        """Delete snapshots older than N days.

        Args:
            days: Number of days. Snapshots older than this are deleted.

        Returns:
            Count of deleted snapshots.
        """
        cutoff = datetime.datetime.now() - datetime.timedelta(days=days)
        snapshots = self.list_snapshots()
        deleted = 0

        for snap in snapshots:
            if snap.timestamp < cutoff:
                try:
                    self.delete_snapshot(snap.ref_name)
                    deleted += 1
                except SnapshotError:
                    pass

        if deleted:
            logger.debug("Cleaned up {} old snapshots", deleted)

        return deleted
