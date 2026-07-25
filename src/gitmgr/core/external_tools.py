"""External diff and merge tool detection and launching."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

from loguru import logger

from gitmgr.core.exceptions import ExternalToolError

# Known diff/merge tools by platform
_KNOWN_DIFF_TOOLS = {
    "darwin": ["opendiff", "ksdiff", "bcomp", "meld", "kdiff3"],
    "linux": ["meld", "kdiff3", "bcompare", "diffuse", "kompare"],
}

_KNOWN_MERGE_TOOLS = {
    "darwin": ["opendiff", "ksdiff", "bcomp", "meld", "kdiff3"],
    "linux": ["meld", "kdiff3", "bcompare"],
}


def _platform_key() -> str:
    return "darwin" if sys.platform == "darwin" else "linux"


def resolve_tool_path(tool: str) -> str | None:
    """Resolve a tool command name or executable path."""
    if not tool:
        return None
    if os.path.isfile(tool) and os.access(tool, os.X_OK):
        return tool
    return shutil.which(tool)


def detect_diff_tools() -> list[str]:
    """Scan PATH for known diff tools.

    Returns list of tool command names found on the system.
    """
    tools = _KNOWN_DIFF_TOOLS.get(_platform_key(), [])
    found = []
    for tool in tools:
        if shutil.which(tool):
            found.append(tool)
    return found


def detect_merge_tools() -> list[str]:
    """Scan PATH for known merge tools.

    Returns list of tool command names found on the system.
    """
    tools = _KNOWN_MERGE_TOOLS.get(_platform_key(), [])
    found = []
    for tool in tools:
        if shutil.which(tool):
            found.append(tool)
    return found


def launch_diff_tool(
    tool: str,
    old_content: bytes,
    new_content: bytes,
    old_label: str = "old",
    new_label: str = "new",
) -> subprocess.Popen:
    """Write temp files and launch an external diff tool.

    Returns the Popen handle. Caller should monitor or wait on it.
    Temp files are left for the tool to read (cleaned up on app exit).
    """
    tool_path = resolve_tool_path(tool)
    if not tool_path:
        raise ExternalToolError(f"Diff tool not found: {tool}")

    tmp_dir = tempfile.mkdtemp(prefix="gitmgr_diff_")

    old_file = os.path.join(tmp_dir, old_label)
    new_file = os.path.join(tmp_dir, new_label)

    with open(old_file, "wb") as f:
        f.write(old_content)
    with open(new_file, "wb") as f:
        f.write(new_content)

    try:
        proc = subprocess.Popen([tool_path, old_file, new_file])
        logger.info("Launched diff tool: {} ({} vs {})", tool, old_label, new_label)
        return proc
    except OSError as exc:
        raise ExternalToolError(f"Failed to launch {tool}: {exc}") from exc


def launch_merge_tool(
    tool: str,
    base_content: bytes,
    ours_content: bytes,
    theirs_content: bytes,
    output_path: str,
) -> subprocess.Popen:
    """Write temp files and launch an external merge tool.

    The merge tool writes its result to output_path.
    Returns the Popen handle.
    """
    tool_path = resolve_tool_path(tool)
    if not tool_path:
        raise ExternalToolError(f"Merge tool not found: {tool}")

    tmp_dir = tempfile.mkdtemp(prefix="gitmgr_merge_")

    base_file = os.path.join(tmp_dir, "BASE")
    ours_file = os.path.join(tmp_dir, "LOCAL")
    theirs_file = os.path.join(tmp_dir, "REMOTE")

    with open(base_file, "wb") as f:
        f.write(base_content)
    with open(ours_file, "wb") as f:
        f.write(ours_content)
    with open(theirs_file, "wb") as f:
        f.write(theirs_content)

    try:
        proc = subprocess.Popen(
            [tool_path, ours_file, base_file, theirs_file, output_path]
        )
        logger.info("Launched merge tool: {}", tool)
        return proc
    except OSError as exc:
        raise ExternalToolError(f"Failed to launch {tool}: {exc}") from exc
