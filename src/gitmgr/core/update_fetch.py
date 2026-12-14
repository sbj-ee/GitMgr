"""Fetching the latest release and its signed assets (no Qt).

GitMgr's repository is private, so the GitHub API answers 404 to anonymous
requests. The updater therefore asks the GitHub CLI (``gh``, which GitMgr
already uses for pull requests) first: ``gh api`` carries the user's own
login, so GitMgr never sees or stores a token. When ``gh`` is missing or not
signed in, it falls back to anonymous HTTPS, which works once the
repository (or a releases mirror) is public.

Either way the transport is untrusted: nothing is installed unless
SHA256SUMS verifies against the release key compiled into the app
(``core/minisign.py``) and the package matches SHA256SUMS. Downloads only go
to the exact asset locations of this repository and to GitHub's
release-asset hosts.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Protocol
from urllib.parse import urlsplit

from gitmgr.core import update as upd
from gitmgr.core.minisign import MinisignError, MinisignPublicKey, verify
from gitmgr.core.update_signing_key import update_signing_public_key

ProgressFn = Callable[[str, int, int], None]  # asset name, received, total (-1)
CancelledFn = Callable[[], bool]

MAX_RELEASE_JSON = 2 * 1024 * 1024
MAX_SUMS = 64 * 1024
MAX_SIG = 4 * 1024
MAX_PACKAGE = 1024 * 1024 * 1024
_CHUNK = 256 * 1024

# Where gh usually lives when GitMgr is started from a desktop launcher
# with a minimal PATH.
_GH_FALLBACK_DIRS = ("/usr/bin", "/usr/local/bin", "/opt/homebrew/bin",
                     str(Path.home() / ".local/bin"), "/snap/bin")


class UpdateError(Exception):
    """A user-facing reason the check or download failed."""


class Cancelled(UpdateError):
    def __init__(self):
        super().__init__("The download was cancelled.")


class Transport(Protocol):
    label: str

    def latest_release_json(self) -> bytes: ...

    def download(self, asset: upd.ReleaseAsset, tag: str, dest: Path, max_bytes: int,
                 progress: ProgressFn | None, cancelled: CancelledFn | None) -> None: ...


def find_gh() -> str | None:
    found = shutil.which("gh")
    if found:
        return found
    for d in _GH_FALLBACK_DIRS:
        p = Path(d) / "gh"
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return None


def _stream_to_file(read: Callable[[int], bytes], dest: Path, name: str, total: int,
                    max_bytes: int, progress: ProgressFn | None,
                    cancelled: CancelledFn | None) -> int:
    received = 0
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as out:
        while True:
            if cancelled and cancelled():
                raise Cancelled()
            chunk = read(_CHUNK)
            if not chunk:
                break
            received += len(chunk)
            if received > max_bytes:
                raise UpdateError(f"{name} is larger than expected, so it was not downloaded.")
            out.write(chunk)
            if progress:
                progress(name, received, total)
    return received


class GhCliTransport:
    """``gh api`` with the user's own GitHub CLI login (works for private repos)."""

    label = "GitHub CLI"

    def __init__(self, gh: str, timeout: float = 30.0):
        self._gh = gh
        self._timeout = timeout

    def _env(self) -> dict[str, str]:
        from gitmgr.core.subprocess_env import clean_env

        # gh is an external program: don't hand it the bundle's library paths.
        env = clean_env()
        env.update({"GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1",
                    "NO_COLOR": "1", "GH_PAGER": "", "PAGER": "cat"})
        return env

    def latest_release_json(self) -> bytes:
        try:
            r = subprocess.run(
                [self._gh, "api", "-H", "Accept: application/vnd.github+json",
                 upd.LATEST_RELEASE_API_PATH],
                capture_output=True, timeout=self._timeout, env=self._env(),
                stdin=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise UpdateError(f"The GitHub CLI could not be run ({exc}).") from exc
        if r.returncode != 0:
            msg = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()
            detail = msg[-1][:200] if msg else f"exit status {r.returncode}"
            if "404" in detail or "Not Found" in detail:
                raise UpdateError("No published GitMgr release was found on GitHub.")
            raise UpdateError(f"The GitHub CLI could not reach GitHub: {detail}")
        if len(r.stdout) > MAX_RELEASE_JSON:
            raise UpdateError("GitHub sent a reply GitMgr could not read.")
        return r.stdout

    def download(self, asset, tag, dest, max_bytes, progress=None, cancelled=None):
        if not upd.is_trusted_asset_api_url(asset.api_url):
            raise UpdateError(f"{asset.name} is not hosted where GitMgr releases live.")
        path = urlsplit(asset.api_url).path.lstrip("/")
        try:
            proc = subprocess.Popen(
                [self._gh, "api", "-H", "Accept: application/octet-stream", path],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                env=self._env(),
            )
        except OSError as exc:
            raise UpdateError(f"The GitHub CLI could not be run ({exc}).") from exc
        try:
            _stream_to_file(proc.stdout.read, dest, asset.name, asset.size or -1,
                            max_bytes, progress, cancelled)
            err = proc.stderr.read(4096)
            rc = proc.wait(timeout=self._timeout)
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        finally:
            proc.stdout.close()
            proc.stderr.close()
        if rc != 0:
            detail = err.decode("utf-8", "replace").strip().splitlines()
            raise UpdateError(
                f"Downloading {asset.name} failed: {detail[-1][:200] if detail else rc}"
            )


class _GuardedRedirects(urllib.request.HTTPRedirectHandler):
    """Follow redirects only to GitHub's release-asset hosts, never with auth."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not upd.is_trusted_asset_redirect(newurl):
            raise UpdateError(
                "The download was redirected away from GitHub, so it was stopped."
            )
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.remove_header("Authorization")
        return new


class HttpsTransport:
    """Anonymous HTTPS to api.github.com (public repositories only)."""

    label = "HTTPS"

    def __init__(self, user_agent: str = "GitMgr", timeout: float = 15.0,
                 api_url: str = upd.LATEST_RELEASE_API_URL):
        self._ua = user_agent
        self._timeout = timeout
        self._api_url = api_url

    def latest_release_json(self) -> bytes:
        req = urllib.request.Request(self._api_url, headers={
            "Accept": "application/vnd.github+json", "User-Agent": self._ua,
        })
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                data = resp.read(MAX_RELEASE_JSON + 1)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise UpdateError(
                    "GitHub didn't show GitMgr's releases to an anonymous request. "
                    "The repository is private: install the GitHub CLI (gh) and run "
                    "\"gh auth login\" so GitMgr can check for updates."
                ) from exc
            if exc.code in (403, 429) and exc.headers.get("X-RateLimit-Remaining") == "0":
                raise UpdateError(
                    "GitHub's rate limit for update checks was reached. Try again later."
                ) from exc
            raise UpdateError(f"GitHub answered HTTP {exc.code}.") from exc
        except (urllib.error.URLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise UpdateError(f"GitMgr could not reach GitHub ({reason}).") from exc
        if len(data) > MAX_RELEASE_JSON:
            raise UpdateError("GitHub sent a reply GitMgr could not read.")
        return data

    def download(self, asset, tag, dest, max_bytes, progress=None, cancelled=None):
        if not upd.is_trusted_asset_url(asset.url, tag, asset.name):
            raise UpdateError(f"{asset.name} is not hosted where GitMgr releases live.")
        opener = urllib.request.build_opener(_GuardedRedirects())
        req = urllib.request.Request(asset.url, headers={"User-Agent": self._ua})
        try:
            with opener.open(req, timeout=self._timeout) as resp:
                length = resp.headers.get("Content-Length")
                total = int(length) if length and length.isdigit() else (asset.size or -1)
                _stream_to_file(resp.read, dest, asset.name, total, max_bytes,
                                progress, cancelled)
        except urllib.error.HTTPError as exc:
            raise UpdateError(f"Downloading {asset.name} failed: HTTP {exc.code}.") from exc
        except (urllib.error.URLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise UpdateError(f"Downloading {asset.name} failed ({reason}).") from exc


def default_transports(user_agent: str = "GitMgr") -> list[Transport]:
    transports: list[Transport] = []
    gh = find_gh()
    if gh:
        transports.append(GhCliTransport(gh))
    transports.append(HttpsTransport(user_agent))
    return transports


def fetch_latest_release(transports: list[Transport]) -> tuple[upd.ReleaseInfo, Transport]:
    """Ask each transport in turn; the first one that answers wins."""
    errors: list[str] = []
    for t in transports:
        try:
            return upd.parse_release_json(t.latest_release_json()), t
        except upd.ReleaseParseError as exc:
            raise UpdateError(str(exc)) from exc
        except UpdateError as exc:
            errors.append(str(exc))
    raise UpdateError(errors[-1] if errors else "No way to reach GitHub is available.")


def download_verified_update(release: upd.ReleaseInfo, transport: Transport, directory: Path,
                             machine: str | None = None,
                             progress: ProgressFn | None = None,
                             cancelled: CancelledFn | None = None) -> tuple[Path, str]:
    """Download SHA256SUMS, its signature and the Linux bundle into ``directory``.

    SHA256SUMS must carry a valid minisign signature by the release key,
    with the trusted comment naming this tag, before the package is even
    fetched; the package must then match SHA256SUMS. Returns (package path,
    verified sha256). Raises UpdateError otherwise.
    """
    try:
        key = MinisignPublicKey.parse(update_signing_public_key())
    except MinisignError as exc:
        raise UpdateError("This build of GitMgr has no update signing key, "
                          "so it can't install updates.") from exc
    sums_a, sig_a = release.checksum_asset(), release.signature_asset()
    pkg_a = release.linux_bundle_asset(machine)
    if pkg_a is None:
        raise UpdateError(f"GitMgr {release.version_string} has no Linux bundle "
                          "for this computer.")
    if sums_a is None or sig_a is None:
        raise UpdateError(f"GitMgr {release.version_string} is not signed (no "
                          f"{upd.SIG_NAME}), so GitMgr won't install it.")
    directory.mkdir(parents=True, exist_ok=True)
    sums_p, sig_p = directory / upd.SUMS_NAME, directory / upd.SIG_NAME
    transport.download(sums_a, release.tag, sums_p, MAX_SUMS, progress, cancelled)
    transport.download(sig_a, release.tag, sig_p, MAX_SIG, progress, cancelled)
    sums = sums_p.read_bytes()
    try:
        comment = verify(sums, sig_p.read_bytes(), key)
    except MinisignError as exc:
        raise UpdateError(f"The update's signature check failed: {exc}. "
                          "Nothing was installed.") from exc
    if comment != upd.expected_signed_comment(release.tag):
        raise UpdateError("The update's signature is for a different release "
                          f"(\"{comment[:80]}\"). Nothing was installed.")
    if not upd.checksum_for(sums, pkg_a.name):
        raise UpdateError("SHA256SUMS does not list the update package, so it "
                          "can't be verified and was not installed.")
    cap = min(pkg_a.size, MAX_PACKAGE) if pkg_a.size > 0 else MAX_PACKAGE
    pkg_p = directory / pkg_a.name
    transport.download(pkg_a, release.tag, pkg_p, cap, progress, cancelled)
    try:
        digest = upd.verify_checksum(pkg_p, sums, pkg_a.name)
    except upd.ChecksumError as exc:
        pkg_p.unlink(missing_ok=True)
        raise UpdateError(str(exc)) from exc
    return pkg_p, digest
