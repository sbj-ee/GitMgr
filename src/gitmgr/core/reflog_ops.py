"""Reflog browsing and undo operations.

Provides access to HEAD's reflog for viewing recent history
and restoring prior states.
"""

from __future__ import annotations

import datetime
import threading
from datetime import timedelta, timezone

import pygit2
from loguru import logger

from gitmgr.core.datatypes import ReflogEntry
from gitmgr.core.exceptions import RepositoryError


class ReflogEngine:
    """Browses reflog and supports undo via reset."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo
        self._lock = threading.Lock()

    def list_entries(
        self, ref: str = "HEAD", max_count: int = 100
    ) -> list[ReflogEntry]:
        """List reflog entries for the given reference.

        Args:
            ref: Reference name (default "HEAD").
            max_count: Maximum number of entries to return.

        Returns:
            List of ReflogEntry, newest first.
        """
        try:
            reflog = self._repo.references[ref].log()
        except KeyError:
            return []

        entries = []
        for entry in reflog:
            sig = entry.committer
            tz = timezone(timedelta(minutes=sig.offset))
            dt = datetime.datetime.fromtimestamp(sig.time, tz=tz)

            entries.append(ReflogEntry(
                oid=str(entry.oid_new),
                message=entry.message,
                committer_name=sig.name,
                committer_date=dt,
            ))
            if len(entries) >= max_count:
                break

        return entries

    def undo_to(self, oid_str: str, hard: bool = False) -> None:
        """Reset HEAD to a prior reflog state.

        Args:
            oid_str: OID to reset to.
            hard: If True, reset working directory too (destructive).
                  If False, only reset HEAD (changes become unstaged).

        Raises:
            RepositoryError: If the reset fails.
        """
        with self._lock:
            try:
                oid = pygit2.Oid(hex=oid_str)
                commit = self._repo.get(oid)
                if commit is None:
                    raise RepositoryError(f"Object not found: {oid_str}")

                if hard:
                    self._repo.reset(oid, pygit2.GIT_RESET_HARD)
                    logger.info("Hard reset to {}", oid_str[:8])
                else:
                    self._repo.reset(oid, pygit2.GIT_RESET_MIXED)
                    logger.info("Mixed reset to {}", oid_str[:8])
            except pygit2.GitError as exc:
                raise RepositoryError(
                    f"Reset failed: {exc}"
                ) from exc
