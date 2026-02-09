"""Background worker for sync operations (pull + push)."""

import pygit2

from gitmgr.core.remote_ops import RemoteEngine
from gitmgr.workers.base_worker import BaseWorker


class SyncWorker(BaseWorker):
    """Pull then push in sequence on a background thread.

    Emits finished with a dict of sync results.
    Emits progress(current, total) during transfer.
    Emits message(str) for status updates.
    """

    def __init__(
        self,
        repo_path: str,
        remote_name: str = "origin",
        username: str | None = None,
        password: str | None = None,
        preferred_ssh_key: str | None = None,
    ):
        super().__init__()
        self._repo_path = repo_path
        self._remote_name = remote_name
        self._username = username
        self._password = password
        self._preferred_ssh_key = preferred_ssh_key

    def _execute(self):
        repo = pygit2.Repository(self._repo_path)
        engine = RemoteEngine(repo)

        self._on_message("Pulling...")
        pull_result = engine.pull(
            remote_name=self._remote_name,
            progress_cb=self._on_progress,
            message_cb=self._on_message,
            username=self._username,
            password=self._password,
            preferred_ssh_key=self._preferred_ssh_key,
        )

        if pull_result.get("merge") == "conflicts":
            return {"phase": "pull", "result": pull_result}

        self._on_message("Pushing...")
        push_result = engine.push(
            remote_name=self._remote_name,
            progress_cb=self._on_progress,
            message_cb=self._on_message,
            username=self._username,
            password=self._password,
            preferred_ssh_key=self._preferred_ssh_key,
        )

        return {"phase": "complete", "pull": pull_result, "push": push_result}

    def _on_progress(self, current, total, bytes_transferred):
        if not self._cancelled and total > 0:
            self.signals.progress.emit(current, total)

    def _on_message(self, msg):
        if not self._cancelled:
            self.signals.message.emit(msg)
