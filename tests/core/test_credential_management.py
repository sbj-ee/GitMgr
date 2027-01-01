"""Tests for credential storage, removal, and testing functions."""

import subprocess
import urllib.error
from unittest.mock import MagicMock, patch

from gitmgr.core.credentials import (
    get_stored_credential,
    git_credential_approve,
    git_credential_reject,
    verify_credential,
)


class TestGitCredentialApprove:
    def test_approve_success(self):
        with patch("gitmgr.core.credentials.subprocess_env.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            result = git_credential_approve("github.com", "user", "token123")
            assert result is True
            mock_run.assert_called_once()
            call_args = mock_run.call_args
            assert call_args[0][0] == ["git", "credential", "approve"]
            assert "username=user" in call_args[1]["input"]
            assert "password=token123" in call_args[1]["input"]
            assert "host=github.com" in call_args[1]["input"]

    def test_approve_failure(self):
        with patch("gitmgr.core.credentials.subprocess_env.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1)
            result = git_credential_approve("github.com", "user", "token123")
            assert result is False

    def test_approve_timeout(self):
        with patch("gitmgr.core.credentials.subprocess_env.run") as mock_run:
            mock_run.side_effect = subprocess.TimeoutExpired(cmd="git", timeout=10)
            result = git_credential_approve("github.com", "user", "token123")
            assert result is False

    def test_approve_git_not_found(self):
        with patch("gitmgr.core.credentials.subprocess_env.run") as mock_run:
            mock_run.side_effect = FileNotFoundError()
            result = git_credential_approve("github.com", "user", "token123")
            assert result is False


class TestGitCredentialReject:
    def test_reject_success(self):
        with patch("gitmgr.core.credentials.subprocess_env.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            result = git_credential_reject("github.com", "user", "token123")
            assert result is True
            call_args = mock_run.call_args
            assert call_args[0][0] == ["git", "credential", "reject"]

    def test_reject_failure(self):
        with patch("gitmgr.core.credentials.subprocess_env.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1)
            result = git_credential_reject("github.com", "user", "token123")
            assert result is False


class TestGetStoredCredential:
    def test_returns_credentials_when_found(self):
        with patch("gitmgr.core.credentials._git_credential_fill") as mock_fill:
            mock_fill.return_value = ("user", "token123")
            result = get_stored_credential("github.com")
            assert result == ("user", "token123")
            mock_fill.assert_called_once_with("https://github.com/")

    def test_returns_none_when_not_found(self):
        with patch("gitmgr.core.credentials._git_credential_fill") as mock_fill:
            mock_fill.return_value = None
            result = get_stored_credential("github.com")
            assert result is None

    def test_custom_host(self):
        with patch("gitmgr.core.credentials._git_credential_fill") as mock_fill:
            mock_fill.return_value = ("admin", "secret")
            result = get_stored_credential("git.example.com")
            assert result == ("admin", "secret")
            mock_fill.assert_called_once_with("https://git.example.com/")


class TestVerifyCredential:
    def test_success_github_com(self):
        with patch("gitmgr.core.credentials._open_without_redirects") as mock_open:
            mock_resp = MagicMock()
            mock_resp.status = 200
            mock_resp.__enter__ = lambda s: mock_resp
            mock_resp.__exit__ = MagicMock(return_value=False)
            mock_open.return_value = mock_resp
            result = verify_credential("github.com", "user", "token123")
            assert result is True
            # Verify the API URL used
            req = mock_open.call_args[0][0]
            assert "api.github.com/user" in req.full_url

    def test_failure_401(self):
        with patch("gitmgr.core.credentials._open_without_redirects") as mock_open:
            mock_open.side_effect = urllib.error.HTTPError(
                url="", code=401, msg="Unauthorized", hdrs=None, fp=None,
            )
            result = verify_credential("github.com", "user", "bad_token")
            assert result is False

    def test_github_enterprise_endpoint(self):
        with patch("gitmgr.core.credentials._open_without_redirects") as mock_open:
            mock_resp = MagicMock()
            mock_resp.status = 200
            mock_resp.__enter__ = lambda s: mock_resp
            mock_resp.__exit__ = MagicMock(return_value=False)
            mock_open.return_value = mock_resp
            result = verify_credential("github.example.com", "user", "token")
            assert result is True
            req = mock_open.call_args[0][0]
            assert "github.example.com/api/v3/user" in req.full_url

    def test_network_error(self):
        with patch("gitmgr.core.credentials._open_without_redirects") as mock_open:
            mock_open.side_effect = urllib.error.URLError("Connection refused")
            result = verify_credential("github.com", "user", "token")
            assert result is False

    def test_auth_header_present(self):
        with patch("gitmgr.core.credentials._open_without_redirects") as mock_open:
            mock_resp = MagicMock()
            mock_resp.status = 200
            mock_resp.__enter__ = lambda s: mock_resp
            mock_resp.__exit__ = MagicMock(return_value=False)
            mock_open.return_value = mock_resp
            verify_credential("github.com", "myuser", "mytoken")
            req = mock_open.call_args[0][0]
            auth = req.get_header("Authorization")
            assert auth.startswith("Basic ")
