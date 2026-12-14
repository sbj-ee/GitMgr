"""Background worker for computing the file diffs of one commit."""

from __future__ import annotations

import pygit2

from gitmgr.core.diff_engine import DiffEngine
from gitmgr.utils.settings import SettingsManager
from gitmgr.workers.base_worker import BaseWorker


class CommitDiffWorker(BaseWorker):
    """Computes all file diffs introduced by a commit, off the UI thread.

    Emits finished with:
        {"oid": str, "diffs": list[DiffFileInfo]}
    """

    def __init__(
        self,
        repo_path: str,
        oid: str,
        ignore_whitespace: bool = False,
        context_lines: int = 3,
    ):
        super().__init__()
        self._repo_path = repo_path
        self._oid = oid
        self._ignore_whitespace = ignore_whitespace
        self._context_lines = context_lines

    @property
    def oid(self) -> str:
        return self._oid

    def _execute(self):
        repo = pygit2.Repository(self._repo_path)
        settings = SettingsManager()
        engine = DiffEngine(
            repo,
            diff_algorithm=settings.diff_algorithm,
            max_file_bytes=settings.max_diff_file_size_kb * 1024,
        )
        diffs = engine.diff_commit(
            self._oid,
            context_lines=self._context_lines,
            ignore_whitespace=self._ignore_whitespace,
        )
        return {"oid": self._oid, "diffs": diffs}
