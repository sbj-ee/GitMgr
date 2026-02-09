"""Background worker for pull request operations."""

from gitmgr.core.pullrequest_ops import PullRequestEngine
from gitmgr.workers.base_worker import BaseWorker


class PullRequestWorker(BaseWorker):
    """Lists pull requests on a background thread.

    Emits finished with a list of PullRequestInfo objects.
    """

    def __init__(self, repo_path: str, state: str = "open"):
        super().__init__()
        self._repo_path = repo_path
        self._state = state

    def _execute(self):
        engine = PullRequestEngine(self._repo_path)
        return engine.list_pull_requests(state=self._state)
