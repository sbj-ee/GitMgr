"""Background worker for computing file diffs."""

from typing import Optional

import pygit2

from gitmgr.core.datatypes import DiffFileInfo
from gitmgr.core.diff_engine import DiffEngine
from gitmgr.workers.base_worker import BaseWorker


class DiffWorker(BaseWorker):
    """Computes a diff for a single file on a background thread.

    Emits finished with:
        {"diff": DiffFileInfo | None, "path": str, "is_staged": bool}
    """

    def __init__(
        self,
        repo_path: str,
        file_path: str,
        is_staged: bool = False,
        ignore_whitespace: bool = False,
        context_lines: int = 3,
    ):
        super().__init__()
        self._repo_path = repo_path
        self._file_path = file_path
        self._is_staged = is_staged
        self._ignore_whitespace = ignore_whitespace
        self._context_lines = context_lines

    def _execute(self):
        repo = pygit2.Repository(self._repo_path)
        engine = DiffEngine(repo)

        if self._is_staged:
            diff = engine.diff_file_staged(
                self._file_path,
                ignore_whitespace=self._ignore_whitespace,
                context_lines=self._context_lines,
            )
        else:
            diff = engine.diff_file_workdir(
                self._file_path,
                ignore_whitespace=self._ignore_whitespace,
                context_lines=self._context_lines,
            )

        return {
            "diff": diff,
            "path": self._file_path,
            "is_staged": self._is_staged,
        }
