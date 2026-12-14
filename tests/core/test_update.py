"""Updater core: versions, release JSON, asset selection, checksums, policy."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from gitmgr.core import update as upd
from tests.update_helpers import release_dict, release_json

# ── Versions ──


@pytest.mark.parametrize(("a", "b", "sign"), [
    ("2.3.0", "2.2.1", 1),
    ("v2.3.0", "2.3.0", 0),
    ("2.10.0", "2.9.9", 1),
    ("2.3", "2.3.0", 0),
    ("2.3.0-rc.1", "2.3.0", -1),
    ("2.3.0-rc.2", "2.3.0-rc.10", -1),
    ("2.3.0-1", "2.3.0-alpha", -1),
    ("2.3.0-alpha", "2.3.0-alpha.1", -1),
    ("2.3.0rc1", "2.3.0", -1),
    ("2.3.0+build5", "2.3.0", 0),
    ("3.0.0", "2.99.99", 1),
])
def test_semver_compare(a, b, sign):
    va, vb = upd.SemVer.parse(a), upd.SemVer.parse(b)
    assert va.valid and vb.valid
    assert upd.SemVer.compare(va, vb) == sign
    assert upd.SemVer.compare(vb, va) == -sign


@pytest.mark.parametrize("bad", ["", "v", "abc1234", "1.2.3.4", "1.x", "1.0.0-",
                                 "1.0.0-a..b", "-1.0.0", "1234567890.0.0", "1.0.0-é"])
def test_semver_rejects_invalid(bad):
    assert not upd.SemVer.parse(bad).valid


def test_is_newer_version():
    assert upd.is_newer_version("v2.3.0", "2.2.1")
    assert not upd.is_newer_version("v2.2.1", "2.2.1")
    assert not upd.is_newer_version("v2.2.0", "2.2.1")
    assert not upd.is_newer_version("garbage", "2.2.1")
    assert not upd.is_newer_version("v2.3.0", "abc1234")


@pytest.mark.parametrize(("raw", "release", "dev", "valid"), [
    ("2.3.0", "2.3.0", False, True),                       # bundle built from v2.3.0
    ("2.2.1-3-gabc1234", "2.2.1", True, True),             # git describe, checkout
    ("2.2.1.post1.dev3+gabc1234", "2.2.1", True, True),    # setuptools-scm, pip install
    ("2.2.1.post1.dev0+gabc1234.d20261214", "2.2.1", True, True),
    ("2.2.1+d20261214", "2.2.1", True, True),               # tag + local changes
    ("2.3.0rc1", "2.3.0-rc.1", False, True),
    ("abc1234", "abc1234", True, False),                   # no tags at all
    ("0.0.0+unknown", "0.0.0+unknown", True, False),
    ("0.0.0", "0.0.0", True, False),
])
def test_running_version_from_tag_based_versions(raw, release, dev, valid):
    rv = upd.running_version(raw)
    assert (rv.release, rv.is_dev, rv.valid) == (release, dev, valid)


def test_running_version_of_this_build_is_usable():
    import gitmgr

    rv = upd.running_version(gitmgr.__version__)
    # Tests run from a checkout with tags (CI fetches them): a real release.
    assert rv.release
    if rv.valid:
        assert upd.SemVer.parse(rv.release).valid


# ── Release JSON ──


def test_parse_release_json():
    r = upd.parse_release_json(release_json(sizes={"SHA256SUMS": 120}))
    assert r.tag == "v9.9.9" and r.version_string == "9.9.9"
    assert r.html_url.endswith("/releases/tag/v9.9.9")
    assert r.published_at == datetime(2026, 12, 14, 18, 11, 37, tzinfo=timezone.utc)
    assert [a.name for a in r.assets] == ["gitmgr-9.9.9-linux-x86_64.tar.gz",
                                          "SHA256SUMS", "SHA256SUMS.minisig"]
    assert r.checksum_asset().size == 120
    assert r.signature_asset().api_url.endswith("/releases/assets/102")


@pytest.mark.parametrize("data", [b"", b"not json", b"[]", b"{}", b'{"tag_name": 5}',
                                  b"[" * 100000])
def test_parse_release_json_rejects_unusable(data):
    with pytest.raises(upd.ReleaseParseError):
        upd.parse_release_json(data)


def test_parse_release_json_rejects_odd_tag():
    with pytest.raises(upd.ReleaseParseError, match="doesn't understand"):
        upd.parse_release_json(release_json(tag="nightly"))


def test_parse_release_json_skips_bad_assets():
    d = release_dict()
    d["assets"] += [None, {"name": "x"}, {"name": 3, "browser_download_url": "u"},
                    {"name": "y", "browser_download_url": "u", "size": -5},
                    {"name": "z", "browser_download_url": "u", "size": True}]
    r = upd.parse_release_json(json.dumps(d))
    assert [a.name for a in r.assets][-2:] == ["y", "z"]
    assert all(a.size == 0 for a in r.assets[-2:])


# ── Asset selection ──


@pytest.mark.parametrize(("machine", "expected"), [
    ("x86_64", "gitmgr-9.9.9-linux-x86_64.tar.gz"),
    ("AMD64", "gitmgr-9.9.9-linux-x86_64.tar.gz"),
    ("aarch64", None),  # not shipped
    ("riscv64", None),
])
def test_linux_bundle_asset_for_machine(machine, expected):
    r = upd.parse_release_json(release_json())
    a = r.linux_bundle_asset(machine)
    assert (a.name if a else None) == expected


def test_linux_bundle_asset_for_arm_when_shipped():
    r = upd.parse_release_json(release_json(names=(
        "gitmgr-9.9.9-linux-x86_64.tar.gz", "gitmgr-9.9.9-linux-aarch64.tar.gz")))
    assert r.linux_bundle_asset("arm64").name == "gitmgr-9.9.9-linux-aarch64.tar.gz"


def test_linux_bundle_asset_ignores_other_versions_and_lookalikes():
    r = upd.parse_release_json(release_json(names=(
        "gitmgr-9.9.8-linux-x86_64.tar.gz", "gitmgr-9.9.9-linux-x86_64.tar.gz.minisig",
        "evil-gitmgr-9.9.9-linux-x86_64.tar.gz")))
    assert r.linux_bundle_asset("x86_64") is None


def test_missing_checksum_and_signature_assets():
    r = upd.parse_release_json(release_json(names=("gitmgr-9.9.9-linux-x86_64.tar.gz",)))
    assert r.checksum_asset() is None and r.signature_asset() is None


# ── Trusted locations ──


def test_trusted_asset_urls():
    good = "https://github.com/sbj-ee/GitMgr/releases/download/v9.9.9/SHA256SUMS"
    assert upd.is_trusted_asset_url(good, "v9.9.9", "SHA256SUMS")
    for bad in [
        "http://github.com/sbj-ee/GitMgr/releases/download/v9.9.9/SHA256SUMS",
        "https://github.com:444/sbj-ee/GitMgr/releases/download/v9.9.9/SHA256SUMS",
        "https://user@github.com/sbj-ee/GitMgr/releases/download/v9.9.9/SHA256SUMS",
        "https://github.com/evil/GitMgr/releases/download/v9.9.9/SHA256SUMS",
        "https://github.com/sbj-ee/GitMgr/releases/download/v9.9.8/SHA256SUMS",
        good + "?x=1",
        "https://github.com.evil.com/sbj-ee/GitMgr/releases/download/v9.9.9/SHA256SUMS",
    ]:
        assert not upd.is_trusted_asset_url(bad, "v9.9.9", "SHA256SUMS"), bad
    assert not upd.is_trusted_asset_url(good, "..", "SHA256SUMS")


def test_trusted_api_and_redirect_urls():
    assert upd.is_trusted_asset_api_url(
        "https://api.github.com/repos/sbj-ee/GitMgr/releases/assets/123")
    assert not upd.is_trusted_asset_api_url(
        "https://api.github.com/repos/other/GitMgr/releases/assets/123")
    assert not upd.is_trusted_asset_api_url(
        "https://api.github.com/repos/sbj-ee/GitMgr/releases/assets/123/../../x")
    assert upd.is_trusted_asset_redirect("https://release-assets.githubusercontent.com/x?sig=1")
    assert upd.is_trusted_asset_redirect("https://objects.githubusercontent.com/x")
    assert not upd.is_trusted_asset_redirect("http://release-assets.githubusercontent.com/x")
    assert not upd.is_trusted_asset_redirect("https://evil.example.com/x")


def test_trusted_release_page_url():
    assert upd.is_trusted_release_page_url("https://github.com/sbj-ee/GitMgr/releases/tag/v2.3.0")
    assert not upd.is_trusted_release_page_url("https://evil.example.com/sbj-ee/GitMgr/releases")
    assert not upd.is_trusted_release_page_url("javascript:alert(1)")


def test_test_asset_base_overrides_and_resets():
    upd.set_release_asset_base_for_tests("http://127.0.0.1:8123")
    try:
        assert upd.is_trusted_asset_url("http://127.0.0.1:8123/download/v1.0.0/SHA256SUMS",
                                        "v1.0.0", "SHA256SUMS")
        assert upd.is_trusted_asset_redirect("http://127.0.0.1:8123/elsewhere")
    finally:
        upd.set_release_asset_base_for_tests("")
    assert not upd.is_trusted_asset_redirect("http://127.0.0.1:8123/elsewhere")


def test_expected_signed_comment():
    assert upd.expected_signed_comment("v2.3.0") == "GitMgr v2.3.0 SHA256SUMS"


# ── SHA256SUMS ──

SUMS = (b"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa  a.tar.gz\n"
        b"BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB *./b.tar.gz\r\n"
        b"junk line\n")


def test_checksum_for():
    assert upd.checksum_for(SUMS, "a.tar.gz") == "a" * 64
    assert upd.checksum_for(SUMS, "b.tar.gz") == "b" * 64
    assert upd.checksum_for(SUMS, "c.tar.gz") == ""


def test_verify_checksum(tmp_path):
    f = tmp_path / "pkg.tar.gz"
    f.write_bytes(b"payload")
    good = (upd.sha256_of_file(f) + "  pkg.tar.gz\n").encode()
    assert upd.verify_checksum(f, good, "pkg.tar.gz") == upd.sha256_of_file(f)
    with pytest.raises(upd.ChecksumError, match="does not match"):
        upd.verify_checksum(f, b"0" * 64 + b"  pkg.tar.gz\n", "pkg.tar.gz")
    with pytest.raises(upd.ChecksumError, match="does not list"):
        upd.verify_checksum(f, SUMS, "pkg.tar.gz")
    with pytest.raises(upd.ChecksumError, match="empty"):
        upd.verify_checksum(f, b"  \n", "pkg.tar.gz")
    with pytest.raises(upd.ChecksumError, match="could not be read"):
        upd.verify_checksum(tmp_path / "missing", good, "pkg.tar.gz")


# ── Policy ──

NOW = datetime(2026, 12, 14, 18, 0, tzinfo=timezone.utc)


def test_should_check_at_startup():
    assert upd.should_check_at_startup(True, None, NOW)
    assert not upd.should_check_at_startup(False, None, NOW)
    assert not upd.should_check_at_startup(True, NOW - timedelta(hours=5), NOW)
    assert upd.should_check_at_startup(True, NOW - timedelta(hours=25), NOW)
    assert upd.should_check_at_startup(True, NOW + timedelta(days=3), NOW)  # clock set back
    assert not upd.should_check_at_startup(True, datetime(2026, 12, 14, 12), NOW)  # naive = UTC


def _rel(tag="v2.3.0", **kw):
    return upd.parse_release_json(release_json(tag=tag, **kw))


def test_should_offer():
    cur = upd.running_version("2.2.1")
    assert upd.should_offer(_rel(), cur, "", manual=False)
    assert not upd.should_offer(_rel("v2.2.1"), cur, "", manual=True)
    assert not upd.should_offer(_rel("v2.2.0"), cur, "", manual=True)
    assert not upd.should_offer(_rel(prerelease=True), cur, "", manual=True)
    assert not upd.should_offer(_rel(draft=True), cur, "", manual=True)


def test_should_offer_dev_build_compares_its_tag():
    assert not upd.should_offer(_rel("v2.2.1"), upd.running_version("2.2.1-4-gabc1234"), "",
                                manual=True)
    assert upd.should_offer(_rel("v2.3.0"), upd.running_version("2.2.1-4-gabc1234"), "",
                            manual=True)


def test_should_offer_never_for_untagged_build():
    assert not upd.should_offer(_rel(), upd.running_version("abc1234"), "", manual=True)


def test_skipped_version_quiet_only_for_automatic_checks():
    cur = upd.running_version("2.2.1")
    assert not upd.should_offer(_rel(), cur, "v2.3.0", manual=False)
    assert upd.should_offer(_rel(), cur, "v2.3.0", manual=True)
    assert upd.should_offer(_rel("v2.3.1"), cur, "v2.3.0", manual=False)
    assert not upd.should_offer(_rel("v2.3.0"), cur, "v2.4.0", manual=False)
    assert upd.should_offer(_rel(), cur, "weird", manual=False)
