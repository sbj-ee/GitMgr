"""Tests for multi-window management."""

from unittest.mock import MagicMock, patch

from gitmgr.app import GitMgrApp


class TestGitMgrApp:
    """Tests for the application-level window manager."""

    def test_window_tracking(self):
        """Test window tracking add/remove."""
        mgr = GitMgrApp()
        assert mgr.window_count == 0

        # Simulate window tracking without creating real MainWindow
        sentinel = object()
        mgr._windows.append(sentinel)
        assert mgr.window_count == 1

        mgr.remove_window(sentinel)
        assert mgr.window_count == 0

    def test_remove_nonexistent_window(self):
        """Test removing a window not in list doesn't crash."""
        mgr = GitMgrApp()
        mgr.remove_window(None)  # Should not raise
        assert mgr.window_count == 0

    def test_multiple_windows_tracking(self):
        """Test tracking multiple windows."""
        mgr = GitMgrApp()
        w1 = object()
        w2 = object()
        w3 = object()
        mgr._windows.extend([w1, w2, w3])
        assert mgr.window_count == 3

        mgr.remove_window(w2)
        assert mgr.window_count == 2
        assert w2 not in mgr._windows

    @patch("gitmgr.views.main_window.MainWindow")
    def test_create_window(self, mock_mw_cls):
        """Test create_window creates and tracks a MainWindow."""
        mgr = GitMgrApp()
        mock_mw_cls.return_value = MagicMock()

        window = mgr.create_window()
        assert window is not None
        assert mgr.window_count == 1
        mock_mw_cls.assert_called_once_with(app=mgr)
