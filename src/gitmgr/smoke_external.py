"""Hidden verification mode: --smoke-external-diff REPO.

Drives the real External Diff action (MainWindow._open_external_diff) with
the diff tool saved in settings, then reports any warning dialog the app
shows, so a frozen bundle can be checked headless. Run with
QT_QPA_PLATFORM=offscreen and an isolated HOME/XDG_CONFIG_HOME.
"""

from __future__ import annotations

import os

import pygit2
import sys
import time
import traceback

from loguru import logger


def run_smoke_external_diff(app, mgr, repo_arg: str) -> int:
    from PySide6.QtCore import QThreadPool
    from PySide6.QtWidgets import QApplication, QMessageBox

    from gitmgr.core.diff_engine import DiffEngine
    from gitmgr.utils.settings import SettingsManager

    dialogs: list[str] = []
    errors: list[str] = []

    def _hook(exc_type, exc, tb):
        errors.append("".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = _hook

    def _fake_warning(parent, title, text, *args, **kwargs):
        dialogs.append(f"{title}: {text}")
        print(f"DIALOG [{title}] {text}", flush=True)
        return QMessageBox.StandardButton.Ok

    QMessageBox.warning = staticmethod(_fake_warning)

    try:
        repo_path = os.path.abspath(repo_arg)
        window = mgr.create_window()
        window.show()
        app.processEvents()
        window.open_repository(repo_path)
        app.processEvents()
        QThreadPool.globalInstance().waitForDone(10000)
        app.processEvents()

        tool = SettingsManager().external_diff_tool
        print(f"configured diff tool: {tool!r}", flush=True)

        diffs = DiffEngine(pygit2.Repository(repo_path)).diff_workdir()
        if not diffs:
            raise RuntimeError("no working-tree changes to diff")
        diff = diffs[0]
        print(f"diff file: {diff.new_path or diff.old_path}", flush=True)
        window._open_external_diff(diff, staged=False)

        # Let the tool run and the delayed launch check (1.5 s) fire.
        deadline = time.time() + 4.0
        while time.time() < deadline:
            app.processEvents()
            time.sleep(0.05)
    except Exception:
        traceback.print_exc()
        print("SMOKE EXTERNAL DIFF FAILED", file=sys.stderr)
        return 1

    print(f"dialogs shown: {len(dialogs)}", flush=True)
    if errors:
        print("SMOKE EXTERNAL DIFF FAILED: exception in Qt slot", file=sys.stderr)
        return 1
    print("SMOKE EXTERNAL DIFF DONE")
    return 0
