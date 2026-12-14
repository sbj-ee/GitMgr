"""External diff and merge tool detection and launching."""

from __future__ import annotations

import os
import shutil
import subprocess
from gitmgr.core import subprocess_env
from gitmgr.core.external_launch import LaunchedTool, launch
import sys
import tempfile
from dataclasses import dataclass

import pygit2
from loguru import logger

from gitmgr.core.exceptions import ExternalToolError

# Known diff/merge tools by platform
_KNOWN_DIFF_TOOLS = {
    "darwin": ["opendiff", "ksdiff", "bcomp", "meld", "kdiff3"],
    "linux": ["meld", "kdiff3", "bcompare", "diffuse", "kompare", "code"],
}

_KNOWN_MERGE_TOOLS = {
    "darwin": ["opendiff", "ksdiff", "bcomp", "meld", "kdiff3"],
    "linux": ["meld", "kdiff3", "bcompare"],
}

# VS Code is a diff tool only with --diff; without it, it opens two tabs.
_KNOWN_DIFF_TOOLS["darwin"] = _KNOWN_DIFF_TOOLS["darwin"] + ["code"]


def _platform_key() -> str:
    return "darwin" if sys.platform == "darwin" else "linux"


# Apps opened from the macOS Dock or Finder get a minimal PATH
# (/usr/bin:/bin:/usr/sbin:/sbin), so tools installed with Homebrew or
# MacPorts, or living inside app bundles, are not found by name alone.
_MAC_EXTRA_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/opt/local/bin")
_MAC_APP_BUNDLE_TOOLS = {
    "meld": ("Meld.app/Contents/MacOS/Meld",),
    "code": ("Visual Studio Code.app/Contents/Resources/app/bin/code",),
    "bcomp": ("Beyond Compare.app/Contents/MacOS/bcomp",),
    "ksdiff": ("Kaleidoscope.app/Contents/Resources/bin/ksdiff",),
    "kdiff3": ("kdiff3.app/Contents/MacOS/kdiff3",),
}


def _is_executable(path: str) -> bool:
    return os.path.isfile(path) and os.access(path, os.X_OK)


def resolve_tool_path(tool: str) -> str | None:
    """Resolve a tool command name or executable path."""
    if not tool:
        return None
    if _is_executable(tool):
        return tool
    found = shutil.which(tool)
    if found or sys.platform != "darwin" or os.sep in tool:
        return found
    for folder in _MAC_EXTRA_DIRS:
        candidate = os.path.join(folder, tool)
        if _is_executable(candidate):
            return candidate
    for apps in ("/Applications", os.path.expanduser("~/Applications")):
        for rel in _MAC_APP_BUNDLE_TOOLS.get(tool, ()):
            candidate = os.path.join(apps, rel)
            if _is_executable(candidate):
                return candidate
    return None


def detect_diff_tools() -> list[str]:
    """Scan PATH for known diff tools.

    Returns list of tool command names found on the system.
    """
    tools = _KNOWN_DIFF_TOOLS.get(_platform_key(), [])
    return [tool for tool in tools if resolve_tool_path(tool)]


def detect_merge_tools() -> list[str]:
    """Scan PATH for known merge tools.

    Returns list of tool command names found on the system.
    """
    tools = _KNOWN_MERGE_TOOLS.get(_platform_key(), [])
    return [tool for tool in tools if resolve_tool_path(tool)]


@dataclass(frozen=True)
class FileVersions:
    """The two sides of a file diff, ready to hand to an external tool."""

    old_content: bytes
    new_content: bytes
    old_label: str
    new_label: str
    file_name: str


def _blob_at(repo: pygit2.Repository, tree: pygit2.Tree | None, path: str | None) -> bytes:
    if tree is None or not path:
        return b""
    try:
        return repo[tree[path].id].data
    except (KeyError, AttributeError):
        return b""


def file_versions(
    repo: pygit2.Repository,
    old_path: str | None,
    new_path: str | None,
    *,
    staged: bool = False,
    commit_oid: str | None = None,
    compare: tuple[str, str] | None = None,
) -> FileVersions:
    """Read the two versions of a file that a diff view is showing.

    - commit_oid: the commit's first parent vs the commit (History).
    - compare: commit A vs commit B (Compare Commits).
    - staged: HEAD vs the index (staged changes).
    - otherwise: the index vs the working tree (unstaged changes).
    Missing sides (added or deleted files) are empty.
    """
    old_path = old_path or new_path
    new_path = new_path or old_path
    if not new_path:
        raise ExternalToolError("No file selected")

    def tree_of(oid: str) -> pygit2.Tree:
        commit = repo.get(oid)
        if not isinstance(commit, pygit2.Commit):
            raise ExternalToolError(f"Commit not found: {oid}")
        return commit.tree

    def head_tree() -> pygit2.Tree | None:
        try:
            return repo.head.peel(pygit2.Commit).tree
        except (pygit2.GitError, KeyError):
            return None  # Unborn branch

    if commit_oid:
        commit = repo.get(commit_oid)
        if not isinstance(commit, pygit2.Commit):
            raise ExternalToolError(f"Commit not found: {commit_oid}")
        parent = commit.parents[0] if commit.parents else None
        old = _blob_at(repo, parent.tree if parent else None, old_path)
        new = _blob_at(repo, commit.tree, new_path)
        old_label = f"{old_path} @ {str(parent.id)[:8]}" if parent else f"{old_path} (none)"
        new_label = f"{new_path} @ {commit_oid[:8]}"
    elif compare:
        a, b = compare
        old = _blob_at(repo, tree_of(a), old_path)
        new = _blob_at(repo, tree_of(b), new_path)
        old_label, new_label = f"{old_path} @ {a[:8]}", f"{new_path} @ {b[:8]}"
    elif staged:
        old = _blob_at(repo, head_tree(), old_path)
        new = _index_blob(repo, new_path)
        old_label, new_label = f"{old_path} (HEAD)", f"{new_path} (staged)"
    else:
        old = _index_blob(repo, old_path)
        if not old:
            old = _blob_at(repo, head_tree(), old_path)
        full = os.path.join(repo.workdir or "", new_path)
        try:
            with open(full, "rb") as f:
                new = f.read()
        except OSError:
            new = b""
        old_label, new_label = f"{old_path} (staged)", f"{new_path} (working copy)"
    return FileVersions(old, new, old_label, new_label, os.path.basename(new_path))


def _index_blob(repo: pygit2.Repository, path: str | None) -> bytes:
    if not path:
        return b""
    try:
        repo.index.read()
        entry = repo.index[path]
        return repo[entry.id].data
    except (KeyError, pygit2.GitError):
        return b""


def _diff_command(tool_path: str, old_file: str, new_file: str,
                  old_label: str, new_label: str) -> list[str]:
    """Command line for a diff tool, with labels where it supports them."""
    name = os.path.basename(tool_path).lower()
    if name.startswith("meld"):
        return [tool_path, "--label", old_label, "--label", new_label,
                old_file, new_file]
    if name in ("code", "code.cmd", "code-insiders", "codium"):
        return [tool_path, "--diff", old_file, new_file]
    if name.startswith("kdiff3"):
        return [tool_path, "--L1", old_label, "--L2", new_label,
                old_file, new_file]
    return [tool_path, old_file, new_file]


def _safe_file_name(name: str) -> str:
    name = name.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name if name not in ("", ".", "..") else "file"


def launch_diff_tool(
    tool: str,
    old_content: bytes,
    new_content: bytes,
    old_label: str = "old",
    new_label: str = "new",
    file_name: str | None = None,
) -> LaunchedTool:
    """Write temp files and launch an external diff tool.

    The two versions go in separate temp folders under the same file name
    (so tools pick the right syntax highlighting); labels may contain
    paths and are shown by tools that support them.

    Returns the launched tool (process + captured stderr).
    Temp files are left for the tool to read (cleaned up on app exit).
    """
    tool_path = resolve_tool_path(tool)
    if not tool_path:
        raise ExternalToolError(f"Diff tool not found: {tool}")

    tmp_dir = tempfile.mkdtemp(prefix="gitmgr_diff_")
    if file_name:
        old_name = new_name = _safe_file_name(file_name)
    else:
        old_name, new_name = _safe_file_name(old_label), _safe_file_name(new_label)
    old_dir = os.path.join(tmp_dir, "a")
    new_dir = os.path.join(tmp_dir, "b")
    os.makedirs(old_dir)
    os.makedirs(new_dir)
    old_file = os.path.join(old_dir, old_name)
    new_file = os.path.join(new_dir, new_name)

    with open(old_file, "wb") as f:
        f.write(old_content)
    with open(new_file, "wb") as f:
        f.write(new_content)

    try:
        proc = launch(
            _diff_command(tool_path, old_file, new_file, old_label, new_label),
            f"Diff tool '{tool}'",
            start_new_session=True,
        )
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
) -> LaunchedTool:
    """Write temp files and launch an external merge tool.

    The merge tool writes its result to output_path.
    Returns the launched tool (process + captured stderr).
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
        proc = launch(
            [tool_path, ours_file, base_file, theirs_file, output_path],
            f"Merge tool '{tool}'",
            start_new_session=True,
        )
        logger.info("Launched merge tool: {}", tool)
        return proc
    except OSError as exc:
        raise ExternalToolError(f"Failed to launch {tool}: {exc}") from exc
