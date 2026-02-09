"""Background worker for loading commit history."""

import pygit2

from gitmgr.core.log_walker import LogWalker
from gitmgr.workers.base_worker import BaseWorker


class LogWorker(BaseWorker):
    """Loads commit history on a background thread.

    Emits finished with:
        {"commits": list[CommitInfo], "has_more": bool}
    """

    def __init__(
        self,
        repo_path: str,
        max_count: int = 500,
        skip: int = 0,
        file_filter: str | None = None,
    ):
        super().__init__()
        self._repo_path = repo_path
        self._max_count = max_count
        self._skip = skip
        self._file_filter = file_filter

    def _execute(self):
        repo = pygit2.Repository(self._repo_path)
        walker = LogWalker(repo)

        if self._file_filter:
            commits = walker.file_history(
                self._file_filter, max_count=self._max_count,
            )
        else:
            commits = walker.walk(
                max_count=self._max_count,
                skip=self._skip,
            )
        has_more = len(commits) >= self._max_count

        # Build ref map for label display on the graph
        from gitmgr.core.repository import GitRepository
        git_repo = GitRepository(self._repo_path)
        ref_map = git_repo.build_ref_map()

        return {
            "commits": commits,
            "has_more": has_more,
            "ref_map": ref_map,
        }
