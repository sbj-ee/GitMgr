"""Tests for external tool picker dialog."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from gitmgr.views.external_tool_dialog import ExternalToolDialog


def test_external_tool_dialog_diff_title(qtbot):
    dialog = ExternalToolDialog("diff")
    qtbot.addWidget(dialog)
    assert dialog.windowTitle() == "Select Diff Tool"


def test_external_tool_dialog_merge_title(qtbot):
    dialog = ExternalToolDialog("merge")
    qtbot.addWidget(dialog)
    assert dialog.windowTitle() == "Select Merge Tool"


def test_external_tool_dialog_saves_selection(qtbot):
    dialog = ExternalToolDialog("diff")
    qtbot.addWidget(dialog)
    dialog._settings = MagicMock()
    dialog._combo.setEditText("meld")

    with patch("gitmgr.views.external_tool_dialog.resolve_tool_path", return_value="/usr/bin/meld"):
        dialog._on_accept()

    dialog._settings.external_diff_tool = "meld"
    assert dialog.result() == ExternalToolDialog.DialogCode.Accepted


def test_external_tool_dialog_rejects_missing_tool(qtbot):
    dialog = ExternalToolDialog("merge")
    qtbot.addWidget(dialog)
    dialog._combo.setEditText("missing-tool")

    with patch("gitmgr.views.external_tool_dialog.resolve_tool_path", return_value=None):
        with patch("gitmgr.views.external_tool_dialog.QMessageBox.warning") as mock_warn:
            dialog._on_accept()
            mock_warn.assert_called_once()

    assert dialog.result() != ExternalToolDialog.DialogCode.Accepted
