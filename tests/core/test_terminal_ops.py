"""Tests for terminal operations."""

from __future__ import annotations

import platform
from unittest.mock import patch

import pytest

from gitmgr.core.terminal_ops import open_terminal


def test_open_terminal_callable():
    """open_terminal is a callable function."""
    assert callable(open_terminal)


@patch("gitmgr.core.terminal_ops.subprocess_env.popen")
def test_open_terminal_macos(mock_popen):
    """open_terminal uses Terminal.app on macOS."""
    with patch("gitmgr.core.terminal_ops.platform.system", return_value="Darwin"):
        open_terminal("/tmp/test")
    mock_popen.assert_called_once()
    assert mock_popen.call_args[0][0] == ["open", "-a", "Terminal", "/tmp/test"]
