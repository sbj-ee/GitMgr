"""Inline progress widget for the status bar (non-modal)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QWidget,
)


class StatusBarProgress(QWidget):
    """Compact inline progress indicator for the status bar.

    Replaces modal ProgressDialog for fetch/pull/push operations.
    Shows a message label, progress bar, and cancel button.
    Auto-hides 2 seconds after completion.
    """

    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._worker = None
        self._setup_ui()
        self.hide()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._message_label = QLabel("")
        self._message_label.setMaximumWidth(200)
        self._message_label.setStyleSheet("font-size: 11px;")
        layout.addWidget(self._message_label)

        self._progress_bar = QProgressBar()
        self._progress_bar.setFixedWidth(120)
        self._progress_bar.setFixedHeight(16)
        self._progress_bar.setRange(0, 0)  # Indeterminate
        self._progress_bar.setTextVisible(False)
        layout.addWidget(self._progress_bar)

        self._cancel_btn = QPushButton("Cancel")
        self._cancel_btn.setFixedHeight(18)
        self._cancel_btn.setStyleSheet("font-size: 10px; padding: 0 6px;")
        self._cancel_btn.clicked.connect(self._on_cancel)
        layout.addWidget(self._cancel_btn)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def start(self, label: str):
        """Begin showing progress for an operation."""
        self._hide_timer.stop()
        self._message_label.setText(label)
        self._message_label.setStyleSheet("font-size: 11px;")
        self._progress_bar.setRange(0, 0)  # Indeterminate
        self._cancel_btn.setEnabled(True)
        self._cancel_btn.setText("Cancel")
        self.show()

    @Slot(int, int)
    def update_progress(self, current: int, total: int):
        """Update the progress bar."""
        if total > 0:
            self._progress_bar.setRange(0, total)
            self._progress_bar.setValue(current)

    @Slot(str)
    def update_message(self, message: str):
        """Update the message label."""
        self._message_label.setText(message)

    @Slot(object)
    def on_finished(self, result):
        """Handle operation completion — auto-hide after delay."""
        self._message_label.setText("Done")
        self._message_label.setStyleSheet("font-size: 11px;")
        self._progress_bar.setRange(0, 1)
        self._progress_bar.setValue(1)
        self._cancel_btn.setEnabled(False)
        self._hide_timer.start(2000)

    def stop(self):
        """Mark the current operation complete (alias for on_finished)."""
        self.on_finished(None)

    @Slot(str, str)
    def on_error(self, message: str, traceback_str: str):
        """Handle operation error — show briefly then hide."""
        self._message_label.setText(f"Error: {message}")
        self._message_label.setStyleSheet("font-size: 11px; color: red;")
        self._progress_bar.setRange(0, 1)
        self._progress_bar.setValue(0)
        self._cancel_btn.setEnabled(False)
        self._hide_timer.start(5000)

    def _on_cancel(self):
        """Cancel the current operation."""
        self._message_label.setText("Cancelling...")
        self._cancel_btn.setEnabled(False)
        self.cancelled.emit()
