"""Base worker class for background Git operations.

All heavy git operations run on QThreadPool via these workers.
Results are communicated back to the main thread via Qt signals.
"""

import traceback

from loguru import logger
from PySide6.QtCore import QObject, QRunnable, Signal, Slot


class WorkerSignals(QObject):
    """Signals emitted by background workers.

    Must be on a QObject subclass because QRunnable is not a QObject.
    """

    finished = Signal(object)
    error = Signal(str, str)  # error message, traceback
    progress = Signal(int, int)  # current, total
    message = Signal(str)


class BaseWorker(QRunnable):
    """Base class for all background git operations.

    Subclasses override _execute() to perform their work.

    Usage::

        worker = SomeWorker(repo_path, ...)
        worker.signals.finished.connect(on_done)
        worker.signals.error.connect(on_error)
        QThreadPool.globalInstance().start(worker)
    """

    def __init__(self):
        super().__init__()
        self.signals = WorkerSignals()
        self.setAutoDelete(True)
        self._cancelled = False

    def cancel(self):
        """Request cancellation. Subclasses should check self._cancelled."""
        self._cancelled = True

    @Slot()
    def run(self):
        """Execute the worker's task on a background thread."""
        try:
            result = self._execute()
            if not self._cancelled:
                self.signals.finished.emit(result)
        except Exception as exc:
            tb = traceback.format_exc()
            logger.error("Worker error: {}\n{}", exc, tb)
            self.signals.error.emit(str(exc), tb)

    def _execute(self):
        """Override in subclasses to perform the actual work.

        Returns:
            The result to be emitted via signals.finished.
        """
        raise NotImplementedError
