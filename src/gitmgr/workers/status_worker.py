"""Background worker for refreshing file status."""

from gitmgr.core.datatypes import FileEntry
from gitmgr.core.repository import GitRepository
from gitmgr.workers.base_worker import BaseWorker


class StatusWorker(BaseWorker):
    """Fetches file status on a background thread.

    Emits finished with a dict:
        {"staged": list[FileEntry], "unstaged": list[FileEntry]}
    """

    def __init__(self, repo_path: str):
        super().__init__()
        self._repo_path = repo_path

    def _execute(self):
        repo = GitRepository(self._repo_path)
        return {
            "staged": repo.get_staged_files(),
            "unstaged": repo.get_unstaged_files(),
        }
