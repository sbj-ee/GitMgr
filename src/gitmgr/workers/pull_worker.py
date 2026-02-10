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
        rebase: bool | None = None,
        preferred_ssh_key: str | None = None,
    ):
        super().__init__()
        self._repo_path = repo_path
        self._remote_name = remote_name
        self._username = username
        self._password = password
        self._rebase = rebase
        self._preferred_ssh_key = preferred_ssh_key

    def _execute(self):
        repo = pygit2.Repository(self._repo_path)
        engine = RemoteEngine(repo)

        # Determine rebase flag from settings if not explicitly set
        rebase = self._rebase
        if rebase is None:
            from gitmgr.utils.settings import SettingsManager
            strategy = SettingsManager().pull_strategy
            rebase = strategy == "rebase"

        return engine.pull(
            remote_name=self._remote_name,
            progress_cb=self._on_progress,
            message_cb=self._on_message,
            username=self._username,
            password=self._password,
            rebase=rebase,
            preferred_ssh_key=self._preferred_ssh_key,
        )

    def _on_progress(self, received, total, bytes_transferred):
        if not self._cancelled and total > 0:
            self.signals.progress.emit(received, total)

    def _on_message(self, msg):
        if not self._cancelled:
            self.signals.message.emit(msg)
