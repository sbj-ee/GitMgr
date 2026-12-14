"""External editor detection and launch."""

from __future__ import annotations

import os
import shutil
import subprocess
from gitmgr.core import subprocess_env
from gitmgr.core.external_launch import LaunchedTool, launch
from typing import Optional

from loguru import logger


def detect_editor() -> Optional[str]:
    """Detect available text editor.

    Checks in order:
    1. $VISUAL environment variable
    2. $EDITOR environment variable
    3. Known editors in PATH (code, subl, atom, gedit, nano, vim, vi)

    Returns editor command string or None.
    """
    for env_var in ("VISUAL", "EDITOR"):
        editor = os.environ.get(env_var)
        if editor:
            return editor

    known = ["code", "subl", "atom", "gedit", "nano", "vim", "vi"]
    for cmd in known:
        if shutil.which(cmd):
            return cmd

    return None


def open_in_editor(
    file_path: str,
    line_number: Optional[int] = None,
    editor: Optional[str] = None,
) -> LaunchedTool:
    """Open a file in an external editor.

    Args:
        file_path: Absolute path to the file.
        line_number: Optional line number to jump to.
        editor: Editor command (auto-detected if None).

    Raises:
        RuntimeError: If no editor is available or launch fails.
    """
    if editor is None:
        editor = detect_editor()

    if not editor:
        raise RuntimeError(
            "No text editor found. Set $VISUAL or $EDITOR environment variable."
        )

    cmd = _build_editor_command(editor, file_path, line_number)

    try:
        tool = launch(cmd, f"Editor '{editor}'", start_new_session=True)
        logger.info("Opened {} in editor: {}", file_path, editor)
        return tool
    except Exception as exc:
        raise RuntimeError(f"Failed to launch editor '{editor}': {exc}") from exc


def _build_editor_command(
    editor: str,
    file_path: str,
    line_number: Optional[int],
) -> list[str]:
    """Build editor command with line number support."""
    base = os.path.basename(editor).lower()

    # VS Code: code --goto file:line
    if "code" in base:
        if line_number:
            return [editor, "--goto", f"{file_path}:{line_number}"]
        return [editor, file_path]

    # Sublime: subl file:line
    if "subl" in base:
        if line_number:
            return [editor, f"{file_path}:{line_number}"]
        return [editor, file_path]

    # Vim/Neovim: vim +line file
    if base in ("vim", "vi", "nvim"):
        if line_number:
            return [editor, f"+{line_number}", file_path]
        return [editor, file_path]

    # Nano: nano +line file
    if "nano" in base:
        if line_number:
            return [editor, f"+{line_number}", file_path]
        return [editor, file_path]

    # Default: just pass file path
    return [editor, file_path]
