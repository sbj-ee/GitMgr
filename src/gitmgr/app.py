"""Application entry point and QApplication setup."""

import argparse
import sys

from loguru import logger
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from gitmgr.constants import APP_NAME, APP_VERSION, DESKTOP_FILE_ID, ORG_NAME


class GitMgrApp:
    """Application-level window manager."""

    def __init__(self):
        self._windows: list = []

    def create_window(self):
        """Create and track a new MainWindow."""
        from gitmgr.views.main_window import MainWindow

        window = MainWindow(app=self)
        self._windows.append(window)
        return window

    def remove_window(self, window):
        """Remove a window from tracking."""
        if window in self._windows:
            self._windows.remove(window)

    @property
    def window_count(self) -> int:
        return len(self._windows)


def _set_macos_process_name(name: str):
    """Set the macOS menu bar application name via Objective-C runtime."""
    if sys.platform != "darwin":
        return
    try:
        import ctypes
        import ctypes.util

        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.objc_msgSend.restype = ctypes.c_void_p
        objc.objc_msgSend.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

        NSBundle = objc.objc_getClass(b"NSBundle")
        sel_main = objc.sel_registerName(b"mainBundle")
        sel_info = objc.sel_registerName(b"infoDictionary")
        bundle = objc.objc_msgSend(NSBundle, sel_main)
        info = objc.objc_msgSend(bundle, sel_info)

        sel_set = objc.sel_registerName(b"setObject:forKey:")
        objc.objc_msgSend.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p,
        ]

        NSString = objc.objc_getClass(b"NSString")
        sel_str = objc.sel_registerName(b"stringWithUTF8String:")
        objc.objc_msgSend.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p,
        ]
        ns_name = objc.objc_msgSend(NSString, sel_str, name.encode())
        ns_key = objc.objc_msgSend(NSString, sel_str, b"CFBundleName")

        objc.objc_msgSend.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p,
        ]
        objc.objc_msgSend(info, sel_set, ns_name, ns_key)
    except Exception:
        pass


def configure_app_identity(app: QApplication) -> None:
    """Set the names the desktop uses to identify GitMgr.

    Must run before any window is created. Under Wayland, GNOME and KDE
    ignore QWindow icons and look up the icon through the desktop entry
    whose name matches the app ID; without setDesktopFileName() the app ID
    is the interpreter ("python3") and the dock shows a generic icon.
    """
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setDesktopFileName(DESKTOP_FILE_ID)


def setup_logging():
    """Configure loguru for the application."""
    logger.remove()
    logger.add(
        sys.stderr,
        level="DEBUG",
        format="<green>{time:HH:mm:ss}</green> | <level>{level:<8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
    )


def main():
    """Application entry point."""
    setup_logging()
    logger.info("Starting {}", APP_NAME)

    # Parse CLI arguments before QApplication creation
    parser = argparse.ArgumentParser(description="GitMgr - Git Repository Manager")
    parser.add_argument("repo", nargs="?", default=None,
                        help="Path to Git repository to open")
    parser.add_argument("--smoke-external-diff", metavar="REPO", default=None,
                        help=argparse.SUPPRESS)  # verification of External Diff
    parser.add_argument("--smoke-test", metavar="REPO", default=None,
                        help=argparse.SUPPRESS)  # release-bundle self test
    parser.add_argument("--version", action="version",
                        version=f"{APP_NAME} {APP_VERSION}")
    args, qt_args = parser.parse_known_args()

    if args.smoke_test or args.smoke_external_diff:
        # Keep the caller's config dir so --smoke-external-diff can read the
        # diff tool from the isolated settings the caller prepared.
        import os as _os
        caller_config = _os.environ.get("XDG_CONFIG_HOME")
        from gitmgr.smoke import isolate_user_state
        isolate_user_state()
        if args.smoke_external_diff and caller_config:
            import shutil
            src_cfg = _os.path.join(caller_config, "GitMgr")
            if _os.path.isdir(src_cfg):
                shutil.copytree(
                    src_cfg,
                    _os.path.join(_os.environ["XDG_CONFIG_HOME"], "GitMgr"),
                    dirs_exist_ok=True,
                )

    # Set macOS menu bar name (must be before QApplication)
    _set_macos_process_name(APP_NAME)

    # Enable high-DPI scaling (must be set before QApplication)
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(["gitmgr"] + qt_args)
    configure_app_identity(app)

    from gitmgr.constants import UI_FONT_SIZE
    from PySide6.QtGui import QFont

    app_font = QFont()
    app_font.setPointSize(UI_FONT_SIZE)
    app.setFont(app_font)

    # Apply saved theme
    from gitmgr.utils.theme import apply_theme, current_theme
    apply_theme(current_theme())

    from gitmgr.utils.icons import apply_app_icon
    apply_app_icon(app)

    mgr = GitMgrApp()

    if args.smoke_test:
        from gitmgr.smoke import run_smoke_test
        sys.exit(run_smoke_test(app, mgr, args.smoke_test))

    if args.smoke_external_diff:
        from gitmgr.smoke_external import run_smoke_external_diff
        sys.exit(run_smoke_external_diff(app, mgr, args.smoke_external_diff))

    window = mgr.create_window()
    window.show()

    if args.repo:
        import os
        repo_path = os.path.abspath(args.repo)
        window.open_repository(repo_path)

    app.lastWindowClosed.connect(app.quit)

    # Automatic update check (at most once a day; Preferences ▸ General).
    from gitmgr.views.update_manager import get_update_manager
    get_update_manager().schedule_startup_check(window)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
