"""Parse remote URLs and generate web URLs for GitHub/GitLab/Bitbucket."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class WebRepoInfo:
    """Parsed remote URL information."""
    host: str
    owner: str
    repo: str
    base_url: str


def redact_url(url: str) -> str:
    """*url* without an embedded login, for logs, messages and links."""
    return re.sub(r"^(https?://)[^/]*@", r"\1", url)


def parse_remote_url(url: str) -> Optional[WebRepoInfo]:
    """Parse a git remote URL into WebRepoInfo.

    Supports:
    - SSH: git@github.com:user/repo.git
    - HTTPS: https://github.com/user/repo.git
    - SSH with port: ssh://git@github.com:22/user/repo.git
    """
    url = redact_url(url)

    # SSH format: git@host:owner/repo.git
    m = re.match(r"^git@([^:]+):([^/]+)/(.+?)(?:\.git)?$", url)
    if m:
        host, owner, repo = m.group(1), m.group(2), m.group(3)
        base = f"https://{host}/{owner}/{repo}"
        return WebRepoInfo(host=host, owner=owner, repo=repo, base_url=base)

    # HTTPS format: https://host/owner/repo.git
    m = re.match(r"^https?://([^/]+)/([^/]+)/(.+?)(?:\.git)?$", url)
    if m:
        host, owner, repo = m.group(1), m.group(2), m.group(3)
        base = f"https://{host}/{owner}/{repo}"
        return WebRepoInfo(host=host, owner=owner, repo=repo, base_url=base)

    # SSH with explicit protocol: ssh://git@host[:port]/owner/repo.git
    m = re.match(r"^ssh://[^@]+@([^:/]+)(?::\d+)?/([^/]+)/(.+?)(?:\.git)?$", url)
    if m:
        host, owner, repo = m.group(1), m.group(2), m.group(3)
        base = f"https://{host}/{owner}/{repo}"
        return WebRepoInfo(host=host, owner=owner, repo=repo, base_url=base)

    return None


def commit_url(base_url: str, sha: str) -> str:
    """Generate a URL to view a commit on the web."""
    return f"{base_url}/commit/{sha}"


def branch_url(base_url: str, branch: str) -> str:
    """Generate a URL to view a branch on the web."""
    return f"{base_url}/tree/{branch}"


def file_url(base_url: str, branch: str, path: str, line: Optional[int] = None) -> str:
    """Generate a URL to view a file on the web."""
    url = f"{base_url}/blob/{branch}/{path}"
    if line is not None:
        url += f"#L{line}"
    return url


def hosting_label(host: str) -> str:
    """Return a user-friendly label for the hosting service."""
    if "github" in host.lower():
        return "GitHub"
    elif "gitlab" in host.lower():
        return "GitLab"
    elif "bitbucket" in host.lower():
        return "Bitbucket"
    return host
