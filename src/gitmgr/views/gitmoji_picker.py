"""Gitmoji picker dialog for commit messages."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from gitmgr.resources.gitmoji import GITMOJI


class GitmojiPicker(QDialog):
    """Popup dialog for selecting a gitmoji."""

    emoji_selected = Signal(str, str)  # emoji character, code name

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select Gitmoji")
        self.setMinimumSize(400, 450)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Search filter
        self._search = QLineEdit()
        self._search.setPlaceholderText("Search emoji...")
        self._search.textChanged.connect(self._filter)
        layout.addWidget(self._search)

        # Scrollable grid of emoji buttons
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._grid_widget = QWidget()
        self._grid_layout = QGridLayout(self._grid_widget)
        self._grid_layout.setSpacing(4)
        scroll.setWidget(self._grid_widget)
        layout.addWidget(scroll)

        # Populate with all gitmoji
        self._buttons = []
        for i, (emoji, code, desc) in enumerate(GITMOJI):
            btn = QPushButton(emoji)
            btn.setFixedSize(40, 40)
            btn.setToolTip(f"{code}\n{desc}")
            btn.setStyleSheet("font-size: 18px;")
            btn.clicked.connect(lambda checked, e=emoji, c=code: self._on_select(e, c))

            row = i // 8
            col = i % 8
            self._grid_layout.addWidget(btn, row, col)
            self._buttons.append((btn, emoji, code, desc))

        # Description label at bottom
        self._desc_label = QLabel("Hover over an emoji for details")
        self._desc_label.setStyleSheet("padding: 4px;")
        layout.addWidget(self._desc_label)

    def _on_select(self, emoji: str, code: str):
        self.emoji_selected.emit(emoji, code)
        self.accept()

    def _filter(self, text: str):
        """Filter buttons by search text."""
        text_lower = text.lower()
        for btn, emoji, code, desc in self._buttons:
            visible = (
                not text_lower
                or text_lower in code.lower()
                or text_lower in desc.lower()
                or text_lower in emoji
            )
            btn.setVisible(visible)
