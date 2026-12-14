"""Updater transports and the download-and-verify pipeline (no real GitHub)."""

from __future__ import annotations

import http.server
import io
import subprocess
import threading
from pathlib import Path

import pytest

from gitmgr.core import update as upd
from gitmgr.core import update_fetch as uf
from gitmgr.core.update_signing_key import set_update_signing_public_key_for_tests
from tests.update_helpers import MinisignTestSigner, make_bundle, release_dict, release_json, sha256sums

TAG = "v9.9.9"
PKG = "gitmgr-9.9.9-linux-x86_64.tar.gz"


class FakeTransport:
    label = "fake"

    def __init__(self, files: dict[str, bytes], release: bytes | None = None,
                 error: str | None = None):
        self.files = files
        self.release = release
        self.error = error
        self.downloaded: list[str] = []

    def latest_release_json(self):
        if self.error:
            raise uf.UpdateError(self.error)
        return self.release

    def download(self, asset, tag, dest, max_bytes, progress=None, cancelled=None):
        self.downloaded.append(asset.name)
        if asset.name not in self.files:
            raise uf.UpdateError(f"Downloading {asset.name} failed: HTTP 404.")
        data = self.files[asset.name]
        uf._stream_to_file(io.BytesIO(data).read, dest, asset.name, len(data), max_bytes,
                           progress, cancelled)


@pytest.fixture
def signer():
    s = MinisignTestSigner()
    set_update_signing_public_key_for_tests(s.public_key)
    yield s
    set_update_signing_public_key_for_tests("")


@pytest.fixture
def signed_release(tmp_path, signer):
    pkg = make_bundle(tmp_path)
    sums = sha256sums(pkg)
    files = {PKG: pkg.read_bytes(), "SHA256SUMS": sums,
             "SHA256SUMS.minisig": signer.sign(sums, f"GitMgr {TAG} SHA256SUMS")}
    release = upd.parse_release_json(release_json(sizes={PKG: len(files[PKG])}))
    return release, files


# ── fetch_latest_release ──


def test_first_transport_that_answers_wins():
    a = FakeTransport({}, error="gh not signed in")
    b = FakeTransport({}, release=release_json())
    release, used = uf.fetch_latest_release([a, b])
    assert used is b and release.tag == TAG


def test_all_transports_failing_reports_last_error():
    with pytest.raises(uf.UpdateError, match="second"):
        uf.fetch_latest_release([FakeTransport({}, error="first"),
                                 FakeTransport({}, error="second")])


def test_unreadable_release_json_is_an_update_error():
    with pytest.raises(uf.UpdateError, match="could not read"):
        uf.fetch_latest_release([FakeTransport({}, release=b"<html>")])


# ── download_verified_update ──


def test_good_signature_and_checksum_downloads_package(tmp_path, signed_release):
    release, files = signed_release
    t = FakeTransport(files)
    seen = []
    path, digest = uf.download_verified_update(release, t, tmp_path / "dl", machine="x86_64",
                                               progress=lambda n, r, tot: seen.append(n))
    assert path.read_bytes() == files[PKG]
    assert digest == upd.sha256_of_file(path)
    # SHA256SUMS and its signature come first; the package only after they verify.
    assert t.downloaded == ["SHA256SUMS", "SHA256SUMS.minisig", PKG]
    assert PKG in seen


def test_bad_signature_downloads_nothing_else(tmp_path, signed_release):
    release, files = signed_release
    files["SHA256SUMS"] = files["SHA256SUMS"].replace(b" ", b"  ", 1)
    t = FakeTransport(files)
    with pytest.raises(uf.UpdateError, match="signature check failed.*does not match"):
        uf.download_verified_update(release, t, tmp_path / "dl", machine="x86_64")
    assert PKG not in t.downloaded


def test_signature_by_another_key_rejected(tmp_path, signed_release):
    release, files = signed_release
    other = MinisignTestSigner()
    files["SHA256SUMS.minisig"] = other.sign(files["SHA256SUMS"], f"GitMgr {TAG} SHA256SUMS")
    with pytest.raises(uf.UpdateError, match="different key"):
        uf.download_verified_update(release, FakeTransport(files), tmp_path / "dl",
                                    machine="x86_64")


def test_signature_for_another_tag_rejected(tmp_path, signed_release, signer):
    release, files = signed_release
    files["SHA256SUMS.minisig"] = signer.sign(files["SHA256SUMS"], "GitMgr v1.0.0 SHA256SUMS")
    with pytest.raises(uf.UpdateError, match="different release"):
        uf.download_verified_update(release, FakeTransport(files), tmp_path / "dl",
                                    machine="x86_64")


def test_missing_signature_asset_refused(tmp_path, signed_release):
    _release, files = signed_release
    release = upd.parse_release_json(release_json(names=(PKG, "SHA256SUMS")))
    t = FakeTransport(files)
    with pytest.raises(uf.UpdateError, match="not signed"):
        uf.download_verified_update(release, t, tmp_path / "dl", machine="x86_64")
    assert t.downloaded == []


def test_missing_signature_file_download_refused(tmp_path, signed_release):
    release, files = signed_release
    del files["SHA256SUMS.minisig"]
    with pytest.raises(uf.UpdateError, match="404"):
        uf.download_verified_update(release, FakeTransport(files), tmp_path / "dl",
                                    machine="x86_64")


def test_empty_signature_file_refused(tmp_path, signed_release):
    release, files = signed_release
    files["SHA256SUMS.minisig"] = b""
    with pytest.raises(uf.UpdateError, match="not in minisign format"):
        uf.download_verified_update(release, FakeTransport(files), tmp_path / "dl",
                                    machine="x86_64")


def test_checksum_mismatch_deletes_package(tmp_path, signed_release):
    release, files = signed_release
    files[PKG] = files[PKG][:-1] + b"X"
    with pytest.raises(uf.UpdateError, match="does not match its published SHA256"):
        uf.download_verified_update(release, FakeTransport(files), tmp_path / "dl",
                                    machine="x86_64")
    assert not (tmp_path / "dl" / PKG).exists()


def test_package_not_listed_in_sums_refused(tmp_path, signed_release, signer):
    release, files = signed_release
    files["SHA256SUMS"] = b"a" * 64 + b"  something-else.tar.gz\n"
    files["SHA256SUMS.minisig"] = signer.sign(files["SHA256SUMS"], f"GitMgr {TAG} SHA256SUMS")
    t = FakeTransport(files)
    with pytest.raises(uf.UpdateError, match="does not list"):
        uf.download_verified_update(release, t, tmp_path / "dl", machine="x86_64")
    assert PKG not in t.downloaded


def test_oversized_package_refused(tmp_path, signed_release):
    release, files = signed_release
    files[PKG] += b"x" * 10  # bigger than the size the release JSON declared
    with pytest.raises(uf.UpdateError, match="larger than expected"):
        uf.download_verified_update(release, FakeTransport(files), tmp_path / "dl",
                                    machine="x86_64")


def test_no_bundle_for_this_machine(tmp_path, signed_release):
    release, files = signed_release
    with pytest.raises(uf.UpdateError, match="no Linux bundle"):
        uf.download_verified_update(release, FakeTransport(files), tmp_path / "dl",
                                    machine="aarch64")


def test_build_without_key_refuses(tmp_path, signed_release):
    release, files = signed_release
    set_update_signing_public_key_for_tests("not-a-key")
    with pytest.raises(uf.UpdateError, match="no update signing key"):
        uf.download_verified_update(release, FakeTransport(files), tmp_path / "dl",
                                    machine="x86_64")


def test_cancel_stops_download(tmp_path, signed_release):
    release, files = signed_release
    with pytest.raises(uf.Cancelled):
        uf.download_verified_update(release, FakeTransport(files), tmp_path / "dl",
                                    machine="x86_64", cancelled=lambda: True)


# ── GhCliTransport (subprocess mocked; never runs real gh) ──


class _FakePopen:
    def __init__(self, out: bytes, err: bytes = b"", rc: int = 0):
        self.stdout = io.BytesIO(out)
        self.stderr = io.BytesIO(err)
        self._rc = rc
        self.killed = False

    def wait(self, timeout=None):
        return self._rc

    def kill(self):
        self.killed = True


def test_gh_latest_release(monkeypatch):
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, release_json(), b"")

    monkeypatch.setattr(uf.subprocess, "run", fake_run)
    data = uf.GhCliTransport("/usr/bin/gh").latest_release_json()
    assert upd.parse_release_json(data).tag == TAG
    assert calls[0][:2] == ["/usr/bin/gh", "api"]
    assert calls[0][-1] == "repos/sbj-ee/GitMgr/releases/latest"


def test_gh_latest_release_errors(monkeypatch):
    monkeypatch.setattr(uf.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(
        cmd, 1, b"", b"gh: Not Found (HTTP 404)\n"))
    with pytest.raises(uf.UpdateError, match="No published GitMgr release"):
        uf.GhCliTransport("gh").latest_release_json()
    monkeypatch.setattr(uf.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(
        cmd, 4, b"", b"To get started with GitHub CLI, please run:  gh auth login\n"))
    with pytest.raises(uf.UpdateError, match="gh auth login"):
        uf.GhCliTransport("gh").latest_release_json()


def test_gh_download_uses_asset_api_path(monkeypatch, tmp_path):
    seen = {}

    def fake_popen(cmd, **kw):
        seen["cmd"] = cmd
        return _FakePopen(b"payload")

    monkeypatch.setattr(uf.subprocess, "Popen", fake_popen)
    release = upd.parse_release_json(release_json())
    asset = release.checksum_asset()
    uf.GhCliTransport("gh").download(asset, TAG, tmp_path / "s", 100)
    assert (tmp_path / "s").read_bytes() == b"payload"
    assert seen["cmd"][-1] == "repos/sbj-ee/GitMgr/releases/assets/101"
    assert "Accept: application/octet-stream" in seen["cmd"]


def test_gh_download_refuses_foreign_asset(monkeypatch, tmp_path):
    monkeypatch.setattr(uf.subprocess, "Popen", lambda *a, **k: pytest.fail("ran gh"))
    asset = upd.ReleaseAsset("SHA256SUMS", "u",
                             "https://api.github.com/repos/evil/x/releases/assets/1")
    with pytest.raises(uf.UpdateError, match="not hosted"):
        uf.GhCliTransport("gh").download(asset, TAG, tmp_path / "s", 100)


def test_gh_download_failure_and_oversize(monkeypatch, tmp_path):
    asset = upd.parse_release_json(release_json()).checksum_asset()
    monkeypatch.setattr(uf.subprocess, "Popen",
                        lambda *a, **k: _FakePopen(b"", b"HTTP 404: Not Found\n", 1))
    with pytest.raises(uf.UpdateError, match="404"):
        uf.GhCliTransport("gh").download(asset, TAG, tmp_path / "s", 100)
    proc = _FakePopen(b"x" * 500)
    monkeypatch.setattr(uf.subprocess, "Popen", lambda *a, **k: proc)
    with pytest.raises(uf.UpdateError, match="larger than expected"):
        uf.GhCliTransport("gh").download(asset, TAG, tmp_path / "s", 100)
    assert proc.killed


def test_default_transports_prefer_gh(monkeypatch):
    monkeypatch.setattr(uf, "find_gh", lambda: "/usr/bin/gh")
    labels = [t.label for t in uf.default_transports()]
    assert labels == ["GitHub CLI", "HTTPS"]
    monkeypatch.setattr(uf, "find_gh", lambda: None)
    assert [t.label for t in uf.default_transports()] == ["HTTPS"]


# ── HttpsTransport against a local server ──


class _Handler(http.server.BaseHTTPRequestHandler):
    routes: dict = {}

    def do_GET(self):  # noqa: N802
        route = self.routes.get(self.path)
        if route is None:
            self.send_response(404)
            self.end_headers()
            return
        status, headers, body = route
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    upd.set_release_asset_base_for_tests(base)
    _Handler.routes = {}
    yield base, _Handler.routes
    upd.set_release_asset_base_for_tests("")
    httpd.shutdown()
    httpd.server_close()


def test_https_latest_release_and_404(server):
    base, routes = server
    routes["/latest"] = (200, {}, release_json())
    assert upd.parse_release_json(
        uf.HttpsTransport(api_url=base + "/latest").latest_release_json()).tag == TAG
    with pytest.raises(uf.UpdateError, match="couldn't find GitMgr's latest release"):
        uf.HttpsTransport(api_url=base + "/missing").latest_release_json()


def test_https_rate_limit_message(server):
    base, routes = server
    routes["/latest"] = (403, {"X-RateLimit-Remaining": "0"}, b"{}")
    with pytest.raises(uf.UpdateError, match="rate limit"):
        uf.HttpsTransport(api_url=base + "/latest").latest_release_json()


def test_https_download_follows_trusted_redirect(server, tmp_path):
    base, routes = server
    routes[f"/download/{TAG}/SHA256SUMS"] = (302, {"Location": base + "/blob/1"}, b"")
    routes["/blob/1"] = (200, {}, b"sums")
    asset = upd.ReleaseAsset("SHA256SUMS", f"{base}/download/{TAG}/SHA256SUMS")
    uf.HttpsTransport().download(asset, TAG, tmp_path / "s", 100)
    assert (tmp_path / "s").read_bytes() == b"sums"


def test_https_download_blocks_untrusted_redirect(server, tmp_path):
    base, routes = server
    routes[f"/download/{TAG}/SHA256SUMS"] = (302, {"Location": "http://evil.example.com/x"}, b"")
    asset = upd.ReleaseAsset("SHA256SUMS", f"{base}/download/{TAG}/SHA256SUMS")
    with pytest.raises(uf.UpdateError, match="redirected away"):
        uf.HttpsTransport().download(asset, TAG, tmp_path / "s", 100)


def test_https_download_refuses_untrusted_url(tmp_path):
    asset = upd.ReleaseAsset("SHA256SUMS", "https://evil.example.com/SHA256SUMS")
    with pytest.raises(uf.UpdateError, match="not hosted"):
        uf.HttpsTransport().download(asset, TAG, tmp_path / "s", 100)


def test_https_end_to_end_signed_release(server, tmp_path, signer):
    base, routes = server
    pkg = make_bundle(tmp_path)
    sums = sha256sums(pkg)
    for name, data in ((PKG, pkg.read_bytes()), ("SHA256SUMS", sums),
                       ("SHA256SUMS.minisig", signer.sign(sums, f"GitMgr {TAG} SHA256SUMS"))):
        routes[f"/download/{TAG}/{name}"] = (200, {}, data)
    d = release_dict()
    for a in d["assets"]:
        a["browser_download_url"] = f"{base}/download/{TAG}/{a['name']}"
    routes["/latest"] = (200, {}, __import__("json").dumps(d).encode())
    t = uf.HttpsTransport(api_url=base + "/latest")
    release, used = uf.fetch_latest_release([t])
    path, _ = uf.download_verified_update(release, used, tmp_path / "dl", machine="x86_64")
    assert path.read_bytes() == pkg.read_bytes()


def test_find_gh_falls_back_to_common_dirs(monkeypatch, tmp_path):
    gh = tmp_path / "gh"
    gh.write_text("#!/bin/sh\n")
    gh.chmod(0o755)
    monkeypatch.setattr(uf.shutil, "which", lambda name: None)
    monkeypatch.setattr(uf, "_GH_FALLBACK_DIRS", (str(tmp_path / "nope"), str(tmp_path)))
    assert uf.find_gh() == str(gh)
    monkeypatch.setattr(uf, "_GH_FALLBACK_DIRS", ())
    assert uf.find_gh() is None


def test_stream_to_file_is_private(tmp_path):
    dest = tmp_path / "f"
    uf._stream_to_file(io.BytesIO(b"abc").read, dest, "f", 3, 10, None, None)
    assert (dest.stat().st_mode & 0o777) == 0o600
    assert Path(dest).read_bytes() == b"abc"
