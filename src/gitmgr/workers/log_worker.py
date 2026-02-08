"""Background worker for loading commit history."""

import pygit2

from gitmgr.core.log_walker import LogWalker
from gitmgr.workers.base_worker import BaseWorker


class LogWorker(BaseWorker):
    """Loads commit history on a background thread.

    Emits finished with:
        {"commits": list[CommitInfo], "has_more": bool}
    """

    def __init__(self, repo_path: str, max_count: int = 500, skip: int = 0):
        super().__init__()
        self._repo_path = repo_path
        self._max_count = max_count
        self._skip = skip

    def _execute(self):
        repo = pygit2.Repository(self._repo_path)
        walker = LogWalker(repo)

        commits = walker.walk(
            max_count=self._max_count,
            skip=self._skip,
        )
        has_more = len(commits) >= self._max_count

        return {
            "commits": commits,
            "has_more": has_more,
        }
