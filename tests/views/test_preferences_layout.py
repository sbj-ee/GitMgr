"""Preferences: buttons fit their text, fields line up, rows never overlap."""

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QFormLayout, QPushButton, QScrollArea

from gitmgr.views.preferences_dialog import PreferencesDialog


def _dialog(qtbot, point_size=None):
    if point_size is not None:
        font = QFont(QApplication.font())
        font.setPointSize(point_size)
        QApplication.setFont(font)
    d = PreferencesDialog()
    qtbot.addWidget(d)
    d.show()
    qtbot.waitExposed(d)
    return d


def _restore_font(original):
    QApplication.setFont(original)


def test_tool_buttons_fit_their_text_at_large_font(qtbot):
    original = QFont(QApplication.font())
    try:
        d = _dialog(qtbot, point_size=16)
        tab = d._general_tab
        buttons = [b for b in tab.findChildren(QPushButton)
                   if b.text() in ("Browse…", "Detect")]
        assert len(buttons) == 3
        widths = {b.width() for b in buttons}
        assert len(widths) == 1  # all the same width
        for b in buttons:
            text_w = b.fontMetrics().horizontalAdvance(b.text())
            assert b.width() >= text_w + 8, b.text()
    finally:
        _restore_font(original)


def test_fields_line_up_across_sections(qtbot):
    d = _dialog(qtbot)
    tab = d._general_tab
    xs = set()
    for form in tab.findChildren(QFormLayout):
        for row in range(form.rowCount()):
            item = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
            if item is None:
                continue
            w = item.widget() or (item.layout() and item.layout().itemAt(0).widget())
            if w is not None:
                xs.add(w.mapTo(tab, w.rect().topLeft()).x())
    assert len(xs) == 1, xs


def test_short_window_scrolls_instead_of_overlapping(qtbot):
    d = _dialog(qtbot)
    d.resize(d.width(), d.minimumHeight())
    qtbot.wait(20)
    tab = d._general_tab
    assert isinstance(tab.parentWidget().parentWidget(), QScrollArea)
    # Rows keep their natural spacing: the tab is at least its size hint.
    assert tab.height() >= tab.minimumSizeHint().height()
