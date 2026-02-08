"""Image diff view for side-by-side image comparison."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

# Image extensions we recognize
IMAGE_EXTENSIONS = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico",
    ".webp", ".tiff", ".tif", ".svg",
})


def is_image_path(path: str) -> bool:
    """Check if a file path has an image extension."""
    if not path:
        return False
    lower = path.lower()
    return any(lower.endswith(ext) for ext in IMAGE_EXTENSIONS)


class ImageDiffView(QWidget):
    """Side-by-side image comparison widget.

    Shows old (left) and new (right) versions of an image file,
    with file size info and dimensions.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # Header
        self._path_label = QLabel("")
        self._path_label.setStyleSheet(
            "font-weight: bold; font-size: 13px; padding: 4px;"
        )
        layout.addWidget(self._path_label)

        # Side-by-side container in a scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll)

        container = QWidget()
        self._side_layout = QHBoxLayout(container)
        self._side_layout.setContentsMargins(0, 0, 0, 0)
        self._side_layout.setSpacing(16)

        # Old image panel
        old_panel = QVBoxLayout()
        self._old_header = QLabel("Previous")
        self._old_header.setStyleSheet(
            "font-weight: bold; color: #cb2431; font-size: 12px;"
        )
        self._old_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        old_panel.addWidget(self._old_header)

        self._old_image = QLabel()
        self._old_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._old_image.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._old_image.setStyleSheet(
            "background-color: #f6f8fa; border: 1px solid #e1e4e8;"
            " padding: 8px;"
        )
        old_panel.addWidget(self._old_image, stretch=1)

        self._old_info = QLabel("")
        self._old_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._old_info.setStyleSheet("color: #6a737d; font-size: 11px;")
        old_panel.addWidget(self._old_info)

        self._side_layout.addLayout(old_panel, stretch=1)

        # New image panel
        new_panel = QVBoxLayout()
        self._new_header = QLabel("Current")
        self._new_header.setStyleSheet(
            "font-weight: bold; color: #28a745; font-size: 12px;"
        )
        self._new_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        new_panel.addWidget(self._new_header)

        self._new_image = QLabel()
        self._new_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._new_image.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._new_image.setStyleSheet(
            "background-color: #f6f8fa; border: 1px solid #e1e4e8;"
            " padding: 8px;"
        )
        new_panel.addWidget(self._new_image, stretch=1)

        self._new_info = QLabel("")
        self._new_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._new_info.setStyleSheet("color: #6a737d; font-size: 11px;")
        new_panel.addWidget(self._new_info)

        self._side_layout.addLayout(new_panel, stretch=1)

        scroll.setWidget(container)

    def display_image_diff(
        self,
        path: str,
        old_data: bytes | None,
        new_data: bytes | None,
    ):
        """Show old and new versions of an image.

        Args:
            path: File path (for display).
            old_data: Raw bytes of the old image, or None if new file.
            new_data: Raw bytes of the new image, or None if deleted.
        """
        self._path_label.setText(f"Image Diff: {path}")

        # Old image
        if old_data:
            pixmap = QPixmap()
            pixmap.loadFromData(old_data)
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    400, 400,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._old_image.setPixmap(scaled)
                self._old_info.setText(
                    f"{pixmap.width()} x {pixmap.height()} px  |  "
                    f"{_format_size(len(old_data))}"
                )
            else:
                self._old_image.setText("(Cannot decode image)")
                self._old_info.setText(f"{_format_size(len(old_data))}")
        else:
            self._old_image.setText("(No previous version)")
            self._old_info.setText("")

        # New image
        if new_data:
            pixmap = QPixmap()
            pixmap.loadFromData(new_data)
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    400, 400,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._new_image.setPixmap(scaled)
                self._new_info.setText(
                    f"{pixmap.width()} x {pixmap.height()} px  |  "
                    f"{_format_size(len(new_data))}"
                )
            else:
                self._new_image.setText("(Cannot decode image)")
                self._new_info.setText(f"{_format_size(len(new_data))}")
        else:
            self._new_image.setText("(File deleted)")
            self._new_info.setText("")

    def clear(self):
        """Clear the image diff display."""
        self._path_label.setText("")
        self._old_image.clear()
        self._old_image.setText("")
        self._old_info.setText("")
        self._new_image.clear()
        self._new_image.setText("")
        self._new_info.setText("")


def _format_size(size: int) -> str:
    """Format a byte size as human-readable string."""
    if size < 1024:
        return f"{size} B"
    elif size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    else:
        return f"{size / (1024 * 1024):.1f} MB"
