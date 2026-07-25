"""Dialog for choosing an external diff or merge tool."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from gitmgr.core.external_tools import detect_diff_tools, detect_merge_tools, resolve_tool_path
from gitmgr.utils.settings import SettingsManager


class ExternalToolDialog(QDialog):
    """Let the user pick and save an external diff or merge tool."""

    def __init__(self, tool_kind: str, parent=None):
        super().__init__(parent)
        self._tool_kind = tool_kind
        self._settings = SettingsManager()
        self.setWindowTitle(
            "Select Diff Tool" if tool_kind == "diff" else "Select Merge Tool"
        )
        self.setMinimumWidth(480)
        self._setup_ui()

    @property
    def selected_tool(self) -> str:
        text = self._combo.currentText().strip()
        return "" if text in {"", "(None)"} else text

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        if self._tool_kind == "diff":
            intro = (
                "Choose the application GitMgr should use when you click "
                "External Diff."
            )
            detect = detect_diff_tools
            saved = self._settings.external_diff_tool
        else:
            intro = (
                "Choose the application GitMgr should use when resolving "
                "merge conflicts externally."
            )
            detect = detect_merge_tools
            saved = self._settings.external_merge_tool

        intro_label = QLabel(intro)
        intro_label.setWordWrap(True)
        layout.addWidget(intro_label)

        form = QFormLayout()
        self._combo = QComboBox()
        self._combo.setEditable(True)
        self._combo.addItem("(None)")
        found = detect()
        for tool in found:
            self._combo.addItem(tool)
        if saved:
            idx = self._combo.findText(saved)
            if idx >= 0:
                self._combo.setCurrentIndex(idx)
            else:
                self._combo.setEditText(saved)
        elif len(found) == 1:
            self._combo.setCurrentText(found[0])

        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self._combo)
        row.addWidget(browse_btn)
        form.addRow("Tool:", row)
        layout.addLayout(form)

        if not found:
            hint = QLabel(
                "No common tools were found on PATH. Browse for an executable "
                "or type a command name."
            )
            hint.setWordWrap(True)
            layout.addWidget(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Tool Executable",
            "",
            "Executables (*);;All Files (*)",
        )
        if path:
            self._combo.setEditText(path)

    def _on_accept(self):
        tool = self.selected_tool
        if tool and not resolve_tool_path(tool):
            QMessageBox.warning(
                self,
                "Tool Not Found",
                f"The selected tool could not be found:\n{tool}",
            )
            return

        if self._tool_kind == "diff":
            self._settings.external_diff_tool = tool
        else:
            self._settings.external_merge_tool = tool
        self.accept()
