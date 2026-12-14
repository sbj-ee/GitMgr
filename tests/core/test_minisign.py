"""Minisign verification: real minisign fixtures and generated signatures."""

from __future__ import annotations

from pathlib import Path

import pytest

from gitmgr.core.minisign import MinisignError, MinisignPublicKey, verify
from gitmgr.core.update_signing_key import UPDATE_SIGNING_PUBLIC_KEY
from tests.update_helpers import MinisignTestSigner

DATA = Path(__file__).resolve().parent.parent / "data" / "minisign"


def _key(name="test.pub"):
    return MinisignPublicKey.parse((DATA / name).read_text())


def test_real_minisign_prehashed_signature_verifies():
    comment = verify((DATA / "SHA256SUMS").read_bytes(),
                     (DATA / "SHA256SUMS.minisig").read_bytes(), _key())
    assert comment == "GitMgr v9.9.9 SHA256SUMS"


def test_real_minisign_legacy_signature_verifies():
    comment = verify((DATA / "SHA256SUMS.legacy").read_bytes(),
                     (DATA / "SHA256SUMS.legacy.minisig").read_bytes(), _key())
    assert comment == "legacy test"


def test_real_minisign_signature_rejects_changed_file():
    data = (DATA / "SHA256SUMS").read_bytes().replace(b"aaaa", b"aaab", 1)
    with pytest.raises(MinisignError, match="does not match"):
        verify(data, (DATA / "SHA256SUMS.minisig").read_bytes(), _key())


def test_key_id_hex_matches_minisign():
    assert _key().key_id_hex == "BAD9943F76B0E545"


def test_release_key_parses_with_expected_id():
    assert MinisignPublicKey.parse(UPDATE_SIGNING_PUBLIC_KEY).key_id_hex == "7C2D117D47733240"


@pytest.mark.parametrize("prehashed", [True, False])
def test_generated_signature_round_trip(prehashed):
    s = MinisignTestSigner()
    key = MinisignPublicKey.parse(s.public_key)
    assert verify(b"hello", s.sign(b"hello", "tc", prehashed=prehashed), key) == "tc"


def test_crlf_signature_file_is_accepted():
    s = MinisignTestSigner()
    sig = s.sign(b"m", "tc").replace(b"\n", b"\r\n")
    assert verify(b"m", sig, MinisignPublicKey.parse(s.public_key)) == "tc"


def test_bad_signature_rejected():
    s = MinisignTestSigner()
    with pytest.raises(MinisignError, match="does not match"):
        verify(b"other", s.sign(b"hello", "tc"), MinisignPublicKey.parse(s.public_key))


def test_signature_from_other_key_rejected():
    a, b = MinisignTestSigner(), MinisignTestSigner()
    with pytest.raises(MinisignError, match="different key"):
        verify(b"m", a.sign(b"m", "tc"), MinisignPublicKey.parse(b.public_key))


def test_same_key_id_but_wrong_key_rejected():
    a = MinisignTestSigner()
    b = MinisignTestSigner(key_id=a.key_id)
    with pytest.raises(MinisignError, match="does not match"):
        verify(b"m", a.sign(b"m", "tc"), MinisignPublicKey.parse(b.public_key))


def test_altered_trusted_comment_rejected():
    s = MinisignTestSigner()
    sig = s.sign(b"m", "GitMgr v1.0.0 SHA256SUMS", tamper_comment="GitMgr v9.0.0 SHA256SUMS")
    with pytest.raises(MinisignError, match="trusted comment was altered"):
        verify(b"m", sig, MinisignPublicKey.parse(s.public_key))


@pytest.mark.parametrize("sig", [
    b"",
    b"garbage",
    b"untrusted comment: x\nnot-base64!!\ntrusted comment: t\nAAAA\n",
    b"untrusted comment: x\nRWQ=\ntrusted comment: t\nAAAA\n",
    b"untrusted comment: x\n" + b"QUJD" * 25 + b"\ntrusted comment: t\nAAAA\n",
])
def test_malformed_signature_files_rejected(sig):
    s = MinisignTestSigner()
    with pytest.raises(MinisignError):
        verify(b"m", sig, MinisignPublicKey.parse(s.public_key))


def test_truncated_global_signature_rejected():
    s = MinisignTestSigner()
    lines = s.sign(b"m", "tc").split(b"\n")
    lines[3] = lines[3][:20]
    with pytest.raises(MinisignError, match="not in minisign format"):
        verify(b"m", b"\n".join(lines), MinisignPublicKey.parse(s.public_key))


@pytest.mark.parametrize("text", ["", "nope", "RWQ=", "untrusted comment: x\n"])
def test_bad_public_keys_rejected(text):
    with pytest.raises(MinisignError):
        MinisignPublicKey.parse(text)
