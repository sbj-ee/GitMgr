"""Progress dialog for remote operations (fetch, push, pull)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)


class ProgressDialog(QDialog):
    """Modal dialog showing progress for a background operation.

    Usage::

        dialog = ProgressDialog("Fetching...", parent=self)
        worker.signals.progress.connect(dialog.update_progress)
        worker.signals.message.connect(dialog.update_message)
        worker.signals.finished.connect(dialog.on_finished)
        worker.signals.error.connect(dialog.on_error)
        dialog.cancelled.connect(worker.cancel)
        dialog.show()
    """

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(400)
        self.setModal(True)
        self.setWindowFlags(
            self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint
        )

        self._cancelled = False
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        self._message_label = QLabel("Starting...")
        layout.addWidget(self._message_label)

        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 0)  # Indeterminate by default
        layout.addWidget(self._progress_bar)

        self._detail_label = QLabel("")
        self._detail_label.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(self._detail_label)

        self._cancel_btn = QPushButton("Cancel")
        self._cancel_btn.clicked.connect(self._on_cancel)
        layout.addWidget(self._cancel_btn, alignment=Qt.AlignmentFlag.AlignRight)

    @Slot(int, int)
    def update_progress(self, current: int, total: int):
        """Update the progress bar."""
        if total > 0:
            self._progress_bar.setRange(0, total)
            self._progress_bar.setValue(current)
            self._detail_label.setText(f"{current} / {total}")

    @Slot(str)
    def update_message(self, message: str):
        """Update the message label."""
        self._message_label.setText(message)

    @Slot(object)
    def on_finished(self, result):
        """Handle operation completion."""
        self._cancel_btn.setText("Close")
        self._cancel_btn.clicked.disconnect(self._on_cancel)
        self._cancel_btn.clicked.connect(self.accept)
        self._progress_bar.setRange(0, 1)
        self._progress_bar.setValue(1)
        self._message_label.setText("Done")

    @Slot(str, str)
    def on_error(self, message: str, traceback: str):
        """Handle operation error."""
        self._cancel_btn.setText("Close")
        self._cancel_btn.clicked.disconnect(self._on_cancel)
        self._cancel_btn.clicked.connect(self.reject)
        self._progress_bar.setRange(0, 1)
        self._progress_bar.setValue(0)
        self._message_label.setText(f"Error: {message}")
        self._message_label.setStyleSheet("color: red;")

    def _on_cancel(self):
        """Cancel the operation."""
        self._cancelled = True
        self._message_label.setText("Cancelling...")
        self._cancel_btn.setEnabled(False)
        self.reject()
