"""Background worker for pull operations."""

import pygit2

from gitmgr.core.remote_ops import RemoteEngine
from gitmgr.workers.base_worker import BaseWorker


class PullWorker(BaseWorker):
    """Pulls from a remote on a background thread (fetch + merge).

    Emits finished with a dict of pull results.
    Emits progress(received, total) during transfer.
    Emits message(str) for status updates.
    """

    def __init__(
        self,
        repo_path: str,
        remote_name: str = "origin",
        username: str | None = None,
        password: str | None = None,
        rebase: bool = False,
    ):
        super().__init__()
        self._repo_path = repo_path
        self._remote_name = remote_name
        self._username = username
        self._password = password
        self._rebase = rebase

    def _execute(self):
        repo = pygit2.Repository(self._repo_path)
        engine = RemoteEngine(repo)
        return engine.pull(
            remote_name=self._remote_name,
            progress_cb=self._on_progress,
            message_cb=self._on_message,
            username=self._username,
            password=self._password,
            rebase=self._rebase,
        )

    def _on_progress(self, received, total, bytes_transferred):
        if not self._cancelled and total > 0:
            self.signals.progress.emit(received, total)

    def _on_message(self, msg):
        if not self._cancelled:
            self.signals.message.emit(msg)
