"""Tests for credential resolution."""

import os
from unittest.mock import patch

from gitmgr.core.credentials import _extract_host, _find_ssh_key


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
