"""A long commit message must not squeeze the commit diff."""

import datetime

from PySide6.QtWidgets import QSplitter

from gitmgr.core.datatypes import CommitInfo
from gitmgr.views.commit_detail import CommitDetailView


def _commit(n_lines: int, oid: str = "a" * 40) -> CommitInfo:
    now = datetime.datetime.now(datetime.timezone.utc)
    body = "\n".join(f"- detail line {i} of a long commit message" for i in range(n_lines))
    return CommitInfo(
        oid=oid, short_oid=oid[:7], message=f"Summary\n\n{body}", summary="Summary",
        author_name="A", author_email="a@example.com", author_date=now,
        committer_name="A", committer_email="a@example.com", committer_date=now,
        parent_oids=[],
    )


def _view(qtbot):
    v = CommitDetailView()
    qtbot.addWidget(v)
    v.resize(560, 760)
    v.show()
    qtbot.waitExposed(v)
    return v, v.findChild(QSplitter)


def test_long_message_scrolls_instead_of_squeezing_diff(qtbot):
    v, sp = _view(qtbot)
    v.display_commit(_commit(60), file_diffs=[])
    meta, _files, diff = sp.sizes()
    total = sum(sp.sizes())
    assert meta <= total * CommitDetailView.META_MAX_FRACTION + 1
    assert diff >= total * 0.45
    assert v._meta_scroll.verticalScrollBar().maximum() > 0  # rest scrolls


def test_short_message_uses_only_needed_height(qtbot):
    v, sp = _view(qtbot)
    v.display_commit(_commit(1), file_diffs=[])
    assert sp.sizes()[0] < sum(sp.sizes()) * CommitDetailView.META_MAX_FRACTION


def test_user_drag_is_kept_across_commits(qtbot):
    v, sp = _view(qtbot)
    v.display_commit(_commit(1), file_diffs=[])
    sp.moveSplitter(60, 1)  # as if the user dragged the top divider
    chosen = sp.sizes()
    v.display_commit(_commit(60, oid="b" * 40), file_diffs=[])
    assert sp.sizes() == chosen
