"""Background worker for computing file diffs."""

import os
from typing import Optional

import pygit2

from gitmgr.core.datatypes import DiffFileInfo, DiffHunkInfo, DiffLineInfo, FileStatus
from gitmgr.core.diff_engine import DiffEngine
from gitmgr.utils.settings import SettingsManager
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

        # Check file size against limit
        settings = SettingsManager()
        max_kb = settings.max_diff_file_size_kb
        full_path = os.path.join(repo.workdir, self._file_path)
        if os.path.isfile(full_path):
            size_kb = os.path.getsize(full_path) // 1024
            if size_kb > max_kb:
                placeholder = DiffFileInfo(
                    old_path=self._file_path,
                    new_path=self._file_path,
                    status=FileStatus.MODIFIED,
                    is_binary=True,
                    hunks=[],
                    additions=0,
                    deletions=0,
                )
                return {
                    "diff": placeholder,
                    "path": self._file_path,
                    "is_staged": self._is_staged,
                    "too_large": True,
                    "size_kb": size_kb,
                    "limit_kb": max_kb,
                }

        algo = settings.diff_algorithm
        engine = DiffEngine(
            repo, diff_algorithm=algo, max_file_bytes=max_kb * 1024,
        )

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
