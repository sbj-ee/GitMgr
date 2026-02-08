"""Interactive rebase UI with drag-to-reorder and action selection."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.rebase_ops import RebaseAction, RebaseStep


ACTION_LABELS = {
    RebaseAction.PICK: "pick",
    RebaseAction.SQUASH: "squash",
    RebaseAction.FIXUP: "fixup",
    RebaseAction.DROP: "drop",
}

ACTION_FROM_LABEL = {v: k for k, v in ACTION_LABELS.items()}


class RebaseView(QWidget):
    """Interactive rebase UI.

    Shows a list of commits that can be reordered, with per-commit
    action (pick/squash/fixup/drop) selection.

    Signals:
        rebase_requested(list): List of RebaseStep with actions.
        rebase_cancelled(): User cancelled the rebase.
    """

    rebase_requested = Signal(object)  # list[RebaseStep]
    rebase_cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._steps: list[RebaseStep] = []
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # Header
        header = QHBoxLayout()
        self._header_label = QLabel("Interactive Rebase")
        self._header_label.setStyleSheet(
            "font-weight: bold; font-size: 13px;"
        )
        header.addWidget(self._header_label)
        header.addStretch()

        self._cancel_btn = QPushButton("Cancel")
        self._cancel_btn.clicked.connect(self.rebase_cancelled)
        header.addWidget(self._cancel_btn)

        self._apply_btn = QPushButton("Apply Rebase")
        self._apply_btn.clicked.connect(self._on_apply)
        header.addWidget(self._apply_btn)
        layout.addLayout(header)

        # Instructions
        instructions = QLabel(
            "Drag rows to reorder. Set action per commit. "
            "Commits are applied oldest-first (top to bottom)."
        )
        instructions.setStyleSheet("color: #6a737d; font-size: 11px;")
        instructions.setWordWrap(True)
        layout.addWidget(instructions)

        # Move buttons
        move_row = QHBoxLayout()
        self._up_btn = QPushButton("Move Up")
        self._up_btn.clicked.connect(self._on_move_up)
        move_row.addWidget(self._up_btn)

        self._down_btn = QPushButton("Move Down")
        self._down_btn.clicked.connect(self._on_move_down)
        move_row.addWidget(self._down_btn)
        move_row.addStretch()
        layout.addLayout(move_row)

        # Commit table
        self._table = QTableWidget()
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(
            ["Action", "SHA", "Author", "Message"]
        )
        self._table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self._table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self._table.verticalHeader().setVisible(True)

        font = QFont("Menlo", 11)
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setFamilies(["Menlo", "Consolas", "DejaVu Sans Mono"])
        self._table.setFont(font)

        from PySide6.QtWidgets import QHeaderView
        h = self._table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        h.resizeSection(0, 100)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)

        layout.addWidget(self._table)

    def set_steps(self, steps: list[RebaseStep]):
        """Populate the rebase plan."""
        self._steps = list(steps)
        self._rebuild_table()
        count = len(steps)
        self._header_label.setText(
            f"Interactive Rebase ({count} commit{'s' if count != 1 else ''})"
        )

    def _rebuild_table(self):
        """Rebuild the table from current steps."""
        self._table.setRowCount(len(self._steps))

        for i, step in enumerate(self._steps):
            # Action combo
            combo = QComboBox()
            combo.addItems(["pick", "squash", "fixup", "drop"])
            combo.setCurrentText(ACTION_LABELS[step.action])
            combo.currentTextChanged.connect(
                lambda text, idx=i: self._on_action_changed(idx, text)
            )
            self._table.setCellWidget(i, 0, combo)

            sha_item = QTableWidgetItem(step.short_oid)
            self._table.setItem(i, 1, sha_item)

            author_item = QTableWidgetItem(step.author_name)
            self._table.setItem(i, 2, author_item)

            msg_item = QTableWidgetItem(step.summary)
            self._table.setItem(i, 3, msg_item)

    def _on_action_changed(self, row: int, text: str):
        """Update action for a step."""
        if 0 <= row < len(self._steps):
            action = ACTION_FROM_LABEL.get(text, RebaseAction.PICK)
            self._steps[row] = RebaseStep(
                oid=self._steps[row].oid,
                short_oid=self._steps[row].short_oid,
                summary=self._steps[row].summary,
                author_name=self._steps[row].author_name,
                action=action,
            )

    @Slot()
    def _on_move_up(self):
        """Move the selected row up."""
        row = self._table.currentRow()
        if row <= 0:
            return
        self._steps[row], self._steps[row - 1] = (
            self._steps[row - 1], self._steps[row]
        )
        self._rebuild_table()
        self._table.selectRow(row - 1)

    @Slot()
    def _on_move_down(self):
        """Move the selected row down."""
        row = self._table.currentRow()
        if row < 0 or row >= len(self._steps) - 1:
            return
        self._steps[row], self._steps[row + 1] = (
            self._steps[row + 1], self._steps[row]
        )
        self._rebuild_table()
        self._table.selectRow(row + 1)

    @Slot()
    def _on_apply(self):
        """Emit the rebase plan for execution."""
        self.rebase_requested.emit(list(self._steps))

    def clear(self):
        """Clear the view."""
        self._steps = []
        self._table.setRowCount(0)
        self._header_label.setText("Interactive Rebase")
