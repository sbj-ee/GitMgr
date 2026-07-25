"""Background worker for loading commit history."""

import pygit2

from gitmgr.constants import COMMIT_BATCH_SIZE
from gitmgr.core.log_walker import LogWalker
from gitmgr.workers.base_worker import BaseWorker


class LogWorker(BaseWorker):
    """Loads commit history on a background thread.

    Emits finished with:
        {"commits": list[CommitInfo], "has_more": bool, "ref_map": dict}
    """

    def __init__(
        self,
        repo_path: str,
        max_count: int | None = None,
        after_oid: str | None = None,
        file_filter: str | None = None,
    ):
        super().__init__()
        self._repo_path = repo_path
        self._max_count = max_count or COMMIT_BATCH_SIZE
        self._after_oid = after_oid
        self._file_filter = file_filter

    def _execute(self):
        repo = pygit2.Repository(self._repo_path)
        walker = LogWalker(repo)

        if self._file_filter:
            commits = walker.file_history(
                self._file_filter, max_count=self._max_count,
            )
        elif self._after_oid:
            commits = walker.walk_after(
                self._after_oid, max_count=self._max_count,
            )
        else:
            commits = walker.walk(max_count=self._max_count)
        has_more = len(commits) >= self._max_count

        from gitmgr.core.repository import GitRepository
        git_repo = GitRepository(self._repo_path)
        ref_map = git_repo.build_ref_map()

        return {
            "commits": commits,
            "has_more": has_more,
            "ref_map": ref_map,
        }
