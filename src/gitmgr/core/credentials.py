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
import os
import subprocess
import urllib.error
import urllib.request
from typing import Optional

import pygit2
from loguru import logger

from gitmgr.core.exceptions import CredentialError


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


def _git_credential_fill(url: str) -> Optional[tuple[str, str]]:
    """Use git credential fill to get HTTPS credentials.

    Returns (username, password) or None.
    """
    try:
        proc = subprocess.run(
            ["git", "credential", "fill"],
            input=f"protocol=https\nhost={_extract_host(url)}\n\n",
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


def git_credential_approve(host: str, username: str, password: str) -> bool:
    """Store credentials via ``git credential approve``.

    Args:
        host: The hostname (e.g. "github.com").
        username: The username.
        password: The password or Personal Access Token.

    Returns:
        True if the command succeeded.
    """
    try:
        proc = subprocess.run(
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
    try:
        proc = subprocess.run(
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
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status == 200
    except (urllib.error.HTTPError, urllib.error.URLError, OSError) as exc:
        logger.debug("Credential test failed for {}: {}", host, exc)
        return False


def make_credentials_callback(
    username: Optional[str] = None,
    password: Optional[str] = None,
):
    """Create a pygit2 credentials callback function.

    Args:
        username: Optional override username for HTTPS.
        password: Optional override password for HTTPS.

    Returns:
        A callback suitable for pygit2.RemoteCallbacks(credentials=...).
    """

    def callback(url, username_from_url, allowed_types):
        effective_user = username or username_from_url or "git"

        # SSH authentication
        if allowed_types & pygit2.enums.CredentialType.SSH_KEY:
            # Try SSH agent first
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
