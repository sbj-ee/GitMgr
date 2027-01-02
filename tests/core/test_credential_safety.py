"""Logins only go where they belong, and never onto a command line."""

import base64
import http.server
import os
import subprocess
import threading
from unittest.mock import patch

import pytest

from gitmgr.core import credentials, terminal_ops
from gitmgr.core.remote_url_parser import parse_remote_url, redact_url


@pytest.fixture
def server():
    """Start HTTP servers; each records (path, Authorization) per request."""
    started = []

    def start(respond, address="127.0.0.1"):
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                auth = self.headers.get("Authorization")
                seen.append(auth and base64.b64decode(auth.split()[1]).decode())
                status, headers = respond(auth)
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        srv = http.server.HTTPServer((address, 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        started.append(srv)
        return f"http://{address}:{srv.server_port}", seen

    yield start
    for srv in started:
        srv.shutdown()
        srv.server_close()


def test_credential_request_uses_real_protocol_and_port():
    request = credentials._credential_request
    assert request("https://h/o/r") == "protocol=https\nhost=h\n\n"
    assert request("http://h:3000/o/r") == "protocol=http\nhost=h:3000\n\n"
    assert request("https://me:pw@h/r") == "protocol=https\nhost=h\nusername=me\n\n"


@pytest.mark.parametrize("url", [
    "https://h\nhost=github.com/r", "https://a%0ahost=github.com@h/r", "git@h:o/r",
    "https://",
])
def test_credential_request_rejects_unusable_urls(url):
    assert credentials._credential_request(url) is None


def test_https_login_is_not_used_for_http(tmp_path, monkeypatch):
    store = tmp_path / "store"
    store.write_text("https://me:SECRET@example.com\n")
    config = tmp_path / "config"
    config.write_text(f"[credential]\n\thelper = store --file={store}\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    monkeypatch.setenv("GIT_ASKPASS", "false")
    assert credentials.get_credential_for_url("https://example.com/r") == ("me", "SECRET")
    assert credentials.get_credential_for_url("http://example.com/r") is None


def test_approve_rejects_line_breaks():
    with patch("gitmgr.core.credentials.subprocess_env.run") as run:
        assert not credentials.git_credential_approve("h", "me", "x\nhost=github.com")
    run.assert_not_called()


def test_token_test_does_not_follow_redirects(server, monkeypatch):
    other, other_seen = server(lambda auth: (200, {}), "127.0.0.1")
    first, first_seen = server(lambda auth: (302, {"Location": other}))
    real = credentials.urllib.request.Request
    monkeypatch.setattr(
        credentials.urllib.request, "Request", lambda url: real(first + "/api/v3/user")
    )
    assert credentials.verify_credential("git.example.com", "me", "SECRET") is False
    assert first_seen == ["me:SECRET"]
    assert other_seen == []


class TestRemoteAccessCheck:
    ASK = {"WWW-Authenticate": 'Basic realm="x"'}

    def test_login_is_sent_but_not_on_the_command_line(self, server, monkeypatch):
        url, seen = server(lambda auth: (401, self.ASK))
        commands = []
        real = subprocess.run

        def spy(cmd, **kwargs):
            commands.append(cmd)
            return real(cmd, **kwargs)

        monkeypatch.setattr(subprocess, "run", spy)
        ok, message = credentials.check_git_remote_access(f"{url}/r", "me", "S%E'C\"RET")
        assert not ok
        assert "me:S%E'C\"RET" in seen
        assert "RET" not in str(commands) + message

    def test_login_embedded_in_url(self, server):
        url, seen = server(lambda auth: (401, self.ASK))
        _, message = credentials.check_git_remote_access(
            url.replace("://", "://me:SECRET@") + "/r"
        )
        assert "me:SECRET" in seen
        assert "SECRET" not in message

    def test_redirect_target_does_not_get_the_login(self, server):
        other, other_seen = server(lambda auth: (401, self.ASK))
        url, _ = server(
            lambda auth: (302, {"Location": f"{other}/r/info/refs?service=git-upload-pack"})
        )
        credentials.check_git_remote_access(f"{url}/r", "me", "SECRET")
        assert "me:SECRET" not in other_seen

    def test_url_is_not_an_option(self, tmp_path):
        marker = tmp_path / "ran"
        credentials.check_git_remote_access(f"--upload-pack=touch {marker};")
        assert not marker.exists()


def test_login_is_removed_from_links_and_logs():
    info = parse_remote_url("https://me:TOKEN@github.com/o/r.git")
    assert info.host == "github.com"
    assert info.base_url == "https://github.com/o/r"
    assert redact_url("https://TOKEN@h:1/r") == "https://h:1/r"
    assert redact_url("git@github.com:o/r") == "git@github.com:o/r"
    assert redact_url("https://h/o@x/r") == "https://h/o@x/r"


def test_xterm_gets_the_folder_without_a_shell(tmp_path):
    folder = tmp_path / "x'; touch INJECTED; echo '"
    folder.mkdir()
    with patch.object(terminal_ops.platform, "system", return_value="Linux"), \
         patch.object(terminal_ops.shutil, "which", lambda n: n if n == "xterm" else None), \
         patch.object(terminal_ops, "launch") as launch:
        terminal_ops.open_terminal(str(folder))
    assert launch.call_args.args[0] == ["xterm"]
    assert launch.call_args.kwargs["cwd"] == str(folder)


def test_temp_files_are_removed(tmp_path):
    from gitmgr.core import temp_files

    folder = temp_files.make_temp_dir("gitmgr_test_")
    assert os.path.isdir(folder)
    temp_files.cleanup()
    assert not os.path.exists(folder)
