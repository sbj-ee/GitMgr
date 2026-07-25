"""Background workers for pull request operations."""

from gitmgr.core.pullrequest_ops import PullRequestEngine
from gitmgr.workers.base_worker import BaseWorker


class PullRequestWorker(BaseWorker):
    """Lists pull requests on a background thread."""

    def __init__(self, repo_path: str, state: str = "open"):
        super().__init__()
        self._repo_path = repo_path
        self._state = state

    def _execute(self):
        engine = PullRequestEngine(self._repo_path)
        return engine.list_pull_requests(state=self._state)


class PullRequestDetailWorker(BaseWorker):
    """Loads full PR details on a background thread."""

    def __init__(self, repo_path: str, number: int):
        super().__init__()
        self._repo_path = repo_path
        self._number = number

    def _execute(self):
        engine = PullRequestEngine(self._repo_path)
        return engine.view_pull_request(self._number)


class PullRequestActionWorker(BaseWorker):
    """Runs a single PR action (merge, close, comment, review) in background."""

    def __init__(
        self,
        repo_path: str,
        action: str,
        number: int,
        *,
        merge_method: str = "merge",
        delete_branch: bool = False,
        body: str = "",
        review_event: str = "comment",
    ):
        super().__init__()
        self._repo_path = repo_path
        self._action = action
        self._number = number
        self._merge_method = merge_method
        self._delete_branch = delete_branch
        self._body = body
        self._review_event = review_event

    def _execute(self):
        engine = PullRequestEngine(self._repo_path)
        if self._action == "merge":
            engine.merge_pull_request(
                self._number,
                merge_method=self._merge_method,
                delete_branch=self._delete_branch,
            )
        elif self._action == "close":
            engine.close_pull_request(self._number)
        elif self._action == "reopen":
            engine.reopen_pull_request(self._number)
        elif self._action == "comment":
            engine.comment_on_pull_request(self._number, self._body)
        elif self._action == "review":
            engine.review_pull_request(
                self._number, self._review_event, self._body
            )
        else:
            raise ValueError(f"Unknown PR action: {self._action}")
        return self._number
