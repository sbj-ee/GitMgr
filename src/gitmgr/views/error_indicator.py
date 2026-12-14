"""Persistent error indicator for the status bar.

Background worker failures used to appear only as a 5-second status bar
message, which is easy to miss. This indicator stays visible until the
user opens it, and shows the full message (plus technical details) on
click.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QMessageBox, QPushButton, QWidget

_MAX_LABEL_CHARS = 60
_MAX_KEPT = 20


@dataclass
class ErrorRecord:
    """One reported error."""

    message: str
    details: str
    when: datetime


class ErrorIndicator(QPushButton):
    """Flat status bar button that lists unread errors.

    Hidden while there are no unread errors. Clicking it shows the
    errors in a dialog (most recent first) and clears them.
    """

    dismissed = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._errors: list[ErrorRecord] = []
        self.setFlat(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self.show_details)
        self.hide()

    # ── Public API ───────────────────────────────────────────────────

    @property
    def errors(self) -> list[ErrorRecord]:
        return list(self._errors)

    def add_error(self, message: str, details: str = "") -> None:
        """Record an error and make the indicator visible."""
        message = (message or "Unknown error").strip()
        self._errors.append(ErrorRecord(message, details or "", datetime.now()))
        del self._errors[:-_MAX_KEPT]
        self._refresh()

    def clear(self) -> None:
        """Forget all errors and hide the indicator."""
        self._errors.clear()
        self._refresh()
        self.dismissed.emit()

    def show_details(self) -> None:
        """Show the recorded errors in a dialog, then clear them."""
        if not self._errors:
            return
        latest = self._errors[-1]
        box = QMessageBox(self.window())
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Error")
        if len(self._errors) == 1:
            box.setText(latest.message)
        else:
            box.setText(
                f"{len(self._errors)} operations failed. Most recent:\n\n"
                f"{latest.message}"
            )
        details = self._format_details()
        if details:
            box.setDetailedText(details)
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.exec()
        self.clear()

    # ── Internals ────────────────────────────────────────────────────

    def _format_details(self) -> str:
        parts = []
        for rec in reversed(self._errors):
            stamp = rec.when.strftime("%H:%M:%S")
            block = f"[{stamp}] {rec.message}"
            if rec.details.strip():
                block += f"\n{rec.details.rstrip()}"
            parts.append(block)
        return "\n\n".join(parts)

    def _refresh(self) -> None:
        if not self._errors:
            self.hide()
            return
        count = len(self._errors)
        latest = self._errors[-1].message.splitlines()[0]
        if count == 1:
            text = latest
            if len(text) > _MAX_LABEL_CHARS:
                text = text[: _MAX_LABEL_CHARS - 1] + "…"
        else:
            text = f"{count} errors"
        self.setText(f"⚠ {text}")
        self.setToolTip(
            f"{self._errors[-1].message}\n\nClick for details"
        )
        # Fixed red in both themes: it sits on the status bar, and white
        # text on #cb2431 keeps readable contrast.
        self.setStyleSheet(
            "QPushButton { background-color: #cb2431; color: white;"
            " border: none; border-radius: 3px; padding: 1px 8px;"
            " font-weight: bold; }"
            "QPushButton:hover { background-color: #a91d29; }"
        )
        self.show()
