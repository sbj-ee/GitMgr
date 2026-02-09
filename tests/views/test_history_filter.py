"""Tests for history view inline filter."""

from __future__ import annotations

import datetime

import pytest

from gitmgr.core.datatypes import CommitInfo
from gitmgr.views.history_view import HistoryView


def _make_commits():
    """Create sample commits for testing."""
    base_date = datetime.datetime(2024, 1, 1, tzinfo=datetime.timezone.utc)
    return [
        CommitInfo(
            oid="aaa111", short_oid="aaa111",
            message="Fix critical bug in login",
            summary="Fix critical bug in login",
            author_name="Alice", author_email="alice@test.com",
            author_date=base_date,
            committer_name="Alice", committer_email="alice@test.com",
            committer_date=base_date,
            parent_oids=[],
        ),
        CommitInfo(
            oid="bbb222", short_oid="bbb222",
            message="Add new feature for dashboard",
            summary="Add new feature for dashboard",
            author_name="Bob", author_email="bob@test.com",
            author_date=base_date,
            committer_name="Bob", committer_email="bob@test.com",
            committer_date=base_date,
            parent_oids=["aaa111"],
        ),
        CommitInfo(
            oid="ccc333", short_oid="ccc333",
            message="Update documentation",
            summary="Update documentation",
            author_name="Charlie", author_email="charlie@test.com",
            author_date=base_date,
            committer_name="Charlie", committer_email="charlie@test.com",
            committer_date=base_date,
            parent_oids=["bbb222"],
        ),
    ]


def test_filter_by_message(qtbot):
    """Filter commits by message text."""
    view = HistoryView()
    qtbot.addWidget(view)
    commits = _make_commits()
    view.set_commits(commits)

    view.show_filter()
    view._filter_input.setText("bug")
    view._apply_filter()

    # Only the "Fix critical bug" commit should match
    assert view._model.rowCount() == 1


def test_filter_by_author(qtbot):
    """Filter commits by author name."""
    view = HistoryView()
    qtbot.addWidget(view)
    commits = _make_commits()
    view.set_commits(commits)

    view._filter_input.setText("alice")
    view._apply_filter()

    assert view._model.rowCount() == 1


def test_clear_filter(qtbot):
    """Clearing filter restores all commits."""
    view = HistoryView()
    qtbot.addWidget(view)
    commits = _make_commits()
    view.set_commits(commits)

    view._filter_input.setText("bug")
    view._apply_filter()
    assert view._model.rowCount() == 1

    view.hide_filter()
    assert view._model.rowCount() == 3


def test_filter_shows_match_count(qtbot):
    """Filter count label shows N of M."""
    view = HistoryView()
    qtbot.addWidget(view)
    commits = _make_commits()
    view.set_commits(commits)

    view._filter_input.setText("bug")
    view._apply_filter()

    assert "1 of 3" in view._filter_count.text()
