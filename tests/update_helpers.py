"""Test helpers for the updater: a minisign signer, bundles and release JSON."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import tarfile
from pathlib import Path

from nacl.signing import SigningKey


class MinisignTestSigner:
    """Writes real minisign-format signatures with a throwaway key."""

    def __init__(self, key_id: bytes | None = None):
        self._sk = SigningKey.generate()
        self.key_id = key_id or os.urandom(8)

    @property
    def public_key(self) -> str:
        raw = b"Ed" + self.key_id + bytes(self._sk.verify_key)
        return base64.b64encode(raw).decode()

    def sign(self, message: bytes, trusted_comment: str, prehashed: bool = True,
             tamper_comment: str | None = None) -> bytes:
        data = hashlib.blake2b(message, digest_size=64).digest() if prehashed else message
        sig = self._sk.sign(data).signature
        alg = b"ED" if prehashed else b"Ed"
        tc = trusted_comment.encode()
        global_sig = self._sk.sign(sig + tc).signature
        shown = (tamper_comment if tamper_comment is not None else trusted_comment).encode()
        return (b"untrusted comment: signature from minisign secret key\n"
                + base64.b64encode(alg + self.key_id + sig) + b"\n"
                + b"trusted comment: " + shown + b"\n"
                + base64.b64encode(global_sig) + b"\n")


def make_bundle(path: Path, version: str = "9.9.9", arch: str = "x86_64",
                marker: str = "new", extra_members=None) -> Path:
    """A minimal gitmgr-<v>-linux-<arch>.tar.gz like build_linux.sh makes."""
    top = f"gitmgr-{version}-linux-{arch}"
    tar_path = path / f"{top}.tar.gz"

    def add(tar, name, data: bytes, mode=0o644):
        info = tarfile.TarInfo(name)
        info.size = len(data)
        info.mode = mode
        tar.addfile(info, io.BytesIO(data))

    with tarfile.open(tar_path, "w:gz") as tar:
        d = tarfile.TarInfo(top)
        d.type = tarfile.DIRTYPE
        d.mode = 0o755
        tar.addfile(d)
        add(tar, f"{top}/gitmgr", f"#!/bin/sh\necho {marker}\n".encode(), 0o755)
        add(tar, f"{top}/_internal/base_library.zip", marker.encode())
        add(tar, f"{top}/install.sh", b"#!/bin/sh\n", 0o755)
        add(tar, f"{top}/README.md", b"readme")
        add(tar, f"{top}/gitmgr.desktop", b"[Desktop Entry]")
        add(tar, f"{top}/gitmgr.svg", b"<svg/>")
        add(tar, f"{top}/icons/gitmgr-16.png", b"png")
        for member, data in (extra_members or []):
            if isinstance(member, tarfile.TarInfo):
                tar.addfile(member, io.BytesIO(data) if data is not None else None)
            else:
                add(tar, member, data)
    return tar_path


def make_installed_bundle(directory: Path, marker: str = "old") -> Path:
    directory.mkdir(parents=True)
    exe = directory / "gitmgr"
    exe.write_text(f"#!/bin/sh\necho {marker}\n")
    exe.chmod(0o755)
    (directory / "_internal").mkdir()
    (directory / "_internal" / "base_library.zip").write_text(marker)
    return directory


def sha256sums(*files: Path) -> bytes:
    return b"".join(
        f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n".encode() for f in files
    )


def release_dict(tag: str = "v9.9.9", names=("gitmgr-9.9.9-linux-x86_64.tar.gz",
                                              "SHA256SUMS", "SHA256SUMS.minisig"),
                 sizes: dict | None = None, **extra) -> dict:
    sizes = sizes or {}
    d = {
        "tag_name": tag,
        "name": f"GitMgr {tag.lstrip('v')}",
        "body": "## What's Changed\n* Things",
        "html_url": f"https://github.com/sbj-ee/GitMgr/releases/tag/{tag}",
        "published_at": "2026-12-14T18:11:37Z",
        "draft": False,
        "prerelease": False,
        "assets": [
            {
                "name": n,
                "url": f"https://api.github.com/repos/sbj-ee/GitMgr/releases/assets/{i + 100}",
                "browser_download_url":
                    f"https://github.com/sbj-ee/GitMgr/releases/download/{tag}/{n}",
                "size": sizes.get(n, 0),
            }
            for i, n in enumerate(names)
        ],
    }
    d.update(extra)
    return d


def release_json(**kw) -> bytes:
    return json.dumps(release_dict(**kw)).encode()
