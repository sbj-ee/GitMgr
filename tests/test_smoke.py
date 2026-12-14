"""Tests for the pygit2 compat shim and the release-bundle smoke test."""

from __future__ import annotations

import pygit2
import pytest

from gitmgr.core.datatypes import RepositoryState
from gitmgr.core.pygit2_compat import REPOSITORY_STATE_NONE, repository_state
from gitmgr.core.repository import _PYGIT2_STATE_MAP


def test_repository_state_constants_resolve():
    """Every state GitMgr maps must resolve on the installed pygit2."""
    assert REPOSITORY_STATE_NONE == 0
    assert repository_state("MERGE") != REPOSITORY_STATE_NONE
    assert _PYGIT2_STATE_MAP[REPOSITORY_STATE_NONE] is RepositoryState.NORMAL
    assert len(_PYGIT2_STATE_MAP) >= 10


def test_repository_state_matches_live_repo(temp_repo):
    repo = pygit2.Repository(temp_repo)
    assert repo.state() == REPOSITORY_STATE_NONE


@pytest.fixture(autouse=True)
def _no_recent_repos(monkeypatch):
    """Keep the shared QSettings clean (other view tests assume no recents)."""
    from gitmgr.views.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_add_recent_repo", lambda self, path: None)


def test_smoke_test_opens_repo(qapp, temp_repo, capsys, monkeypatch,
                              discard_smoke_windows):
    from gitmgr.app import GitMgrApp
    from gitmgr.smoke import run_smoke_test

    monkeypatch.setattr("sys.excepthook", __import__("sys").__excepthook__)
    mgr = GitMgrApp()
    discard_smoke_windows.append(mgr)
    assert run_smoke_test(qapp, mgr, temp_repo) == 0
    assert "SMOKE TEST OK" in capsys.readouterr().out


def test_smoke_test_fails_on_missing_repo(qapp, tmp_path, monkeypatch,
                                         discard_smoke_windows):
    from unittest import mock

    from gitmgr.app import GitMgrApp
    from gitmgr.smoke import run_smoke_test

    monkeypatch.setattr("sys.excepthook", __import__("sys").__excepthook__)
    mgr = GitMgrApp()
    discard_smoke_windows.append(mgr)
    # open_repository shows a modal warning for non-repos; stub it out.
    with mock.patch("gitmgr.views.main_window.QMessageBox.warning"):
        assert run_smoke_test(qapp, mgr, str(tmp_path / "nope")) == 1


@pytest.fixture
def discard_smoke_windows(qapp):
    """run_smoke_test leaves its main window open on purpose (closing it would
    save the session's open tabs to QSettings). In-process that window stays
    alive and visible, and a later QApplication.closeAllWindows() (the
    updater's restart) would close it and persist the smoke repo in
    open_tabs, so later MainWindow tests would restore it. Destroy the
    windows without closeEvent instead.
    """
    managers = []
    yield managers
    from PySide6.QtCore import QCoreApplication, QEvent

    for mgr in managers:
        for window in list(mgr._windows):
            window.hide()
            window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
