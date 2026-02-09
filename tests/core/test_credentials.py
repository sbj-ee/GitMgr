"""Tests for credential resolution."""

import base64
import os
from unittest.mock import patch

from gitmgr.core.credentials import _extract_host, _find_ssh_key, make_credentials_callback


class TestExtractHost:
    def test_https_url(self):
        assert _extract_host("https://github.com/user/repo.git") == "github.com"

    def test_ssh_url(self):
        assert _extract_host("git@github.com:user/repo.git") == "github.com"

    def test_plain_host(self):
        assert _extract_host("github.com/user/repo.git") == "github.com"


class TestFindSshKey:
    def test_finds_key_in_ssh_dir(self, tmp_path):
        ssh_dir = tmp_path / ".ssh"
        ssh_dir.mkdir()
        (ssh_dir / "id_ed25519").write_text("private key")
        (ssh_dir / "id_ed25519.pub").write_text("public key")

        with patch.dict(os.environ, {"HOME": str(tmp_path)}):
            with patch("gitmgr.core.credentials.os.path.expanduser") as mock_expand:
                mock_expand.return_value = str(ssh_dir)
                result = _find_ssh_key()
                assert result is not None
                pub, priv = result
                assert pub.endswith("id_ed25519.pub")
                assert priv.endswith("id_ed25519")

    def test_no_ssh_dir(self, tmp_path):
        with patch("gitmgr.core.credentials.os.path.expanduser") as mock_expand:
            mock_expand.return_value = str(tmp_path / ".ssh")
            result = _find_ssh_key()
            assert result is None


class TestPreferredSshKey:
    def test_preferred_key_used(self, tmp_path):
        """When preferred_ssh_key is set and exists, it is used."""
        import pygit2

        priv = tmp_path / "my_key"
        pub = tmp_path / "my_key.pub"
        priv.write_text("fake private key\n")
        key_data = base64.b64encode(b"test").decode()
        pub.write_text(f"ssh-ed25519 {key_data} test\n")

        cb_fn = make_credentials_callback(preferred_ssh_key=str(priv))
        result = cb_fn(
            "git@github.com:user/repo.git",
            "git",
            pygit2.enums.CredentialType.SSH_KEY,
        )
        # Should return a Keypair using the preferred key
        assert isinstance(result, pygit2.Keypair)

    def test_preferred_key_missing_falls_back(self, tmp_path):
        """When preferred key doesn't exist, falls back to agent/default."""
        import pygit2

        # Create a standard key for fallback
        ssh_dir = tmp_path / ".ssh"
        ssh_dir.mkdir()
        (ssh_dir / "id_ed25519").write_text("private\n")
        (ssh_dir / "id_ed25519.pub").write_text("ssh-ed25519 AAAA test\n")

        cb_fn = make_credentials_callback(
            preferred_ssh_key=str(tmp_path / "nonexistent_key"),
        )
        with patch("gitmgr.core.credentials.os.path.expanduser",
                    return_value=str(ssh_dir)):
            with patch("gitmgr.core.credentials.pygit2.KeypairFromAgent",
                        side_effect=pygit2.GitError("no agent")):
                result = cb_fn(
                    "git@github.com:user/repo.git",
                    "git",
                    pygit2.enums.CredentialType.SSH_KEY,
                )
        assert isinstance(result, pygit2.Keypair)
