"""Background worker for push operations."""

import pygit2

from gitmgr.core.remote_ops import RemoteEngine
from gitmgr.workers.base_worker import BaseWorker


class PushWorker(BaseWorker):
    """Pushes to a remote on a background thread.

    Emits finished with a dict of push results.
    Emits message(str) for status updates.
    """

    def __init__(
        self,
        repo_path: str,
        remote_name: str = "origin",
        force: bool = False,
    ):
        super().__init__()
        self._repo_path = repo_path
        self._remote_name = remote_name
        self._force = force

    def _execute(self):
        repo = pygit2.Repository(self._repo_path)
        engine = RemoteEngine(repo)
        return engine.push(
            remote_name=self._remote_name,
            force=self._force,
            progress_cb=self._on_progress,
            message_cb=self._on_message,
        )

    def _on_progress(self, current, total, bytes_transferred):
        if not self._cancelled and total > 0:
            self.signals.progress.emit(current, total)

    def _on_message(self, msg):
        if not self._cancelled:
            self.signals.message.emit(msg)
