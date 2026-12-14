"""The public key release SHA256SUMS files are signed with (minisign).

Not secret. GitMgr refuses to install an update unless SHA256SUMS.minisig
verifies against this key. The release workflow also checks every signature
it makes against the key in the tagged commit, so a release the app can't
verify never goes out.

Release key ID 7C2D117D47733240 (minisign -G, December 2026). To rotate it,
see "Signing key" in docs/RELEASING.md.
"""

from __future__ import annotations

UPDATE_SIGNING_PUBLIC_KEY = "RWRAMnNHfREtfDZvX00o0papviPzyu1+H4S05OVeILzuQHzHDhQN32/Y"  # pragma: allowlist secret (public key)

_test_key = ""


def update_signing_public_key() -> str:
    return _test_key or UPDATE_SIGNING_PUBLIC_KEY


def set_update_signing_public_key_for_tests(base64_key: str) -> None:
    """Empty: back to the built-in key."""
    global _test_key
    _test_key = base64_key
