"""Tests for SSH key discovery."""

import base64
import hashlib
import os

import pytest

from gitmgr.core.credentials import _parse_public_key, list_ssh_keys


def _make_fake_keypair(ssh_dir, name, key_type="ssh-ed25519", comment="user@host"):
    """Create a fake SSH keypair in the given directory."""
    priv = os.path.join(ssh_dir, name)
    pub = priv + ".pub"
    # Write a minimal private key marker
    with open(priv, "w") as f:
        f.write(f"-----BEGIN OPENSSH PRIVATE KEY-----\nfake-{name}\n-----END OPENSSH PRIVATE KEY-----\n")
    # Write a valid-format public key (base64 of some bytes)
    key_data = base64.b64encode(os.urandom(32)).decode()
    with open(pub, "w") as f:
        f.write(f"{key_type} {key_data} {comment}\n")
    return priv, pub, key_data


class TestParsePublicKey:
    def test_standard_format(self, tmp_path):
        key_data = base64.b64encode(b"test-key-data").decode()
        pub = tmp_path / "test.pub"
        pub.write_text(f"ssh-ed25519 {key_data} user@host\n")

        key_type, fingerprint, comment = _parse_public_key(str(pub))

        assert key_type == "ed25519"
        assert fingerprint.startswith("SHA256:")
        assert comment == "user@host"

    def test_rsa_type(self, tmp_path):
        key_data = base64.b64encode(b"rsa-data").decode()
        pub = tmp_path / "test.pub"
        pub.write_text(f"ssh-rsa {key_data}\n")

        key_type, fingerprint, comment = _parse_public_key(str(pub))

        assert key_type == "rsa"
        assert comment == ""

    def test_ecdsa_type(self, tmp_path):
        key_data = base64.b64encode(b"ecdsa-data").decode()
        pub = tmp_path / "test.pub"
        pub.write_text(f"ecdsa-sha2-nistp256 {key_data} work\n")

        key_type, _, comment = _parse_public_key(str(pub))

        assert key_type == "ecdsa"
        assert comment == "work"

    def test_malformed_file(self, tmp_path):
        pub = tmp_path / "bad.pub"
        pub.write_text("garbage\n")

        key_type, fingerprint, comment = _parse_public_key(str(pub))

        assert key_type == "unknown"
        assert fingerprint == ""
        assert comment == ""

    def test_missing_file(self, tmp_path):
        key_type, fingerprint, comment = _parse_public_key(str(tmp_path / "nope.pub"))
        assert key_type == "unknown"


class TestListSshKeys:
    def test_discovers_ed25519_key(self, tmp_path):
        ssh_dir = str(tmp_path)
        _make_fake_keypair(ssh_dir, "id_ed25519", "ssh-ed25519")

        keys = list_ssh_keys(ssh_dir)

        assert len(keys) == 1
        assert keys[0].name == "id_ed25519"
        assert keys[0].key_type == "ed25519"
        assert keys[0].has_public_key is True
        assert keys[0].fingerprint.startswith("SHA256:")

    def test_discovers_multiple_key_types(self, tmp_path):
        ssh_dir = str(tmp_path)
        _make_fake_keypair(ssh_dir, "id_ed25519", "ssh-ed25519")
        _make_fake_keypair(ssh_dir, "id_rsa", "ssh-rsa")
        _make_fake_keypair(ssh_dir, "id_ecdsa", "ecdsa-sha2-nistp256")

        keys = list_ssh_keys(ssh_dir)

        assert len(keys) == 3
        names = [k.name for k in keys]
        assert "id_ed25519" in names
        assert "id_rsa" in names
        assert "id_ecdsa" in names

    def test_no_ssh_dir(self, tmp_path):
        keys = list_ssh_keys(str(tmp_path / "nonexistent"))
        assert keys == []

    def test_private_key_without_pub(self, tmp_path):
        ssh_dir = str(tmp_path)
        priv = os.path.join(ssh_dir, "id_rsa")
        with open(priv, "w") as f:
            f.write("fake private key\n")

        keys = list_ssh_keys(ssh_dir)

        assert len(keys) == 1
        assert keys[0].name == "id_rsa"
        assert keys[0].has_public_key is False
        assert keys[0].fingerprint == ""
        assert keys[0].key_type == "rsa"

    def test_custom_key_names(self, tmp_path):
        ssh_dir = str(tmp_path)
        _make_fake_keypair(ssh_dir, "work_github", "ssh-ed25519", "work")

        keys = list_ssh_keys(ssh_dir)

        assert len(keys) == 1
        assert keys[0].name == "work_github"
        assert keys[0].comment == "work"

    def test_sort_order(self, tmp_path):
        ssh_dir = str(tmp_path)
        # Create in reverse preference order
        _make_fake_keypair(ssh_dir, "id_rsa", "ssh-rsa")
        _make_fake_keypair(ssh_dir, "id_ed25519", "ssh-ed25519")
        _make_fake_keypair(ssh_dir, "id_ecdsa", "ecdsa-sha2-nistp256")

        keys = list_ssh_keys(ssh_dir)

        types = [k.key_type for k in keys]
        assert types == ["ed25519", "ecdsa", "rsa"]

    def test_fingerprint_computation(self, tmp_path):
        ssh_dir = str(tmp_path)
        raw_data = b"known-test-data-for-fingerprint"
        key_data_b64 = base64.b64encode(raw_data).decode()

        priv = os.path.join(ssh_dir, "id_ed25519")
        pub = priv + ".pub"
        with open(priv, "w") as f:
            f.write("fake\n")
        with open(pub, "w") as f:
            f.write(f"ssh-ed25519 {key_data_b64} test\n")

        keys = list_ssh_keys(ssh_dir)

        expected_digest = hashlib.sha256(raw_data).digest()
        expected_fp = "SHA256:" + base64.b64encode(expected_digest).decode().rstrip("=")
        assert keys[0].fingerprint == expected_fp

    def test_empty_ssh_dir(self, tmp_path):
        keys = list_ssh_keys(str(tmp_path))
        assert keys == []
