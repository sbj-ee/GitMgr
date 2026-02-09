"""Tests for commit detail view enhancements."""

from __future__ import annotations

import datetime

import pytest

from gitmgr.core.datatypes import CommitInfo
from gitmgr.views.commit_detail import CommitDetailView


def _make_commit(
    author_name="Alice",
    author_email="alice@test.com",
    committer_name=None,
    committer_email=None,
    parent_oids=None,
):
    """Create a test CommitInfo."""
    committer_name = committer_name or author_name
    committer_email = committer_email or author_email
    base_date = datetime.datetime(2024, 1, 1, tzinfo=datetime.timezone.utc)
    return CommitInfo(
        oid="abc123def456",
        short_oid="abc123de",
        message="Test commit message",
        summary="Test commit message",
        author_name=author_name,
        author_email=author_email,
        author_date=base_date,
        committer_name=committer_name,
        committer_email=committer_email,
        committer_date=base_date,
        parent_oids=parent_oids or [],
    )


def test_committer_shown_when_different(qtbot):
    """Committer label shows when committer differs from author."""
    view = CommitDetailView()
    qtbot.addWidget(view)

    commit = _make_commit(
        author_name="Alice",
        committer_name="Bob",
        committer_email="bob@test.com",
    )
    view.display_commit(commit)

    assert not view._committer_label.isHidden()
    assert "Bob" in view._committer_label.text()


def test_committer_hidden_when_same(qtbot):
    """Committer label hidden when same as author."""
    view = CommitDetailView()
    qtbot.addWidget(view)

    commit = _make_commit()
    view.display_commit(commit)

    assert view._committer_label.isHidden()


def test_copy_sha_button_exists(qtbot):
    """Copy SHA button exists in commit detail view."""
    view = CommitDetailView()
    qtbot.addWidget(view)

    assert view._copy_btn is not None
    assert view._copy_btn.text() == "Copy"


def test_parent_links_present(qtbot):
    """Parent links shown when commit has parents."""
    view = CommitDetailView()
    qtbot.addWidget(view)

    commit = _make_commit(parent_oids=["parent111", "parent222"])
    view.display_commit(commit)

    assert not view._parents_label.isHidden()
    assert "parent11" in view._parents_label.text()
    assert "parent22" in view._parents_label.text()


def test_parent_click_signal(qtbot):
    """Clicking parent link emits parent_clicked signal."""
    view = CommitDetailView()
    qtbot.addWidget(view)

    emitted = []
    view.parent_clicked.connect(lambda oid: emitted.append(oid))

    # Simulate link click
    view._on_parent_link("abc123")
    assert len(emitted) == 1
    assert emitted[0] == "abc123"
