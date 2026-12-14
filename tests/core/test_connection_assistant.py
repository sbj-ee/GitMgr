"""Tests for GitHub connection helpers and assistant."""

from __future__ import annotations

from unittest.mock import patch

from gitmgr.core.credentials import (
    check_git_remote_access,
    check_ssh_connection,
    extract_host,
    get_gh_auth_status,
    is_authentication_error,
    is_https_url,
    is_ssh_authentication_error,
    is_ssh_url,
)
from gitmgr.views.connection_assistant_dialog import ConnectionAssistantDialog


class TestUrlHelpers:
    def test_is_ssh_url(self):
        assert is_ssh_url("git@github.com:user/repo.git")
        assert is_ssh_url("ssh://git@github.com/user/repo.git")
        assert not is_ssh_url("https://github.com/user/repo.git")

    def test_is_https_url(self):
        assert is_https_url("https://github.com/user/repo.git")
        assert not is_https_url("git@github.com:user/repo.git")

    def test_extract_host_alias(self):
        assert extract_host("git@github.com:user/repo.git") == "github.com"


class TestAuthErrorDetection:
    def test_https_auth_error(self):
        assert is_authentication_error("HTTP 401 Unauthorized")

    def test_ssh_auth_error(self):
        msg = "Permission denied (publickey)."
        assert is_authentication_error(msg)
        assert is_ssh_authentication_error(msg)

    def test_non_auth_error(self):
        assert not is_authentication_error("Could not resolve host")


class TestConnectionChecks:
    def test_ssh_success_message(self):
        with patch("gitmgr.core.credentials.subprocess_env.run") as mock_run:
            mock_run.return_value.returncode = 1
            mock_run.return_value.stdout = ""
            mock_run.return_value.stderr = (
                "Hi user! You've successfully authenticated, but GitHub "
                "does not provide shell access."
            )
            ok, message = check_ssh_connection("github.com")
        assert ok
        assert "successfully authenticated" in message.lower()

    def test_git_remote_access_success(self):
        with patch("gitmgr.core.credentials.subprocess_env.run") as mock_run:
            mock_run.return_value.returncode = 0
            mock_run.return_value.stdout = "abc123\tHEAD\n"
            mock_run.return_value.stderr = ""
            ok, message = check_git_remote_access(
                "https://github.com/user/private.git"
            )
        assert ok
        assert "verified" in message.lower()

    def test_get_gh_auth_status_not_installed(self):
        with patch("shutil.which", return_value=None):
            status = get_gh_auth_status()
        assert status["available"] is False
        assert status["authenticated"] is False


def test_connection_assistant_dialog(qtbot):
    dialog = ConnectionAssistantDialog(
        host="github.com",
        remote_url="git@github.com:user/private.git",
        focus="ssh",
    )
    qtbot.addWidget(dialog)
    assert dialog._should_show_ssh() is True
    assert dialog._should_show_https() is False
