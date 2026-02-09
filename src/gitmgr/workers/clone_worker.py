"""Background worker for clone operations."""

from gitmgr.core.remote_ops import clone_repository
from gitmgr.workers.base_worker import BaseWorker


class CloneWorker(BaseWorker):
    """Clones a remote repository on a background thread.

    Emits finished with the cloned repository path (str).
    Emits message(str) for status updates.
    """

    def __init__(
        self,
        url: str,
        path: str,
        username: str | None = None,
        password: str | None = None,
        preferred_ssh_key: str | None = None,
    ):
        super().__init__()
        self._url = url
        self._path = path
        self._username = username
        self._password = password
        self._preferred_ssh_key = preferred_ssh_key

    def _execute(self):
        return clone_repository(
            url=self._url,
            path=self._path,
            progress_cb=self._on_progress,
            message_cb=self._on_message,
            username=self._username,
            password=self._password,
            preferred_ssh_key=self._preferred_ssh_key,
        )

    def _on_progress(self, current, total, bytes_transferred):
        if not self._cancelled and total > 0:
            self.signals.progress.emit(current, total)

    def _on_message(self, msg):
        if not self._cancelled:
            self.signals.message.emit(msg)
