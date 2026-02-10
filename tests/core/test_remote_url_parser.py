"""Tests for remote URL parser."""

from __future__ import annotations

from gitmgr.core.remote_url_parser import (
    WebRepoInfo,
    branch_url,
    commit_url,
    file_url,
    hosting_label,
    parse_remote_url,
)


def test_parse_github_ssh_url():
    info = parse_remote_url("git@github.com:user/repo.git")
    assert info is not None
    assert info.host == "github.com"
    assert info.owner == "user"
    assert info.repo == "repo"
    assert info.base_url == "https://github.com/user/repo"


def test_parse_github_https_url():
    info = parse_remote_url("https://github.com/user/repo.git")
    assert info is not None
    assert info.host == "github.com"
    assert info.owner == "user"
    assert info.repo == "repo"
    assert info.base_url == "https://github.com/user/repo"


def test_parse_gitlab_ssh_url():
    info = parse_remote_url("git@gitlab.com:org/project.git")
    assert info is not None
    assert info.host == "gitlab.com"
    assert info.owner == "org"
    assert info.repo == "project"


def test_parse_bitbucket_https_url():
    info = parse_remote_url("https://bitbucket.org/team/repo.git")
    assert info is not None
    assert info.host == "bitbucket.org"
    assert info.owner == "team"
    assert info.repo == "repo"


def test_parse_ssh_with_port():
    info = parse_remote_url("ssh://git@github.com:22/user/repo.git")
    assert info is not None
    assert info.host == "github.com"
    assert info.owner == "user"
    assert info.repo == "repo"


def test_parse_https_no_git_suffix():
    info = parse_remote_url("https://github.com/user/repo")
    assert info is not None
    assert info.repo == "repo"


def test_parse_invalid_url():
    assert parse_remote_url("not-a-url") is None
    assert parse_remote_url("") is None


def test_commit_url_generation():
    url = commit_url("https://github.com/user/repo", "abc123")
    assert url == "https://github.com/user/repo/commit/abc123"


def test_branch_url_generation():
    url = branch_url("https://github.com/user/repo", "main")
    assert url == "https://github.com/user/repo/tree/main"


def test_file_url_generation():
    url = file_url("https://github.com/user/repo", "main", "src/main.py")
    assert url == "https://github.com/user/repo/blob/main/src/main.py"


def test_file_url_with_line():
    url = file_url("https://github.com/user/repo", "main", "src/main.py", line=42)
    assert url == "https://github.com/user/repo/blob/main/src/main.py#L42"


def test_hosting_label_github():
    assert hosting_label("github.com") == "GitHub"


def test_hosting_label_gitlab():
    assert hosting_label("gitlab.com") == "GitLab"


def test_hosting_label_bitbucket():
    assert hosting_label("bitbucket.org") == "Bitbucket"


def test_hosting_label_custom():
    assert hosting_label("git.example.com") == "git.example.com"
