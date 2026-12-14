"""Tests for git config collection."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from gitmgr.core.git_config_ops import collect_git_config_info
from gitmgr.core.exceptions import GitMgrError


def _run_side_effect(cmd, **kwargs):
    if cmd[1:2] == ["--version"]:
        return _result(0, "git version 2.43.0\n")
    if cmd[1:5] == ["config", "--global", "--list", "--show-origin"]:
        return _result(
            0,
            "file:/home/user/.gitconfig\tuser.name=Alice\n"
            "file:/home/user/.gitconfig\tuser.email=alice@example.com\n",
        )
    if cmd[1:6] == ["-C", "/repo", "config", "--list", "--show-origin"]:
        return _result(
            0,
            "file:/home/user/.gitconfig\tuser.name=Alice\n"
            "file:/repo/.git/config\tuser.email=work@example.com\n",
        )
    if cmd[1:6] == ["-C", "/repo", "config", "--show-origin", "--get"]:
        key = cmd[6]
        values = {
            "user.name": "file:/home/user/.gitconfig\tAlice",
            "user.email": "file:/repo/.git/config\twork@example.com",
        }
        if key in values:
            return _result(0, values[key] + "\n")
        return _result(1, "")
    if cmd[1:5] == ["config", "--list", "--show-origin"]:
        return _result(
            0,
            "file:/home/user/.gitconfig\tuser.name=Alice\n"
            "file:/home/user/.gitconfig\tuser.email=alice@example.com\n",
        )
    if cmd[1:5] == ["rev-parse", "--git-path", "config"]:
        return _result(0, ".git/config\n")
    if cmd[1:4] == ["config", "--show-origin", "--get"]:
        key = cmd[4]
        values = {
            "user.name": "file:/home/user/.gitconfig\tAlice",
            "user.email": "file:/home/user/.gitconfig\talice@example.com",
        }
        if key in values:
            return _result(0, values[key] + "\n")
        return _result(1, "")

    raise AssertionError(f"Unexpected git command: {cmd}")


def _result(returncode: int, stdout: str = "", stderr: str = ""):
    class Result:
        pass

    result = Result()
    result.returncode = returncode
    result.stdout = stdout
    result.stderr = stderr
    return result


@patch("gitmgr.core.git_config_ops.subprocess_env.run", side_effect=_run_side_effect)
def test_collect_git_config_info_global(mock_run):
    info = collect_git_config_info()

    assert info.git_version == "git version 2.43.0"
    assert info.global_config_path == "/home/user/.gitconfig"
    assert info.repo_path is None
    assert info.summary_entries[0].key == "user.name"
    assert info.summary_entries[0].value == "Alice"
    assert info.summary_entries[0].origin == "/home/user/.gitconfig"
    assert len(info.all_entries) == 2


@patch("gitmgr.core.git_config_ops.subprocess_env.run", side_effect=_run_side_effect)
def test_collect_git_config_info_with_repo(mock_run):
    info = collect_git_config_info("/repo")

    assert info.repo_path == "/repo"
    assert info.local_config_path == "/repo/.git/config"
    email_entry = next(e for e in info.summary_entries if e.key == "user.email")
    assert email_entry.value == "work@example.com"
    assert email_entry.origin == "/repo/.git/config"


@patch(
    "gitmgr.core.git_config_ops.subprocess_env.run",
    side_effect=FileNotFoundError("git"),
)
def test_collect_git_config_info_git_missing(mock_run):
    with pytest.raises(GitMgrError, match="git not found"):
        collect_git_config_info()
