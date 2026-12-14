"""CommitDiffWorker and the History → commit detail background path."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pygit2
import pytest

from gitmgr.core.datatypes import CommitInfo
from gitmgr.workers.commit_diff_worker import CommitDiffWorker


def _commit_file(repo_path: str, name: str, text: str, message: str) -> str:
    repo = pygit2.Repository(repo_path)
    Path(repo.workdir, name).write_text(text)
    repo.index.add(name)
    repo.index.write()
    sig = pygit2.Signature("Test User", "test@example.com")
    tree = repo.index.write_tree()
    oid = repo.create_commit(
        "refs/heads/main", sig, sig, message, tree, [repo.head.target]
    )
    return str(oid)


def _info(repo_path: str, oid: str) -> CommitInfo:
    c = pygit2.Repository(repo_path).get(oid)
    when = dt.datetime.fromtimestamp(c.author.time, tz=dt.timezone.utc)
    return CommitInfo(
        oid=oid, short_oid=oid[:7], message=c.message,
        summary=c.message.splitlines()[0], author_name=c.author.name,
        author_email=c.author.email, author_date=when,
        committer_name=c.committer.name, committer_email=c.committer.email,
        committer_date=when, parent_oids=[str(p) for p in c.parent_ids],
    )


@pytest.fixture
def two_commits(temp_repo):
    a = _commit_file(temp_repo, "a.txt", "alpha\n", "Add a")
    b = _commit_file(temp_repo, "b.txt", "beta\n", "Add b")
    return temp_repo, a, b


def test_worker_returns_commit_diffs(qtbot, two_commits):
    repo_path, _a, b = two_commits
    worker = CommitDiffWorker(repo_path, b)
    worker.setAutoDelete(False)
    results = []
    worker.signals.finished.connect(results.append)
    worker.run()
    assert results[0]["oid"] == b
    paths = [d.new_path for d in results[0]["diffs"]]
    assert paths == ["b.txt"]


def test_cancelled_worker_emits_nothing(qtbot, two_commits):
    repo_path, _a, b = two_commits
    worker = CommitDiffWorker(repo_path, b)
    worker.setAutoDelete(False)
    results = []
    worker.signals.finished.connect(results.append)
    worker.cancel()
    worker.run()
    assert results == []


@pytest.fixture
def window(qtbot, two_commits):
    from gitmgr.views.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win._repo_path = two_commits[0]
    return win


def test_selection_swaps_panel_once_diff_is_ready(qtbot, window, two_commits):
    repo_path, _a, b = two_commits
    window._on_commit_selected(_info(repo_path, b))
    detail = window._commit_detail
    # Nothing is blanked while the (fast) diff loads; the panel switches
    # to the new commit, files and all, in one step.
    assert detail.current_oid != b
    assert not detail._stats_label.text().startswith("Loading")
    qtbot.waitUntil(lambda: detail._file_model.rowCount() == 1, timeout=5000)
    assert detail.current_oid == b
    assert detail._diff_viewer._current_diff.new_path == "b.txt"
    assert window._pending_commit_oid is None


def test_slow_diff_shows_header_and_loading(qtbot, window, two_commits):
    repo_path, _a, b = two_commits
    window._on_commit_selected(_info(repo_path, b))
    window._show_pending_commit_loading()  # as if the delay timer fired
    detail = window._commit_detail
    assert detail.current_oid == b
    assert detail._stats_label.text().startswith("Loading")
    qtbot.waitUntil(lambda: detail._file_model.rowCount() == 1, timeout=5000)
    assert detail._diff_viewer._current_diff.new_path == "b.txt"


def test_revisited_commit_comes_from_cache(qtbot, window, two_commits, monkeypatch):
    repo_path, a, b = two_commits
    window._on_commit_selected(_info(repo_path, b))
    qtbot.waitUntil(lambda: window._pending_commit_oid is None, timeout=5000)
    window._on_commit_selected(_info(repo_path, a))
    qtbot.waitUntil(lambda: window._pending_commit_oid is None, timeout=5000)

    import gitmgr.views.main_window as mw

    def no_worker(*args, **kwargs):
        raise AssertionError("cached commit should not start a worker")

    monkeypatch.setattr(mw, "CommitDiffWorker", no_worker)
    window._on_commit_selected(_info(repo_path, b))  # synchronous from cache
    detail = window._commit_detail
    assert detail.current_oid == b
    assert detail._diff_viewer._current_diff.new_path == "b.txt"


def test_cache_is_bounded(qtbot, window):
    from gitmgr.constants import COMMIT_DIFF_CACHE_SIZE

    for i in range(COMMIT_DIFF_CACHE_SIZE + 5):
        window._pending_commit_oid = f"{i:040x}"
        window._pending_commit = None
        window._on_commit_diff_loaded({"oid": f"{i:040x}", "diffs": []})
    assert len(window._commit_diff_cache) == COMMIT_DIFF_CACHE_SIZE


def test_error_before_display_still_shows_commit(qtbot, window, two_commits):
    repo_path, _a, b = two_commits
    window._pending_commit_oid = b
    window._pending_commit = _info(repo_path, b)
    window._on_commit_diff_error(b, "boom", "Traceback")
    detail = window._commit_detail
    assert detail.current_oid == b
    assert detail._stats_label.text().startswith("Could not load")


def test_fast_reselection_ends_on_latest_commit(qtbot, window, two_commits):
    repo_path, a, b = two_commits
    window._on_commit_selected(_info(repo_path, a))
    window._on_commit_selected(_info(repo_path, b))
    detail = window._commit_detail
    qtbot.waitUntil(lambda: window._pending_commit_oid is None, timeout=5000)
    qtbot.wait(50)  # let any superseded result arrive
    assert detail.current_oid == b
    assert detail._diff_viewer._current_diff.new_path == "b.txt"


def test_stale_result_is_ignored(qtbot, window, two_commits):
    repo_path, a, b = two_commits
    window._commit_detail.display_commit(_info(repo_path, b), loading=True)
    window._pending_commit_oid = b
    window._on_commit_diff_loaded({"oid": a, "diffs": []})
    assert window._pending_commit_oid == b  # still waiting for b
    assert window._commit_detail._stats_label.text().startswith("Loading")


def test_error_clears_loading_and_reports(qtbot, window, two_commits):
    repo_path, _a, b = two_commits
    window._commit_detail.display_commit(_info(repo_path, b), loading=True)
    window._pending_commit_oid = b
    window._on_commit_diff_error(b, "boom", "Traceback")
    assert window._pending_commit_oid is None
    assert window._commit_detail._stats_label.text().startswith("Could not load")
    assert "boom" in window._error_indicator.errors[-1].message


def test_history_external_diff_opens_that_commits_versions(qtbot, window, two_commits, monkeypatch):
    from gitmgr.utils.settings import SettingsManager

    repo_path, _a, b = two_commits
    window._on_commit_selected(_info(repo_path, b))
    detail = window._commit_detail
    qtbot.waitUntil(lambda: detail._file_model.rowCount() == 1, timeout=5000)

    monkeypatch.setattr(SettingsManager, "external_diff_tool", property(lambda self: "meld"))
    calls = []
    monkeypatch.setattr(
        "gitmgr.core.external_tools.launch_diff_tool",
        lambda tool, old, new, **kw: calls.append((tool, old, new, kw)),
    )
    detail.diff_viewer._external_btn.click()
    assert len(calls) == 1
    tool, old, new, kw = calls[0]
    assert tool == "meld" and kw["file_name"] == "b.txt"
    assert b[:8] in kw["new_label"]
