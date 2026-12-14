"""Show a message when an external tool fails right after it was launched."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox, QWidget

from gitmgr.core.external_launch import EARLY_CHECK_MS, LaunchedTool, early_failure


def watch_launch(
    parent: QWidget | None,
    tool: LaunchedTool | None,
    title: str = "External Tool Failed",
    delay_ms: int = EARLY_CHECK_MS,
) -> None:
    """Check *tool* after *delay_ms* without blocking; report an early error.

    Long-running GUI tools (meld, editors, terminals) are still running at
    that point and are left alone. If the tool already exited with a
    non-zero code (or a signal), a warning shows the exit code and the end
    of its error output.
    """
    if tool is None:
        return

    def _check() -> None:
        if tool.proc.poll() is None:
            return  # still running; stderr file is removed on app exit
        message = early_failure(tool)
        tool.cleanup()
        if message:
            QMessageBox.warning(parent, title, message)

    QTimer.singleShot(delay_ms, _check)
