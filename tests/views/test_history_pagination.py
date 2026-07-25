"""Tests for paginated history loading."""

from __future__ import annotations

from gitmgr.core.datatypes import CommitInfo
from gitmgr.views.history_view import HistoryView
import datetime
from datetime import timezone


def _commit(summary: str) -> CommitInfo:
    return CommitInfo(
        oid=summary,
        short_oid=summary[:7],
        message=summary,
        summary=summary,
        author_name="Test",
        author_email="test@example.com",
        author_date=datetime.datetime.now(timezone.utc),
        committer_name="Test",
        committer_email="test@example.com",
        committer_date=datetime.datetime.now(timezone.utc),
        parent_oids=[],
    )


def test_history_append_commits(qtbot):
    view = HistoryView()
    qtbot.addWidget(view)
    first = [_commit("one"), _commit("two")]
    view.set_commits(first, has_more=True)

    assert len(view.model.commits()) == 2
    assert view.model.canFetchMore() is True

    view.append_commits([_commit("three")], has_more=False)
    assert len(view.model.commits()) == 3
    assert view.model.canFetchMore() is False


def test_history_load_more_signal(qtbot):
    view = HistoryView()
    qtbot.addWidget(view)
    view.set_commits([_commit("one")], has_more=True)

    emitted = []
    view.load_more_requested.connect(lambda: emitted.append(True))
    view._maybe_load_more(view._table.verticalScrollBar().maximum())
    assert emitted
