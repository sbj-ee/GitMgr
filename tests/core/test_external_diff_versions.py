"""External Diff opens the right two versions, with any tool, on any OS."""

import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pygit2
import pytest

from gitmgr.core import external_tools
from gitmgr.core.exceptions import ExternalToolError
from gitmgr.core.external_tools import _diff_command, file_versions, launch_diff_tool


@pytest.fixture(autouse=True)
def _temp_files_in_tmp_path(tmp_path, monkeypatch):
    """Keep the launcher's temp folders out of the real /tmp."""
    import tempfile

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


SIG = pygit2.Signature("T", "t@example.com")


@pytest.fixture
def history(temp_repo):
    """Two commits changing src/pkg/app.py, then staged and unstaged edits."""
    repo = pygit2.Repository(temp_repo)
    path = Path(temp_repo, "src", "pkg", "app.py")
    path.parent.mkdir(parents=True)
    oids = []
    for text in (b"v1\n", b"v2\n"):
        path.write_bytes(text)
        repo.index.add("src/pkg/app.py")
        repo.index.write()
        oids.append(str(repo.create_commit(
            "HEAD", SIG, SIG, "edit", repo.index.write_tree(), [repo.head.target])))
    path.write_bytes(b"staged\n")
    repo.index.add("src/pkg/app.py")
    repo.index.write()
    path.write_bytes(b"working\n")
    return repo, oids


P = "src/pkg/app.py"


def test_commit_compares_parent_and_commit(history):
    repo, (c1, c2) = history
    v = file_versions(repo, P, P, commit_oid=c2)
    assert (v.old_content, v.new_content) == (b"v1\n", b"v2\n")
    assert c2[:8] in v.new_label and c1[:8] in v.old_label and v.file_name == "app.py"


def test_root_commit_old_side_is_empty(history, temp_repo):
    repo, (c1, _c2) = history
    v = file_versions(repo, P, P, commit_oid=c1)
    assert (v.old_content, v.new_content) == (b"", b"v1\n")


def test_compare_two_commits(history):
    repo, (c1, c2) = history
    v = file_versions(repo, P, P, compare=(c1, c2))
    assert (v.old_content, v.new_content) == (b"v1\n", b"v2\n")


def test_staged_compares_head_and_index(history):
    repo, _ = history
    v = file_versions(repo, P, P, staged=True)
    assert (v.old_content, v.new_content) == (b"v2\n", b"staged\n")


def test_unstaged_compares_index_and_working_copy(history):
    repo, _ = history
    v = file_versions(repo, P, P)
    assert (v.old_content, v.new_content) == (b"staged\n", b"working\n")


def test_unknown_commit_raises(history):
    repo, _ = history
    with pytest.raises(ExternalToolError):
        file_versions(repo, P, P, commit_oid="0" * 40)


def test_file_in_subfolder_launches(tmp_path):
    """Labels with slashes used to become temp paths that didn't exist."""
    with patch("gitmgr.core.external_tools.shutil.which", return_value="/usr/bin/meld"), \
            patch("gitmgr.core.external_launch.subprocess_env.popen", return_value=MagicMock()) as popen:
        launch_diff_tool("meld", b"a", b"b", old_label="src/pkg/app.py @ 1234",
                         new_label="src/pkg/app.py @ 5678", file_name="app.py")
    args = popen.call_args[0][0]
    old_file, new_file = args[-2], args[-1]
    assert os.path.basename(old_file) == os.path.basename(new_file) == "app.py"
    assert old_file != new_file
    assert Path(old_file).read_bytes() == b"a" and Path(new_file).read_bytes() == b"b"
    assert "src/pkg/app.py @ 1234" in args


@pytest.mark.parametrize("tool, expected", [
    ("/usr/bin/meld", ["--label", "L", "--label", "R", "o", "n"]),
    ("/Applications/Meld.app/Contents/MacOS/Meld", ["--label", "L", "--label", "R", "o", "n"]),
    ("/usr/local/bin/code", ["--diff", "o", "n"]),
    ("/usr/bin/kdiff3", ["--L1", "L", "--L2", "R", "o", "n"]),
    ("/usr/bin/opendiff", ["o", "n"]),
    ("/usr/local/bin/bcomp", ["o", "n"]),
])
def test_diff_command_per_tool(tool, expected):
    assert _diff_command(tool, "o", "n", "L", "R")[1:] == expected


def _make_exe(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)


def test_mac_finds_tool_in_user_app_bundle(tmp_path, monkeypatch):
    exe = tmp_path / "Applications" / "Meld.app" / "Contents" / "MacOS" / "Meld"
    _make_exe(exe)
    monkeypatch.setattr(external_tools.sys, "platform", "darwin")
    monkeypatch.setattr(external_tools.shutil, "which", lambda _t: None)
    monkeypatch.setattr(external_tools, "_MAC_EXTRA_DIRS", ())
    monkeypatch.setattr(external_tools.os.path, "expanduser",
                        lambda p: p.replace("~", str(tmp_path)))
    assert external_tools.resolve_tool_path("meld") == str(exe)
    assert "meld" in external_tools.detect_diff_tools()


def test_mac_finds_homebrew_tool_outside_dock_path(tmp_path, monkeypatch):
    exe = tmp_path / "brew" / "bin" / "code"
    _make_exe(exe)
    monkeypatch.setattr(external_tools.sys, "platform", "darwin")
    monkeypatch.setattr(external_tools.shutil, "which", lambda _t: None)
    monkeypatch.setattr(external_tools, "_MAC_EXTRA_DIRS", (str(exe.parent),))
    assert external_tools.resolve_tool_path("code") == str(exe)


def test_linux_does_not_search_mac_locations(monkeypatch):
    monkeypatch.setattr(external_tools.sys, "platform", "linux")
    monkeypatch.setattr(external_tools.shutil, "which", lambda _t: None)
    assert external_tools.resolve_tool_path("meld") is None
