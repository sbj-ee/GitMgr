"""Background workers for commits and merges."""

from typing import Callable

import pygit2
from PySide6.QtCore import QObject, Slot

from gitmgr.core.commit_ops import CommitEngine
from gitmgr.core.merge_ops import MergeEngine
from gitmgr.workers.base_worker import BaseWorker


class CommitWorker(BaseWorker):
    """Creates or amends a commit; hooks and GPG can take a while.

    Emits finished with the new commit's OID (str).
    """

    def __init__(self, repo_path: str, message: str, amend: bool = False,
                 gpg_sign: bool = False, gpg_key_id: str = ""):
        super().__init__()
        self._repo_path = repo_path
        self._message = message
        self._amend = amend
        self._gpg_sign = gpg_sign
        self._gpg_key_id = gpg_key_id

    def _execute(self):
        engine = CommitEngine(pygit2.Repository(self._repo_path))
        commit = engine.amend_commit if self._amend else engine.create_commit
        return commit(
            message=self._message,
            gpg_sign=self._gpg_sign,
            gpg_key_id=self._gpg_key_id,
        )


class MergeWorker(BaseWorker):
    """Merges a branch into HEAD. Emits finished with merge_branch()'s dict."""

    def __init__(self, repo_path: str, branch_name: str):
        super().__init__()
        self._repo_path = repo_path
        self._branch_name = branch_name

    def _execute(self):
        engine = MergeEngine(pygit2.Repository(self._repo_path))
        return engine.merge_branch(self._branch_name)


class WorkerRelay(QObject):
    """Runs plain callbacks on the thread that created it (the UI thread)."""

    def __init__(self, done: Callable, failed: Callable, parent: QObject):
        super().__init__(parent)
        self._done = done
        self._failed = failed

    @Slot(object)
    def on_finished(self, result):
        self.deleteLater()
        self._done(result)

    @Slot(str, str)
    def on_error(self, message: str, traceback_str: str):
        self.deleteLater()
        self._failed(message, traceback_str)
