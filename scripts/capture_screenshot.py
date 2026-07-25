"""Capture a README screenshot of the main window."""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUTPUT = os.path.join(ROOT, "docs", "screenshots", "main-window.png")
DEFAULT_REPO = os.path.join(
    os.path.expanduser("~"),
    "GITHUB/sbj-ee/PUBLIC/pandas",
)


def main() -> int:
    repo_path = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_REPO)

    app = QApplication(["gitmgr-screenshot"])
    app.setApplicationName("GitMgr")

    from gitmgr.utils.theme import apply_theme, current_theme

    apply_theme(current_theme())

    from gitmgr.views.main_window import MainWindow

    window = MainWindow()
    window.resize(1280, 800)
    window.show()

    if os.path.isdir(os.path.join(repo_path, ".git")):
        window.open_repository(repo_path)

    def capture() -> None:
        os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
        if not window.grab().save(OUTPUT):
            raise RuntimeError(f"Failed to save screenshot to {OUTPUT}")
        print(OUTPUT)
        app.quit()

    QTimer.singleShot(2500, capture)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
