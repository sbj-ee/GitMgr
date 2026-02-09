"""Tests for PullRequestEngine (all subprocess calls mocked)."""

import json
import subprocess
from unittest.mock import patch, MagicMock

import pytest

from gitmgr.core.datatypes import PullRequestInfo
from gitmgr.core.exceptions import PullRequestError
from gitmgr.core.pullrequest_ops import PullRequestEngine


@pytest.fixture
def engine(tmp_path):
    return PullRequestEngine(str(tmp_path))


class TestIsGhAvailable:
    def test_available(self):
        with patch("gitmgr.core.pullrequest_ops.shutil.which", return_value="/usr/bin/gh"):
            assert PullRequestEngine.is_gh_available() is True

    def test_not_available(self):
        with patch("gitmgr.core.pullrequest_ops.shutil.which", return_value=None):
            assert PullRequestEngine.is_gh_available() is False


class TestListPullRequests:
    def test_list_open_prs(self, engine):
        mock_data = json.dumps([
            {
                "number": 42,
                "title": "Add new feature",
                "state": "OPEN",
                "author": {"login": "octocat"},
                "baseRefName": "main",
                "headRefName": "feature-branch",
                "url": "https://github.com/owner/repo/pull/42",
                "isDraft": False,
            },
            {
                "number": 17,
                "title": "Fix bug",
                "state": "OPEN",
                "author": {"login": "dev"},
                "baseRefName": "main",
                "headRefName": "bugfix",
                "url": "https://github.com/owner/repo/pull/17",
                "isDraft": True,
            },
        ])
        mock_result = MagicMock(returncode=0, stdout=mock_data)
        with patch("gitmgr.core.pullrequest_ops.subprocess.run", return_value=mock_result):
            prs = engine.list_pull_requests(state="open")

        assert len(prs) == 2
        assert prs[0].number == 42
        assert prs[0].title == "Add new feature"
        assert prs[0].author == "octocat"
        assert prs[0].state == "OPEN"
        assert prs[0].is_draft is False
        assert prs[1].is_draft is True

    def test_list_empty(self, engine):
        mock_result = MagicMock(returncode=0, stdout="[]")
        with patch("gitmgr.core.pullrequest_ops.subprocess.run", return_value=mock_result):
            prs = engine.list_pull_requests()
        assert prs == []


class TestCreatePullRequest:
    def test_create_pr(self, engine):
        # gh pr create returns the URL
        create_result = MagicMock(
            returncode=0,
            stdout="https://github.com/owner/repo/pull/99\n",
            stderr="",
        )
        # gh pr view returns full JSON
        view_data = json.dumps({
            "number": 99,
            "title": "New PR",
            "state": "OPEN",
            "author": {"login": "me"},
            "baseRefName": "main",
            "headRefName": "my-branch",
            "url": "https://github.com/owner/repo/pull/99",
            "isDraft": False,
        })
        view_result = MagicMock(returncode=0, stdout=view_data)

        with patch(
            "gitmgr.core.pullrequest_ops.subprocess.run",
            side_effect=[create_result, view_result],
        ):
            pr = engine.create_pull_request("New PR", body="Description", base="main")

        assert pr.number == 99
        assert pr.title == "New PR"
        assert pr.base_branch == "main"

    def test_create_pr_failure(self, engine):
        mock_result = MagicMock(
            returncode=1,
            stdout="",
            stderr="pull request already exists",
        )
        with patch("gitmgr.core.pullrequest_ops.subprocess.run", return_value=mock_result):
            with pytest.raises(PullRequestError, match="Failed to create PR"):
                engine.create_pull_request("Dupe")


class TestGetPrForBranch:
    def test_found(self, engine):
        mock_data = json.dumps([{
            "number": 10,
            "title": "Branch PR",
            "state": "OPEN",
            "author": {"login": "dev"},
            "baseRefName": "main",
            "headRefName": "feature",
            "url": "https://github.com/owner/repo/pull/10",
            "isDraft": False,
        }])
        mock_result = MagicMock(returncode=0, stdout=mock_data)
        with patch("gitmgr.core.pullrequest_ops.subprocess.run", return_value=mock_result):
            pr = engine.get_pr_for_branch("feature")

        assert pr is not None
        assert pr.number == 10

    def test_not_found(self, engine):
        mock_result = MagicMock(returncode=0, stdout="[]")
        with patch("gitmgr.core.pullrequest_ops.subprocess.run", return_value=mock_result):
            pr = engine.get_pr_for_branch("no-pr-branch")
        assert pr is None


class TestGhErrors:
    def test_gh_not_found_raises(self, engine):
        with patch(
            "gitmgr.core.pullrequest_ops.subprocess.run",
            side_effect=FileNotFoundError("gh not found"),
        ):
            with pytest.raises(PullRequestError, match="gh CLI not found"):
                engine.list_pull_requests()

    def test_gh_timeout_raises(self, engine):
        with patch(
            "gitmgr.core.pullrequest_ops.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="gh", timeout=30),
        ):
            with pytest.raises(PullRequestError, match="timed out"):
                engine.list_pull_requests()
