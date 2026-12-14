"""The release workflow signs what the updater verifies, with the same key."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

import gitmgr
from gitmgr.core import update as upd
from gitmgr.core.minisign import MinisignPublicKey
from gitmgr.core.update_signing_key import UPDATE_SIGNING_PUBLIC_KEY

ROOT = Path(__file__).resolve().parent.parent
RELEASE = (ROOT / ".github" / "workflows" / "release.yml").read_text()
KEY_FILE = ROOT / "src" / "gitmgr" / "core" / "update_signing_key.py"


def _sed_expr() -> str:
    m = re.search(r"sed -n '([^']*UPDATE_SIGNING_PUBLIC_KEY[^']*)'", RELEASE)
    assert m, "release.yml must read the public key from update_signing_key.py"
    return m.group(1)


@pytest.mark.skipif(shutil.which("sed") is None, reason="needs sed")
def test_workflow_extracts_the_compiled_in_public_key():
    out = subprocess.run(["sed", "-n", _sed_expr(), str(KEY_FILE)],
                         capture_output=True, text=True, check=True).stdout.strip()
    assert out == UPDATE_SIGNING_PUBLIC_KEY
    MinisignPublicKey.parse(out)


def test_workflow_signs_with_the_comment_the_app_expects():
    assert 'sign SHA256SUMS "GitMgr $tag SHA256SUMS"' in RELEASE
    assert upd.expected_signed_comment("$tag") == "GitMgr $tag SHA256SUMS"
    assert "minisign -V -P \"$pub\" -m SHA256SUMS -x SHA256SUMS.minisig" in RELEASE


def test_workflow_refuses_unsigned_release_and_uses_release_environment():
    assert "environment: release" in RELEASE
    assert "secrets.MINISIGN_SECRET_KEY" in RELEASE
    assert "secrets.MINISIGN_PASSWORD" in RELEASE
    assert 'if [ -z "${MINISIGN_SECRET_KEY:-}" ]' in RELEASE
    assert "refusing to publish an unsigned release" in RELEASE


def test_workflow_publishes_what_the_updater_downloads():
    for name in ("out/SHA256SUMS\n", "out/SHA256SUMS.minisig", "out/gitmgr-*-linux-*.tar.gz\n",
                 "out/gitmgr-*-linux-*.tar.gz.minisig"):
        assert name in RELEASE, name
    assert upd.SUMS_NAME == "SHA256SUMS" and upd.SIG_NAME == "SHA256SUMS.minisig"
    assert "fail_on_unmatched_files: true" in RELEASE


def test_linux_bundle_still_built_on_ubuntu_22_04():
    build = RELEASE.split("  build-linux:", 1)[1].split("\n  publish:", 1)[0]
    assert "runs-on: ubuntu-22.04" in build


def _changelog_versions() -> list[str]:
    text = (ROOT / "CHANGELOG.md").read_text()
    return re.findall(r"^## (\d+\.\d+\.\d+)\b", text, flags=re.M)


def test_changelog_top_entry_is_not_behind_this_build():
    versions = _changelog_versions()
    assert versions, "CHANGELOG.md needs ## X.Y.Z headings"
    top = upd.SemVer.parse(versions[0])
    running = upd.running_version(gitmgr.__version__)
    if running.valid:
        # Every PR raises the version: the newest changelog entry is at least
        # the tag this checkout is built on.
        assert upd.SemVer.compare(top, upd.SemVer.parse(running.release)) >= 0
