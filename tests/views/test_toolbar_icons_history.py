"""Tests for themed UI icons and history column layout."""

from __future__ import annotations

import datetime as dt

import pytest
from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QHeaderView

from gitmgr.core.datatypes import CommitInfo
from gitmgr.models.commit_log_model import (
    COL_AUTHOR,
    COL_DATE,
    COL_GRAPH,
    COL_SHA,
    CommitLogModel,
)
from gitmgr.utils.icons import UI_ICONS_DIR, ui_icon
from gitmgr.utils.theme import SETTING_KEY, apply_theme


@pytest.fixture
def restore_theme(qapp):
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


def _darkest_alpha_pixel(icon: QIcon, mode=QIcon.Mode.Normal):
    """Average lightness of the opaque pixels of a rendered icon."""
    image = icon.pixmap(QSize(24, 24), mode).toImage()
    values = [
        image.pixelColor(x, y).lightness()
        for x in range(image.width())
        for y in range(image.height())
        if image.pixelColor(x, y).alpha() > 200
    ]
    assert values, "icon rendered nothing"
    return sum(values) / len(values)


# ── Themed icons ─────────────────────────────────────────────────────

REQUIRED_ICONS = [
    "back", "forward", "commit", "pull", "push", "fetch", "sync", "branch",
    "stash", "workspace", "tag", "worktree", "remote", "submodule",
    "folder-open", "clone",
]


@pytest.mark.parametrize("name", REQUIRED_ICONS)
def test_ui_icon_exists_and_renders(qapp, name):
    assert (UI_ICONS_DIR / f"{name}.svg").is_file()
    icon = ui_icon(name)
    assert not icon.isNull()
    _darkest_alpha_pixel(icon)


def test_missing_ui_icon_is_null(qapp):
    assert ui_icon("does-not-exist").isNull()


def test_ui_icon_follows_theme(restore_theme):
    icon = ui_icon("commit")
    apply_theme("light")
    light = _darkest_alpha_pixel(icon)
    apply_theme("dark")
    dark = _darkest_alpha_pixel(icon)
    assert light < 100 < dark


def test_ui_icon_disabled_differs(restore_theme):
    apply_theme("dark")
    icon = ui_icon("push")
    normal = _darkest_alpha_pixel(icon, QIcon.Mode.Normal)
    disabled = _darkest_alpha_pixel(icon, QIcon.Mode.Disabled)
    assert disabled < normal


def test_toolbar_actions_have_icons(qtbot):
    from gitmgr.views.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    for action in (
        window._back_action, window._forward_action, window._commit_action,
        window._fetch_action, window._sync_action, window._branch_action,
        window._stash_action,
    ):
        assert not action.icon().isNull(), action.text()
    assert not window._pull_btn.icon().isNull()
    assert not window._push_btn.icon().isNull()
    assert window._back_action.text() == "Back"


def test_sidebar_sections_use_icons_not_glyphs(qtbot):
    from gitmgr.views.sidebar import Sidebar

    sidebar = Sidebar()
    qtbot.addWidget(sidebar)
    for item in (
        sidebar._workspace_item, sidebar._branches_item, sidebar._tags_item,
        sidebar._stashes_item, sidebar._worktrees_item, sidebar._remotes_item,
        sidebar._submodules_item,
    ):
        assert not item.icon(0).isNull()
        assert item.text(0).isascii() and item.text(0).isupper()


# ── History columns ──────────────────────────────────────────────────


def _commit(days_ago: float = 0.0, summary: str = "Fix it") -> CommitInfo:
    when = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_ago)
    return CommitInfo(
        oid="a" * 40, short_oid="aaaaaaa", message=summary + "\n\nBody",
        summary=summary, author_name="Ada Lovelace",
        author_email="ada@example.com", author_date=when,
        committer_name="Ada Lovelace", committer_email="ada@example.com",
        committer_date=when,
    )


def test_model_date_is_relative_with_full_tooltip(qapp):
    model = CommitLogModel()
    model.set_commits([_commit(days_ago=0.0001)])
    idx = model.index(0, COL_DATE)
    assert model.data(idx) == "just now"
    tooltip = model.data(idx, Qt.ItemDataRole.ToolTipRole)
    assert tooltip.startswith(str(dt.datetime.now(dt.timezone.utc).year))


def test_model_author_tooltip_has_email(qapp):
    model = CommitLogModel()
    model.set_commits([_commit()])
    tip = model.data(model.index(0, COL_AUTHOR), Qt.ItemDataRole.ToolTipRole)
    assert tip == "Ada Lovelace <ada@example.com>"


def test_history_description_stretches_and_no_hscroll(qtbot):
    from gitmgr.views.history_view import HistoryView

    view = HistoryView()
    qtbot.addWidget(view)
    view.resize(700, 400)
    view.show()
    qtbot.waitExposed(view)
    table = view._table
    header = table.horizontalHeader()
    assert header.sectionResizeMode(COL_GRAPH) == QHeaderView.ResizeMode.Stretch
    assert table.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    total = sum(header.sectionSize(c) for c in range(header.count()))
    assert total <= table.viewport().width() + 1
    sha_needed = table.fontMetrics().horizontalAdvance("0000000")
    assert header.sectionSize(COL_SHA) > sha_needed
