"""Application entry point and QApplication setup."""

import sys

from loguru import logger
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from gitmgr.constants import APP_NAME, ORG_NAME
from gitmgr.views.main_window import MainWindow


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

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)

    # Enable high-DPI scaling
    app.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    # Apply saved theme
    from gitmgr.utils.theme import apply_theme, current_theme
    apply_theme(current_theme())

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
