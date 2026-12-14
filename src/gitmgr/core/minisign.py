"""Minisign signature verification (Ed25519, libsodium via PyNaCl).

A port of zterminal's core/Minisign.cpp. Verifies the signature *and* the
signed trusted comment, for both the prehashed ("ED", BLAKE2b-512) and the
legacy ("Ed") formats. Never hand-rolled crypto: PyNaCl wraps libsodium's
crypto_sign_verify_detached, the same call zterminal makes.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from dataclasses import dataclass

from nacl.exceptions import BadSignatureError
from nacl.signing import VerifyKey

_TRUSTED = b"trusted comment: "


class MinisignError(ValueError):
    pass


def _b64(text: bytes | str) -> bytes:
    try:
        return base64.b64decode(text.strip(), validate=True)
    except (binascii.Error, ValueError):
        return b""


@dataclass(frozen=True)
class MinisignPublicKey:
    key_id: bytes  # 8 bytes, little-endian as stored
    key: bytes  # 32-byte Ed25519 public key

    @classmethod
    def parse(cls, text: str) -> MinisignPublicKey:
        """Accept the base64 line alone or a whole minisign .pub file."""
        b64 = ""
        for line in (text or "").splitlines():
            line = line.strip()
            if not line or line.startswith("untrusted comment:"):
                continue
            b64 = line
            break
        raw = _b64(b64)
        if len(raw) != 42 or raw[:2] != b"Ed":
            raise MinisignError("not a minisign Ed25519 public key")
        return cls(raw[2:10], raw[10:42])

    @property
    def key_id_hex(self) -> str:
        """As minisign prints it, e.g. "7C2D117D47733240"."""
        return self.key_id[::-1].hex().upper()


def verify(message: bytes, signature_file: bytes, key: MinisignPublicKey) -> str:
    """Verify ``signature_file`` (a .minisig) over ``message``.

    Returns the trusted comment; raises MinisignError saying why otherwise.
    """
    lines = [ln[:-1] if ln.endswith(b"\r") else ln for ln in signature_file.split(b"\n")]
    while lines and not lines[-1]:
        lines.pop()
    if (len(lines) != 4 or not lines[0].startswith(b"untrusted comment:")
            or not lines[2].startswith(_TRUSTED)):
        raise MinisignError("the signature file is not in minisign format")
    sig = _b64(lines[1])
    if len(sig) != 74 or sig[:1] != b"E" or sig[1:2] not in (b"D", b"d"):
        raise MinisignError("the signature file is not in minisign format")
    if sig[2:10] != key.key_id:
        raise MinisignError("the signature was made with a different key")
    sig_bytes = sig[10:74]
    signed = hashlib.blake2b(message, digest_size=64).digest() if sig[1:2] == b"D" else message
    vk = VerifyKey(key.key)
    try:
        vk.verify(signed, sig_bytes)
    except BadSignatureError:
        raise MinisignError("the signature does not match the file") from None
    trusted = lines[2][len(_TRUSTED):]
    global_sig = _b64(lines[3])
    if len(global_sig) != 64:
        raise MinisignError("the signature file is not in minisign format")
    try:
        vk.verify(sig_bytes + trusted, global_sig)
    except BadSignatureError:
        raise MinisignError("the signature's trusted comment was altered") from None
    try:
        return trusted.decode("utf-8")
    except UnicodeDecodeError:
        raise MinisignError("the signature's trusted comment is not UTF-8") from None
