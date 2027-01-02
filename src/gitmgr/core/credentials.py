"""SSH and HTTPS credential resolution for pygit2 remote callbacks.

Tries credentials in this order:
1. SSH agent (if SSH URL)
2. Default SSH keys (~/.ssh/id_*)
3. Git credential helper (for HTTPS)

Also provides functions for managing git credential helper storage
(approve, reject, test, lookup).
"""

from __future__ import annotations

import base64
import hashlib
import os
import subprocess
from gitmgr.core import subprocess_env
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

import pygit2
from loguru import logger

from gitmgr.core.datatypes import SSHKeyInfo
from gitmgr.core.exceptions import CredentialError

# Key type preference order for sorting
_KEY_TYPE_ORDER = {"ed25519": 0, "ecdsa": 1, "rsa": 2, "dsa": 3, "unknown": 4}

# Map SSH public key type strings to short names
_KEY_TYPE_MAP = {
    "ssh-ed25519": "ed25519",
    "ssh-rsa": "rsa",
    "ssh-dss": "dsa",
}
# ecdsa variants
for _bits in ("256", "384", "521"):
    _KEY_TYPE_MAP[f"ecdsa-sha2-nistp{_bits}"] = "ecdsa"


def _find_ssh_key() -> Optional[tuple[str, str]]:
    """Find a usable SSH keypair in ~/.ssh/.

    Returns (public_key_path, private_key_path) or None.
    """
    ssh_dir = os.path.expanduser("~/.ssh")
    if not os.path.isdir(ssh_dir):
        return None

    key_names = ["id_ed25519", "id_rsa", "id_ecdsa", "id_dsa"]
    for name in key_names:
        priv = os.path.join(ssh_dir, name)
        pub = priv + ".pub"
        if os.path.isfile(priv) and os.path.isfile(pub):
            return (pub, priv)
    return None


def _parse_public_key(pub_path: str) -> tuple[str, str, str]:
    """Parse a .pub key file.

    Returns:
        (key_type, fingerprint, comment).
        Returns ("unknown", "", "") if the file cannot be parsed.
    """
    try:
        content = open(pub_path).read().strip()
        parts = content.split(None, 2)
        if len(parts) < 2:
            return ("unknown", "", "")
        type_str = parts[0]
        key_data = parts[1]
        comment = parts[2] if len(parts) > 2 else ""

        key_type = _KEY_TYPE_MAP.get(type_str, "unknown")

        # Compute SHA256 fingerprint
        try:
            raw = base64.b64decode(key_data)
            digest = hashlib.sha256(raw).digest()
            fp = base64.b64encode(digest).decode().rstrip("=")
            fingerprint = f"SHA256:{fp}"
        except Exception:
            fingerprint = ""

        return (key_type, fingerprint, comment)
    except (OSError, ValueError):
        return ("unknown", "", "")


def list_ssh_keys(ssh_dir: str | None = None) -> list[SSHKeyInfo]:
    """Discover all SSH key pairs in the given directory.

    Scans for private keys with known names and any file with a .pub sibling.

    Args:
        ssh_dir: Directory to scan. Defaults to ~/.ssh/.

    Returns:
        List of SSHKeyInfo sorted by type preference (ed25519 first).
    """
    if ssh_dir is None:
        ssh_dir = os.path.expanduser("~/.ssh")
    if not os.path.isdir(ssh_dir):
        return []

    seen: set[str] = set()
    keys: list[SSHKeyInfo] = []

    # Check standard key names first
    standard_names = ["id_ed25519", "id_rsa", "id_ecdsa", "id_dsa"]
    for name in standard_names:
        priv = os.path.join(ssh_dir, name)
        if os.path.isfile(priv):
            seen.add(priv)
            pub = priv + ".pub"
            has_pub = os.path.isfile(pub)
            if has_pub:
                key_type, fingerprint, comment = _parse_public_key(pub)
            else:
                key_type = name.replace("id_", "")
                fingerprint = ""
                comment = ""
            keys.append(SSHKeyInfo(
                name=name,
                private_path=priv,
                public_path=pub if has_pub else "",
                key_type=key_type,
                fingerprint=fingerprint,
                comment=comment,
                has_public_key=has_pub,
            ))

    # Scan for non-standard keys (any .pub file with a private key sibling)
    try:
        for entry in sorted(os.listdir(ssh_dir)):
            if not entry.endswith(".pub"):
                continue
            pub = os.path.join(ssh_dir, entry)
            priv = pub[:-4]  # strip .pub
            if priv in seen or not os.path.isfile(priv):
                continue
            seen.add(priv)
            name = os.path.splitext(entry)[0]  # strip .pub
            key_type, fingerprint, comment = _parse_public_key(pub)
            keys.append(SSHKeyInfo(
                name=name,
                private_path=priv,
                public_path=pub,
                key_type=key_type,
                fingerprint=fingerprint,
                comment=comment,
                has_public_key=True,
            ))
    except OSError:
        pass

    keys.sort(key=lambda k: _KEY_TYPE_ORDER.get(k.key_type, 4))
    return keys


def _credential_request(url: str) -> Optional[str]:
    """Describe *url* in the git credential protocol, or None if it can't be.

    The real protocol and port matter: a login saved for https://host must
    not be handed out for http://host, where it would travel unencrypted.
    """
    if any(c in url for c in "\r\n\0"):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    request = f"protocol={parts.scheme}\nhost={credential_host(url)}\n"
    if parts.username:
        request += f"username={urllib.parse.unquote(parts.username)}\n"
    # Decoded values could contain a newline and smuggle in another field.
    if request.count("\n") != (3 if parts.username else 2) or "\0" in request:
        return None
    return request + "\n"


def credential_host(url: str) -> str:
    """Host of an HTTP(S) URL as git stores it: with any explicit port."""
    return urllib.parse.urlsplit(url).netloc.rsplit("@", 1)[-1]


def get_credential_for_url(url: str) -> Optional[tuple[str, str]]:
    """Stored (username, password) for exactly this URL's protocol and host."""
    return _git_credential_fill(url)


def _git_credential_fill(url: str) -> Optional[tuple[str, str]]:
    """Use git credential fill to get HTTPS credentials.

    Returns (username, password) or None.
    """
    request = _credential_request(url)
    if request is None:
        return None
    try:
        proc = subprocess_env.run(
            ["git", "credential", "fill"],
            input=request,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0:
            return None

        creds = {}
        for line in proc.stdout.strip().split("\n"):
            if "=" in line:
                key, value = line.split("=", 1)
                creds[key] = value

        username = creds.get("username")
        password = creds.get("password")
        if username and password:
            return (username, password)
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        pass
    return None


def _extract_host(url: str) -> str:
    """Extract host from a URL."""
    if "://" in url:
        url = url.split("://", 1)[1]
    return url.split("/", 1)[0].split("@")[-1].split(":")[0]


extract_host = _extract_host


def is_ssh_url(url: str) -> bool:
    """Return True if the URL uses SSH transport."""
    return url.startswith("git@") or url.startswith("ssh://")


def is_https_url(url: str) -> bool:
    """Return True if the URL uses HTTPS transport."""
    return url.startswith("https://") or url.startswith("http://")


def is_authentication_error(message: str) -> bool:
    """Return True if an error message likely indicates an auth failure."""
    lowered = message.lower()
    auth_keywords = [
        "authentication",
        "credential",
        "401",
        "403",
        "invalid username or password",
        "bad credentials",
        "authorization failed",
        "could not read username",
        "permission denied",
        "publickey",
        "access rights",
        "auth",
    ]
    return any(kw in lowered for kw in auth_keywords)


def is_ssh_authentication_error(message: str) -> bool:
    """Return True if the error likely indicates SSH auth failure."""
    lowered = message.lower()
    ssh_keywords = [
        "publickey",
        "permission denied",
        "ssh",
        "key",
        "host key verification failed",
        "git@",
    ]
    return any(kw in lowered for kw in ssh_keywords)


def resolve_preferred_ssh_key(host: str) -> str | None:
    """Resolve the preferred SSH private key path for a host."""
    from gitmgr.utils.settings import SettingsManager

    settings = SettingsManager()
    host_keys = settings.ssh_host_keys
    if host in host_keys and host_keys[host]:
        return host_keys[host]
    default = settings.default_ssh_key
    return default if default else None


def check_ssh_connection(
    host: str,
    preferred_ssh_key: str | None = None,
) -> tuple[bool, str]:
    """Test SSH authentication to a git host via ``ssh -T git@host``."""

    cmd = [
        "ssh",
        "-T",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=accept-new",
    ]
    if preferred_ssh_key:
        cmd.extend(["-i", preferred_ssh_key])
    cmd.append(f"git@{host}")

    try:
        proc = subprocess_env.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        return False, str(exc)

    output = (proc.stdout or "") + (proc.stderr or "")
    if "successfully authenticated" in output.lower():
        return True, output.strip() or "SSH authentication succeeded."
    if proc.returncode == 0:
        return True, output.strip() or "SSH connection succeeded."
    return False, output.strip() or f"SSH test failed (exit {proc.returncode})."


def check_git_remote_access(
    url: str,
    username: str | None = None,
    password: str | None = None,
    preferred_ssh_key: str | None = None,
) -> tuple[bool, str]:
    """Verify git can read from a remote URL via ``git ls-remote``."""
    import shlex

    test_url = url
    env = os.environ.copy()
    if is_https_url(url):
        # Command lines are visible to other users of this computer, so the
        # login goes through the environment and a one-off credential helper.
        try:
            parts = urllib.parse.urlsplit(url)
        except ValueError as exc:
            return False, f"Invalid URL: {exc}"
        host = credential_host(url)
        test_url = urllib.parse.urlunsplit(parts._replace(netloc=host))
        if not (username and password):
            username = urllib.parse.unquote(parts.username or "")
            password = urllib.parse.unquote(parts.password or "")
        if username and password:
            if any(c in username + password for c in "\r\n\0"):
                return False, "The username or token contains a line break."
            # Scoped to this host, so a redirect elsewhere doesn't get it. The
            # empty value first turns off the user's own helpers.
            key = f"credential.{parts.scheme}://{host}.helper"
            helper = (
                '!f() { test "$1" = get && printf "username=%s\\npassword=%s\\n" '
                '"$GITMGR_TEST_USERNAME" "$GITMGR_TEST_PASSWORD"; }; f'
            )
            env.update({
                "GIT_CONFIG_COUNT": "2",
                "GIT_CONFIG_KEY_0": key,
                "GIT_CONFIG_VALUE_0": "",
                "GIT_CONFIG_KEY_1": key,
                "GIT_CONFIG_VALUE_1": helper,
                "GITMGR_TEST_USERNAME": username,
                "GITMGR_TEST_PASSWORD": password,
                "GIT_TERMINAL_PROMPT": "0",
            })
    if preferred_ssh_key:
        env["GIT_SSH_COMMAND"] = (
            f"ssh -i {shlex.quote(preferred_ssh_key)} "
            "-o BatchMode=yes -o StrictHostKeyChecking=accept-new"
        )

    try:
        proc = subprocess_env.run(
            ["git", "ls-remote", "--", test_url, "HEAD"],
            capture_output=True,
            text=True,
            timeout=30,
            env=env,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        return False, str(exc)

    output = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode == 0 and output.strip():
        return True, "Remote access verified."
    return False, output.strip() or f"Remote test failed (exit {proc.returncode})."


def get_gh_auth_status() -> dict[str, object]:
    """Return GitHub CLI availability and authentication status."""
    import shutil

    if not shutil.which("gh"):
        return {
            "available": False,
            "authenticated": False,
            "detail": "GitHub CLI (gh) is not installed.",
        }

    try:
        proc = subprocess_env.run(
            ["gh", "auth", "status"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        return {
            "available": True,
            "authenticated": False,
            "detail": str(exc),
        }

    detail = (proc.stdout or "") + (proc.stderr or "")
    detail = detail.strip() or f"gh auth status exited with {proc.returncode}"
    return {
        "available": True,
        "authenticated": proc.returncode == 0,
        "detail": detail,
    }


def launch_gh_auth_login() -> tuple[bool, str]:
    """Start ``gh auth login`` using the web flow."""
    import shutil

    if not shutil.which("gh"):
        return False, "GitHub CLI (gh) is not installed."

    try:
        proc = subprocess_env.run(
            ["gh", "auth", "login", "--web", "--git-protocol", "https"],
            timeout=300,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        return False, str(exc)

    if proc.returncode == 0:
        return True, "GitHub CLI authentication completed."
    return False, f"gh auth login failed (exit {proc.returncode})."


def git_credential_approve(host: str, username: str, password: str) -> bool:
    """Store credentials via ``git credential approve``.

    Args:
        host: The hostname (e.g. "github.com").
        username: The username.
        password: The password or Personal Access Token.

    Returns:
        True if the command succeeded.
    """
    if any(c in value for value in (host, username, password) for c in "\r\n\0"):
        return False
    try:
        proc = subprocess_env.run(
            ["git", "credential", "approve"],
            input=f"protocol=https\nhost={host}\nusername={username}\npassword={password}\n\n",
            capture_output=True,
            text=True,
            timeout=10,
        )
        logger.debug("git credential approve for {}: rc={}", host, proc.returncode)
        return proc.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        logger.debug("git credential approve failed: {}", exc)
        return False


def git_credential_reject(host: str, username: str, password: str) -> bool:
    """Remove credentials via ``git credential reject``.

    Args:
        host: The hostname (e.g. "github.com").
        username: The username.
        password: The password (required by the git credential protocol).

    Returns:
        True if the command succeeded.
    """
    if any(c in value for value in (host, username, password) for c in "\r\n\0"):
        return False
    try:
        proc = subprocess_env.run(
            ["git", "credential", "reject"],
            input=f"protocol=https\nhost={host}\nusername={username}\npassword={password}\n\n",
            capture_output=True,
            text=True,
            timeout=10,
        )
        logger.debug("git credential reject for {}: rc={}", host, proc.returncode)
        return proc.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        logger.debug("git credential reject failed: {}", exc)
        return False


def get_stored_credential(host: str) -> Optional[tuple[str, str]]:
    """Check if credentials exist for a host via ``git credential fill``.

    Returns (username, password) if found, None otherwise.
    """
    return _git_credential_fill(f"https://{host}/")


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """Treat a redirect as an error: urllib would forward the login with it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open_without_redirects(req: urllib.request.Request, timeout: float):
    return urllib.request.build_opener(_NoRedirects).open(req, timeout=timeout)


def verify_credential(host: str, username: str, password: str) -> bool:
    """Test credentials by making an authenticated API call.

    For github.com, uses ``https://api.github.com/user``.
    For other hosts, uses ``https://<host>/api/v3/user`` (GitHub Enterprise).

    Returns True if the credentials are valid.
    """
    if host == "github.com":
        api_url = "https://api.github.com/user"
    else:
        api_url = f"https://{host}/api/v3/user"

    auth_string = base64.b64encode(f"{username}:{password}".encode()).decode()

    req = urllib.request.Request(api_url)
    req.add_header("Authorization", f"Basic {auth_string}")
    req.add_header("User-Agent", "GitMgr")

    try:
        with _open_without_redirects(req, timeout=10) as resp:
            return resp.status == 200
    except (urllib.error.HTTPError, urllib.error.URLError, OSError) as exc:
        logger.debug("Credential test failed for {}: {}", host, exc)
        return False


def make_credentials_callback(
    username: Optional[str] = None,
    password: Optional[str] = None,
    preferred_ssh_key: Optional[str] = None,
):
    """Create a pygit2 credentials callback function.

    Args:
        username: Optional override username for HTTPS.
        password: Optional override password for HTTPS.
        preferred_ssh_key: Optional path to a preferred SSH private key.

    Returns:
        A callback suitable for pygit2.RemoteCallbacks(credentials=...).
    """

    def callback(url, username_from_url, allowed_types):
        effective_user = username or username_from_url or "git"

        # SSH authentication
        if allowed_types & pygit2.enums.CredentialType.SSH_KEY:
            # Try preferred SSH key first
            if preferred_ssh_key and os.path.isfile(preferred_ssh_key):
                pub = preferred_ssh_key + ".pub"
                if os.path.isfile(pub):
                    logger.debug("Using preferred SSH key: {}", preferred_ssh_key)
                    return pygit2.Keypair(effective_user, pub, preferred_ssh_key, "")

            # Try SSH agent
            try:
                return pygit2.KeypairFromAgent(effective_user)
            except pygit2.GitError:
                logger.debug("SSH agent failed, trying key files")

            # Try local SSH keys
            keypair = _find_ssh_key()
            if keypair:
                pub, priv = keypair
                return pygit2.Keypair(effective_user, pub, priv, "")

        # Username/password (HTTPS)
        if allowed_types & pygit2.enums.CredentialType.USERPASS_PLAINTEXT:
            if username and password:
                return pygit2.UserPass(username, password)

            # Try git credential helper
            cred = _git_credential_fill(url)
            if cred:
                return pygit2.UserPass(cred[0], cred[1])

        # Username only
        if allowed_types & pygit2.enums.CredentialType.USERNAME:
            return pygit2.Username(effective_user)

        raise CredentialError(
            f"No suitable credentials found for {url}"
        )

    return callback
