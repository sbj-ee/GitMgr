"""Tests for TP17 revision browser syntax highlighting and line numbers."""

from __future__ import annotations

import pytest

from gitmgr.views.revision_browser import RevisionBrowserView


def test_revision_browser_has_line_number_area(qtbot):
    """RevisionBrowserView should have a _line_number_area widget."""
    browser = RevisionBrowserView()
    qtbot.addWidget(browser)
    assert hasattr(browser, "_line_number_area")


def test_revision_browser_uses_qtextedit(qtbot):
    """Content viewer should be a QTextEdit (not QPlainTextEdit)."""
    from PySide6.QtWidgets import QTextEdit
    browser = RevisionBrowserView()
    qtbot.addWidget(browser)
    assert isinstance(browser._content_edit, QTextEdit)
