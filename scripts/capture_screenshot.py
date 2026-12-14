"""Capture the README screenshot of the main window.

Examples:
    python scripts/capture_screenshot.py
    python scripts/capture_screenshot.py /path/to/repo --theme light
    python scripts/capture_screenshot.py --page working-copy
    python scripts/capture_screenshot.py --commit 28aefb2 --out shot.png

By default it opens this repository, shows History with a commit selected
(so the commit panel and its diff are visible), uses the dark theme, and
renders offscreen. It uses its own settings profile, so your theme, recent
repositories and window layout are left untouched.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_OUTPUT = os.path.join(ROOT, "docs", "screenshots", "main-window.png")
TIMEOUT_S = 20


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", nargs="?", default=ROOT,
                        help="repository to open (default: this checkout)")
    parser.add_argument("--theme", choices=["dark", "light"], default="dark")
    parser.add_argument("--page", choices=["history", "working-copy"],
                        default="history")
    parser.add_argument("--commit", default="",
                        help="commit (SHA prefix) to select on History; "
                             "default: the newest commit that changes code")
    parser.add_argument("--size", default="1600x900", help="WIDTHxHEIGHT")
    parser.add_argument("--out", default=DEFAULT_OUTPUT)
    parser.add_argument("--onscreen", action="store_true",
                        help="render with the normal platform plugin")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    repo_path = os.path.abspath(args.repo)
    if not os.path.exists(os.path.join(repo_path, ".git")):
        print(f"Not a git repository: {repo_path}", file=sys.stderr)
        return 2
    width, height = (int(v) for v in args.size.lower().split("x"))

    if not args.onscreen:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import QCoreApplication, QTimer
    from PySide6.QtWidgets import QApplication

    # Separate settings profile: nothing here touches the user's settings.
    QCoreApplication.setOrganizationName("GitMgr-screenshot")
    QCoreApplication.setApplicationName("GitMgr")
    app = QApplication(["gitmgr-screenshot"])

    from gitmgr.utils.icons import apply_app_icon
    from gitmgr.utils.theme import apply_theme

    apply_app_icon(app)
    apply_theme(args.theme)

    from gitmgr.views.main_window import MainWindow

    window = MainWindow()
    window.resize(width, height)
    window.show()
    window.open_repository(repo_path)

    deadline = time.monotonic() + TIMEOUT_S
    state = {"step": "wait-history" if args.page == "history" else "settle"}

    def pick_commit() -> str | None:
        commits = window._history_view._model.commits()
        if not commits:
            return None
        if args.commit:
            for c in commits:
                if c.oid.startswith(args.commit):
                    return c.oid
            raise SystemExit(f"Commit {args.commit} not in loaded history")
        for c in commits:  # newest non-merge commit that isn't docs-only
            if len(c.parent_oids) == 1 and "screenshot" not in c.summary.lower():
                return c.oid
        return commits[0].oid

    def capture() -> None:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        if not window.grab().save(args.out):
            raise RuntimeError(f"Failed to save screenshot to {args.out}")
        print(args.out)
        app.quit()

    def tick() -> None:
        if time.monotonic() > deadline:
            print(f"Timed out in step {state['step']!r}", file=sys.stderr)
            app.exit(1)
            return
        step = state["step"]
        if step == "wait-history":
            window._navigate_to_page(1)
            oid = pick_commit()
            if oid:
                window._history_view.select_commit_by_oid(oid)
                state["step"] = "wait-diff"
        elif step == "wait-diff":
            if window._pending_commit_oid is None and window._commit_detail.current_oid:
                state["step"] = "settle"
                QTimer.singleShot(500, capture)
                return
        elif step == "settle":
            QTimer.singleShot(1500, capture)
            return
        QTimer.singleShot(100, tick)

    QTimer.singleShot(500, tick)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
