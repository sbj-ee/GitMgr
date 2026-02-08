"""Line-by-line blame/attribution for files."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pygit2
from loguru import logger

from gitmgr.core.datatypes import BlameLineInfo


class BlameEngine:
    """Computes blame annotations for a file."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo

    def blame_file(
        self,
        path: str,
        newest_commit: str | None = None,
    ) -> list[BlameLineInfo]:
        """Get blame annotations for every line of a file.

        Args:
            path: File path relative to repo root.
            newest_commit: OID to start blaming from. Defaults to HEAD.

        Returns:
            List of BlameLineInfo, one per line.
        """
        try:
            kwargs = {}
            if newest_commit:
                kwargs["newest_commit"] = pygit2.Oid(hex=newest_commit)

            blame = self._repo.blame(path, **kwargs)

            # Read current file content to get line text
            lines = self._read_file_lines(path)

            result = []
            for line_num, line_text in enumerate(lines, start=1):
                hunk = blame.for_line(line_num)
                if hunk is None:
                    continue

                sig = hunk.final_committer
                tz = timezone(timedelta(minutes=sig.offset))
                author_date = datetime.fromtimestamp(sig.time, tz=tz)

                result.append(
                    BlameLineInfo(
                        line_number=line_num,
                        content=line_text,
                        commit_oid=str(hunk.final_commit_id),
                        author_name=hunk.final_committer.name,
                        author_date=author_date,
                        orig_path=hunk.orig_path,
                        orig_line_number=hunk.orig_start_line_number
                        + (line_num - hunk.final_start_line_number),
                    )
                )

            logger.debug("Blamed {} lines of {}", len(result), path)
            return result

        except (pygit2.GitError, KeyError) as exc:
            logger.error("Blame failed for {}: {}", path, exc)
            return []

    def _read_file_lines(self, path: str) -> list[str]:
        """Read file content from HEAD tree."""
        try:
            if self._repo.head_is_unborn:
                return []
            head_tree = self._repo.head.peel(pygit2.Tree)
            entry = head_tree[path]
            blob = self._repo.get(entry.id)
            if blob is None:
                return []
            text = blob.data.decode("utf-8", errors="replace")
            return text.splitlines()
        except (KeyError, pygit2.GitError):
            return []
