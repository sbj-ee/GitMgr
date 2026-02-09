"""Tests for SyncWorker."""

from unittest.mock import MagicMock, patch

import pytest


class TestSyncWorker:
    """Tests for pull+push sync worker (test _execute directly)."""

    @patch("gitmgr.workers.sync_worker.RemoteEngine")
    @patch("gitmgr.workers.sync_worker.pygit2.Repository")
    def test_sync_worker_pull_then_push(self, mock_repo_cls, mock_engine_cls):
        """Test successful sync: pull returns up_to_date, then push succeeds."""
        from gitmgr.workers.sync_worker import SyncWorker

        mock_repo = MagicMock()
        mock_repo_cls.return_value = mock_repo

        mock_engine = MagicMock()
        mock_engine_cls.return_value = mock_engine

        mock_engine.pull.return_value = {"merge": "up_to_date"}
        mock_engine.push.return_value = {"status": "success"}

        worker = SyncWorker("/fake/repo", "origin")
        # Mock the signals to avoid Qt requirement
        worker.signals = MagicMock()
        result = worker._execute()

        assert mock_engine.pull.called
        assert mock_engine.push.called

        assert result["phase"] == "complete"
        assert result["pull"]["merge"] == "up_to_date"
        assert result["push"]["status"] == "success"

    @patch("gitmgr.workers.sync_worker.RemoteEngine")
    @patch("gitmgr.workers.sync_worker.pygit2.Repository")
    def test_sync_worker_pull_conflicts_stops(self, mock_repo_cls, mock_engine_cls):
        """Test that conflicts in pull prevent push from running."""
        from gitmgr.workers.sync_worker import SyncWorker

        mock_repo = MagicMock()
        mock_repo_cls.return_value = mock_repo

        mock_engine = MagicMock()
        mock_engine_cls.return_value = mock_engine

        mock_engine.pull.return_value = {"merge": "conflicts", "files": ["file.txt"]}

        worker = SyncWorker("/fake/repo", "origin")
        worker.signals = MagicMock()
        result = worker._execute()

        assert mock_engine.pull.called
        assert not mock_engine.push.called

        assert result["phase"] == "pull"
        assert result["result"]["merge"] == "conflicts"

    @patch("gitmgr.workers.sync_worker.RemoteEngine")
    @patch("gitmgr.workers.sync_worker.pygit2.Repository")
    def test_sync_worker_calls_message_callback(self, mock_repo_cls, mock_engine_cls):
        """Test that _on_message is called during execution."""
        from gitmgr.workers.sync_worker import SyncWorker

        mock_repo = MagicMock()
        mock_repo_cls.return_value = mock_repo

        mock_engine = MagicMock()
        mock_engine_cls.return_value = mock_engine

        mock_engine.pull.return_value = {"merge": "up_to_date"}
        mock_engine.push.return_value = {"status": "success"}

        worker = SyncWorker("/fake/repo", "origin")
        worker.signals = MagicMock()
        worker._execute()

        # Verify message signals were emitted (Pulling... and Pushing...)
        assert worker.signals.message.emit.call_count >= 2
