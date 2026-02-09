"""Tests for external editor detection and launch."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from gitmgr.core.editor_ops import (
    _build_editor_command,
    detect_editor,
    open_in_editor,
)


def test_detect_editor_from_visual_env():
    """$VISUAL env var takes priority."""
    with patch.dict("os.environ", {"VISUAL": "/usr/bin/my-editor"}, clear=False):
        assert detect_editor() == "/usr/bin/my-editor"


def test_build_command_vscode():
    """VS Code uses --goto flag for line numbers."""
    cmd = _build_editor_command("code", "/tmp/test.py", 42)
    assert cmd == ["code", "--goto", "/tmp/test.py:42"]


def test_build_command_vim():
    """Vim uses +line for line numbers."""
    cmd = _build_editor_command("vim", "/tmp/test.py", 10)
    assert cmd == ["vim", "+10", "/tmp/test.py"]


def test_open_raises_if_no_editor():
    """open_in_editor raises RuntimeError if no editor found."""
    with patch.dict("os.environ", {}, clear=True):
        with patch("gitmgr.core.editor_ops.shutil.which", return_value=None):
            with pytest.raises(RuntimeError, match="No text editor found"):
                open_in_editor("/tmp/test.py")
