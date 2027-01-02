"""Tests for dark-theme palette, palette shortcut, and the error indicator."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication, QMessageBox

from gitmgr.utils.theme import SETTING_KEY, apply_theme, is_dark_theme
from gitmgr.views.diff_viewer import DiffViewer
from gitmgr.views.error_indicator import ErrorIndicator


@pytest.fixture
def restore_theme(qapp):
    """Restore the user's theme setting and app look after the test."""
    settings = QSettings()
    saved = settings.value(SETTING_KEY)
    saved_palette = QApplication.palette()
    saved_qss = qapp.styleSheet()
    yield
    if saved is None:
        settings.remove(SETTING_KEY)
    else:
        settings.setValue(SETTING_KEY, saved)
    qapp.setPalette(saved_palette)
    qapp.setStyleSheet(saved_qss)


# ── Theme palette ────────────────────────────────────────────────────


def test_dark_theme_sets_dark_palette(restore_theme):
    apply_theme("dark")
    window = QApplication.palette().color(QPalette.ColorRole.Window)
    assert window.lightness() < 64


def test_light_theme_sets_light_palette(restore_theme):
    apply_theme("dark")
    apply_theme("light")
    window = QApplication.palette().color(QPalette.ColorRole.Window)
    assert window.lightness() > 160


def test_diff_viewer_restyles_on_runtime_theme_change(qtbot, restore_theme):
    apply_theme("light")
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    viewer.show()
    qtbot.waitExposed(viewer)
    assert "#f6f8fa" in viewer._prev_btn.styleSheet()

    apply_theme("dark")
    assert is_dark_theme()
    assert "#3c3c3c" in viewer._prev_btn.styleSheet()
    assert "#cccccc" in viewer._ctx_label.styleSheet()

    apply_theme("light")
    assert "#f6f8fa" in viewer._prev_btn.styleSheet()


def test_hidden_diff_viewer_restyles_when_shown(qtbot, restore_theme):
    apply_theme("light")
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    apply_theme("dark")
    viewer.show()
    qtbot.waitExposed(viewer)
    assert "#3c3c3c" in viewer._prev_btn.styleSheet()


# ── Command palette shortcut ─────────────────────────────────────────


def test_command_palette_shortcut_is_unambiguous(qtbot):
    from PySide6.QtGui import QAction, QKeySequence, QShortcut

    from gitmgr.views.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    seq = QKeySequence("Ctrl+Shift+P")
    bindings = [
        a for a in window.findChildren(QAction) if seq in a.shortcuts()
    ] + [
        s for s in window.findChildren(QShortcut) if s.key() == seq
    ]
    assert len(bindings) == 1


def test_pull_tooltip_does_not_claim_palette_shortcut(qtbot):
    from gitmgr.views.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    assert "Ctrl+Shift+P" not in window._pull_btn.toolTip()


# ── Error indicator ──────────────────────────────────────────────────


def test_error_indicator_hidden_until_error(qtbot):
    ind = ErrorIndicator()
    qtbot.addWidget(ind)
    assert ind.isHidden()
    ind.add_error("fetch failed", "Traceback ...")
    assert not ind.isHidden()
    assert "fetch failed" in ind.text()
    assert "fetch failed" in ind.toolTip()


def test_error_indicator_counts_multiple_errors(qtbot):
    ind = ErrorIndicator()
    qtbot.addWidget(ind)
    ind.add_error("first")
    ind.add_error("second")
    assert "2 errors" in ind.text()
    assert [e.message for e in ind.errors] == ["first", "second"]


def test_error_indicator_truncates_long_message(qtbot):
    ind = ErrorIndicator()
    qtbot.addWidget(ind)
    ind.add_error("x" * 500)
    assert len(ind.text()) < 80
    assert ind.text().endswith("…")


def test_error_indicator_click_shows_details_and_clears(qtbot, monkeypatch):
    shown = {}

    def fake_exec(box):
        shown["text"] = box.text()
        shown["details"] = box.detailedText()
        return QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    ind = ErrorIndicator()
    qtbot.addWidget(ind)
    ind.add_error("push rejected", "Traceback: boom")
    qtbot.mouseClick(ind, Qt.MouseButton.LeftButton)
    assert shown["text"] == "push rejected"
    assert "Traceback: boom" in shown["details"]
    assert ind.errors == []
    assert ind.isHidden()


def test_main_window_worker_error_uses_indicator(qtbot):
    from gitmgr.views.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    window._on_worker_error("status refresh failed", "tb")
    assert window._error_indicator.errors[-1].message == "status refresh failed"
    assert window._error_indicator.errors[-1].details == "tb"


# ── Menu bar ─────────────────────────────────────────────────────────


def test_menu_bar_is_in_window_outside_macos(qtbot, monkeypatch):
    import sys

    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QMenuBar

    from gitmgr.views.main_window import MainWindow

    requested = []
    original = QMenuBar.setNativeMenuBar

    def record(self, native):
        requested.append(native)
        original(self, native)

    with monkeypatch.context() as patch:
        patch.setattr(QMenuBar, "setNativeMenuBar", record)
        window = MainWindow()
    qtbot.addWidget(window)
    assert requested == [sys.platform == "darwin"]
    # The offscreen platform has no native menu bar, even on macOS.
    expected_native = (
        sys.platform == "darwin"
        and QGuiApplication.platformName() != "offscreen"
    )
    assert window.menuBar().isNativeMenuBar() is expected_native
    titles = [a.text().replace("&", "") for a in window.menuBar().actions()]
    assert titles[:3] == ["File", "Repository", "Branch"]
