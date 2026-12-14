"""In-app updates: versions, the GitHub release JSON, SHA256SUMS and policy.

Ported from zterminal/zmail (core/Update.cpp). No networking and no Qt here,
so all of it is unit-tested with fixtures; see ``update_fetch`` for the
transports and ``update_install`` for replacing the installed bundle.

Release layout (``.github/workflows/release.yml``)::

    gitmgr-<version>-linux-<arch>.tar.gz   PyInstaller bundle
    SHA256SUMS                             sha256sum of every asset
    SHA256SUMS.minisig                     minisign signature of SHA256SUMS,
                                           trusted comment "GitMgr <tag> SHA256SUMS"

GitMgr installs nothing unless SHA256SUMS carries a valid signature by the
release key compiled into the app and the package matches its checksum.
"""

from __future__ import annotations

import hashlib
import json
import platform
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urlsplit

REPO_OWNER = "sbj-ee"
REPO_NAME = "GitMgr"
REPO_SLUG = f"{REPO_OWNER}/{REPO_NAME}"
LATEST_RELEASE_API_PATH = f"repos/{REPO_SLUG}/releases/latest"
LATEST_RELEASE_API_URL = f"https://api.github.com/{LATEST_RELEASE_API_PATH}"
RELEASES_PAGE_URL = f"https://github.com/{REPO_SLUG}/releases"

SUMS_NAME = "SHA256SUMS"
SIG_NAME = "SHA256SUMS.minisig"

MIN_SECONDS_BETWEEN_CHECKS = 24 * 60 * 60  # automatic checks: at most daily


# ── Versions ──────────────────────────────────────────────────────────


def _is_numeric(s: str) -> bool:
    return s.isascii() and s.isdigit()


@dataclass(frozen=True)
class SemVer:
    """MAJOR.MINOR.PATCH[-PRERELEASE][+BUILD]; a leading "v" is allowed."""

    major: int = 0
    minor: int = 0
    patch: int = 0
    prerelease: tuple[str, ...] = ()
    valid: bool = False

    @classmethod
    def parse(cls, text: str) -> SemVer:
        s = (text or "").strip()
        if s[:1] in ("v", "V"):
            s = s[1:]
        s = s.split("+", 1)[0]  # build metadata is ignored
        pre = ""
        dash = s.find("-")
        if dash >= 0:
            pre = s[dash + 1:]
            s = s[:dash]
            if not pre:
                return cls()
        else:
            # PEP 440 prereleases as setuptools-scm writes them: 2.3.0rc1
            m = re.fullmatch(r"(\d+(?:\.\d+){0,2})(a|b|rc)(\d+)", s)
            if m:
                s, pre = m.group(1), f"{m.group(2)}.{m.group(3)}"
        parts = s.split(".")
        if not parts or len(parts) > 3:
            return cls()
        nums = [0, 0, 0]
        for i, p in enumerate(parts):
            if not _is_numeric(p) or len(p) > 9:
                return cls()
            nums[i] = int(p)
        pre_parts: tuple[str, ...] = ()
        if pre:
            pre_parts = tuple(pre.split("."))
            if any(not re.fullmatch(r"[0-9A-Za-z-]+", p) for p in pre_parts):
                return cls()
        return cls(nums[0], nums[1], nums[2], pre_parts, True)

    def __str__(self) -> str:
        s = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            s += "-" + ".".join(self.prerelease)
        return s

    @staticmethod
    def compare(a: SemVer, b: SemVer) -> int:
        """<0, 0, >0. A release ranks above its prereleases."""
        for x, y in ((a.major, b.major), (a.minor, b.minor), (a.patch, b.patch)):
            if x != y:
                return -1 if x < y else 1
        if not a.prerelease or not b.prerelease:
            if bool(a.prerelease) == bool(b.prerelease):
                return 0
            return 1 if not a.prerelease else -1
        for x, y in zip(a.prerelease, b.prerelease):
            nx, ny = _is_numeric(x), _is_numeric(y)
            if nx and ny:
                if int(x) != int(y):
                    return -1 if int(x) < int(y) else 1
            elif nx != ny:
                return -1 if nx else 1  # numeric identifiers sort first
            elif x != y:
                return -1 if x < y else 1
        if len(a.prerelease) != len(b.prerelease):
            return -1 if len(a.prerelease) < len(b.prerelease) else 1
        return 0


def is_newer_version(candidate: str, current: str) -> bool:
    """True when ``candidate`` is a valid version newer than ``current``."""
    c, r = SemVer.parse(candidate), SemVer.parse(current)
    return c.valid and r.valid and SemVer.compare(c, r) > 0


@dataclass(frozen=True)
class RunningVersion:
    """What the updater compares against, derived from the tag-based version.

    GitMgr has no version file: ``gitmgr.__version__`` comes from the git tag
    (``git describe`` in a checkout, setuptools-scm's ``_version.py`` in an
    installed or bundled build). ``release`` is the tag the build came from
    ("2.3.0" both for the exact v2.3.0 tag and for a dev build N commits after
    it); ``is_dev`` says the build isn't exactly that tag. ``valid`` is False
    for a build with no tag at all (``git describe`` fell back to a bare SHA,
    or "0.0.0+unknown"): GitMgr then can't tell what is newer and offers
    nothing automatically.
    """

    raw: str
    release: str
    is_dev: bool
    valid: bool


def running_version(raw: str) -> RunningVersion:
    from gitmgr.constants import split_version

    release, build = split_version(raw)
    v = SemVer.parse(release)
    if not v.valid or (v.major, v.minor, v.patch) == (0, 0, 0):
        return RunningVersion(raw, release, True, False)
    return RunningVersion(raw, str(v), bool(build), True)


# ── Release JSON ──────────────────────────────────────────────────────


@dataclass(frozen=True)
class ReleaseAsset:
    name: str
    url: str  # browser_download_url
    api_url: str = ""  # https://api.github.com/repos/.../releases/assets/<id>
    size: int = 0


@dataclass
class ReleaseInfo:
    tag: str
    version: SemVer
    name: str = ""
    notes: str = ""
    html_url: str = ""
    published_at: datetime | None = None
    draft: bool = False
    prerelease: bool = False
    assets: list[ReleaseAsset] = field(default_factory=list)

    @property
    def version_string(self) -> str:
        return str(self.version)

    def asset(self, name: str) -> ReleaseAsset | None:
        return next((a for a in self.assets if a.name == name), None)

    def linux_bundle_asset(self, machine: str | None = None) -> ReleaseAsset | None:
        """gitmgr-<version>-linux-<arch>.tar.gz for this machine, if shipped."""
        arch = normalize_arch(platform.machine() if machine is None else machine)
        if not arch:
            return None
        # build_linux.sh names the bundle from "git describe" (the tag minus "v").
        names = {
            f"gitmgr-{self.version_string}-linux-{arch}.tar.gz",
            f"gitmgr-{self.tag[1:] if self.tag[:1] in 'vV' else self.tag}-linux-{arch}.tar.gz",
        }
        return next((a for a in self.assets if a.name in names), None)

    def checksum_asset(self) -> ReleaseAsset | None:
        return self.asset(SUMS_NAME)

    def signature_asset(self) -> ReleaseAsset | None:
        return self.asset(SIG_NAME)


class ReleaseParseError(ValueError):
    pass


def normalize_arch(machine: str) -> str:
    m = (machine or "").strip().lower()
    if m in ("x86_64", "amd64", "x64"):
        return "x86_64"
    if m in ("aarch64", "arm64"):
        return "aarch64"
    return ""


def parse_release_json(data: bytes | str) -> ReleaseInfo:
    """Parse GET /repos/{owner}/{repo}/releases/latest. Raises ReleaseParseError."""
    try:
        obj = json.loads(data)
    except (ValueError, TypeError, RecursionError) as exc:
        raise ReleaseParseError("GitHub sent a reply GitMgr could not read.") from exc
    if not isinstance(obj, dict):
        raise ReleaseParseError("GitHub sent a reply GitMgr could not read.")
    tag = obj.get("tag_name")
    if not isinstance(tag, str) or not tag:
        raise ReleaseParseError("No published GitMgr release was found on GitHub.")
    version = SemVer.parse(tag)
    if not version.valid:
        raise ReleaseParseError(
            f"The latest release has a tag GitMgr doesn't understand ({tag[:40]})."
        )

    def _str(key: str) -> str:
        v = obj.get(key)
        return v if isinstance(v, str) else ""

    published = None
    if _str("published_at"):
        try:
            published = datetime.fromisoformat(_str("published_at").replace("Z", "+00:00"))
        except ValueError:
            published = None
    assets: list[ReleaseAsset] = []
    raw_assets = obj.get("assets")
    for a in raw_assets if isinstance(raw_assets, list) else []:
        if not isinstance(a, dict):
            continue
        name, url = a.get("name"), a.get("browser_download_url")
        if not isinstance(name, str) or not isinstance(url, str) or not name or not url:
            continue
        size = a.get("size")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            size = 0
        api_url = a.get("url")
        assets.append(ReleaseAsset(name, url, api_url if isinstance(api_url, str) else "", size))
    return ReleaseInfo(
        tag=tag, version=version, name=_str("name"), notes=_str("body"),
        html_url=_str("html_url"), published_at=published,
        draft=obj.get("draft") is True, prerelease=obj.get("prerelease") is True,
        assets=assets,
    )


# ── Trusted locations ─────────────────────────────────────────────────

_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._~+-]+$")
_ASSET_BASE_FOR_TESTS = ""


def set_release_asset_base_for_tests(base: str) -> None:
    """Tests serve assets from http://127.0.0.1:<port>; empty: back to github.com."""
    global _ASSET_BASE_FOR_TESTS
    _ASSET_BASE_FOR_TESTS = base.rstrip("/")


def _plain_segment(s: str) -> bool:
    return bool(_SEGMENT_RE.match(s)) and s not in (".", "..")


def _split(url: str):
    try:
        u = urlsplit(url)
        return u, u.port
    except ValueError:
        return None, None


def is_trusted_release_page_url(url: str) -> bool:
    u, port = _split(url)
    return (u is not None and u.scheme == "https" and u.hostname == "github.com"
            and port is None and not u.username and not u.password
            and u.path.startswith(f"/{REPO_SLUG}/releases"))


def is_trusted_asset_url(url: str, tag: str, name: str) -> bool:
    """Exactly https://github.com/sbj-ee/GitMgr/releases/download/<tag>/<name>."""
    if not _plain_segment(tag) or not _plain_segment(name):
        return False
    u, port = _split(url)
    if u is None or u.username or u.password or u.query or u.fragment:
        return False
    if _ASSET_BASE_FOR_TESTS:
        b = urlsplit(_ASSET_BASE_FOR_TESTS)
        return (u.scheme == b.scheme and u.hostname == b.hostname and port == b.port
                and u.path == f"{b.path}/download/{tag}/{name}")
    return (u.scheme == "https" and u.hostname == "github.com" and port is None
            and u.path == f"/{REPO_SLUG}/releases/download/{tag}/{name}")


def is_trusted_asset_api_url(url: str) -> bool:
    """https://api.github.com/repos/sbj-ee/GitMgr/releases/assets/<id>."""
    u, port = _split(url)
    return (u is not None and u.scheme == "https" and u.hostname == "api.github.com"
            and port is None and not u.username and not u.password
            and not u.query and not u.fragment
            and re.fullmatch(rf"/repos/{REPO_SLUG}/releases/assets/\d+", u.path) is not None)


def is_trusted_asset_redirect(url: str) -> bool:
    """Where GitHub may redirect an asset download: its release-asset hosts."""
    u, port = _split(url)
    if u is None or u.username or u.password:
        return False
    if _ASSET_BASE_FOR_TESTS:
        b = urlsplit(_ASSET_BASE_FOR_TESTS)
        if u.scheme == b.scheme and u.hostname == b.hostname and port == b.port:
            return True
    return u.scheme == "https" and port is None and u.hostname in (
        "release-assets.githubusercontent.com",
        "objects.githubusercontent.com",
    )


def expected_signed_comment(tag: str) -> str:
    """The trusted comment the release workflow signs SHA256SUMS with."""
    return f"GitMgr {tag} SHA256SUMS"


# ── SHA256SUMS ────────────────────────────────────────────────────────

_SUM_LINE_RE = re.compile(r"^([0-9a-fA-F]{64}) [ *](.+)$")


def checksum_for(sha256sums: bytes, file_name: str) -> str:
    """Lower-case hex for ``file_name`` from a sha256sum listing, or ""."""
    for raw in sha256sums.split(b"\n"):
        line = raw.decode("utf-8", "replace").strip()
        m = _SUM_LINE_RE.match(line)
        if not m:
            continue
        name = m.group(2).strip()
        if name.startswith("./"):
            name = name[2:]
        if name == file_name:
            return m.group(1).lower()
    return ""


def sha256_of_file(path) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


class ChecksumError(ValueError):
    pass


def verify_checksum(path, sha256sums: bytes, file_name: str) -> str:
    """Return the verified hex digest, or raise ChecksumError saying why."""
    expected = checksum_for(sha256sums, file_name)
    if not expected:
        if not sha256sums.strip():
            raise ChecksumError(
                "The release's SHA256SUMS file is empty, so the update was not installed."
            )
        raise ChecksumError(
            "SHA256SUMS does not list the update package, so it can't be verified "
            "and was not installed."
        )
    actual = sha256_of_file(path)
    if not actual:
        raise ChecksumError("The downloaded update could not be read, so it was not installed.")
    if actual != expected:
        raise ChecksumError(
            "The downloaded update does not match its published SHA256 checksum, "
            f"so it was not installed.\nExpected: {expected}\nGot:      {actual}"
        )
    return actual


# ── Policy ────────────────────────────────────────────────────────────


def should_check_at_startup(enabled: bool, last_check: datetime | None, now: datetime) -> bool:
    """Automatic check: enabled, and the last one is at least a day old."""
    if not enabled:
        return False
    if last_check is None:
        return True
    if last_check.tzinfo is None:
        last_check = last_check.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    age = (now - last_check).total_seconds()
    # A clock set back (negative age) allows a check rather than blocking it.
    return age < 0 or age >= MIN_SECONDS_BETWEEN_CHECKS


def should_offer(release: ReleaseInfo, current: RunningVersion,
                 skipped_version: str, manual: bool) -> bool:
    """Offer ``release``? It must be newer than the running release.

    A build with no usable version (no tag) is never offered anything. A
    skipped tag only stays quiet for automatic checks, and anything newer
    than the skipped one is offered again.
    """
    if release.draft or release.prerelease or not current.valid:
        return False
    if not is_newer_version(release.tag, current.release):
        return False
    if manual or not skipped_version:
        return True
    skipped = SemVer.parse(skipped_version)
    if skipped.valid:
        return SemVer.compare(release.version, skipped) > 0
    return release.tag != skipped_version
