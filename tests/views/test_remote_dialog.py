"""Tests for RemoteDialog."""

from __future__ import annotations

import pytest

from gitmgr.views.remote_dialog import RemoteDialog


def test_remote_dialog_add_mode(qtbot):
    """RemoteDialog in add mode has editable name and url fields."""
    dialog = RemoteDialog(mode="add")
    qtbot.addWidget(dialog)

    assert not dialog._name_edit.isReadOnly()
    assert dialog.windowTitle() == "Add Remote"


def test_remote_dialog_edit_mode(qtbot):
    """RemoteDialog in edit mode has read-only name field."""
    dialog = RemoteDialog(mode="edit", name="origin", url="https://example.com/repo.git")
    qtbot.addWidget(dialog)

    assert dialog._name_edit.isReadOnly()
    assert dialog._name_edit.text() == "origin"
    assert dialog._url_edit.text() == "https://example.com/repo.git"
    assert dialog.windowTitle() == "Edit Remote"


def test_remote_dialog_values(qtbot):
    """RemoteDialog returns entered values."""
    dialog = RemoteDialog(mode="add")
    qtbot.addWidget(dialog)

    dialog._name_edit.setText("upstream")
    dialog._url_edit.setText("https://github.com/user/repo.git")

    assert dialog.remote_name() == "upstream"
    assert dialog.remote_url() == "https://github.com/user/repo.git"
