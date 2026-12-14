"""Pull request operations via the GitHub CLI (gh)."""

from __future__ import annotations

import json
import shutil
import subprocess
from gitmgr.core import subprocess_env
from typing import Literal

from loguru import logger

from gitmgr.core.datatypes import (
    PullRequestCommentInfo,
    PullRequestDetails,
    PullRequestInfo,
)
from gitmgr.core.exceptions import PullRequestError

_GH_TIMEOUT = 30  # seconds

_PR_LIST_JSON = "number,title,state,author,baseRefName,headRefName,url,isDraft"
_PR_VIEW_JSON = (
    "number,title,body,state,author,baseRefName,headRefName,url,isDraft,"
    "mergeable,mergeStateStatus,reviewDecision,comments,reviews"
)

MergeMethod = Literal["merge", "squash", "rebase"]
ReviewEvent = Literal["approve", "request-changes", "comment"]


class PullRequestEngine:
    """Wraps the ``gh`` CLI to manage GitHub pull requests."""

    def __init__(self, repo_path: str):
        self._repo_path = repo_path

    @staticmethod
    def is_gh_available() -> bool:
        """Return True if the ``gh`` CLI is on the PATH."""
        return shutil.which("gh") is not None

    def is_gh_authenticated(self) -> bool:
        """Return True if ``gh auth status`` succeeds."""
        try:
            result = subprocess_env.run(
                ["gh", "auth", "status"],
                cwd=self._repo_path,
                capture_output=True,
                timeout=_GH_TIMEOUT,
            )
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False

    def list_pull_requests(
        self,
        state: str = "open",
        limit: int = 30,
    ) -> list[PullRequestInfo]:
        """List pull requests for the repository.

        Args:
            state: Filter by state — ``open``, ``closed``, ``merged``, or ``all``.
            limit: Maximum number of PRs to return.

        Returns:
            List of PullRequestInfo objects.
        """
        cmd = [
            "gh", "pr", "list",
            "--state", state,
            "--limit", str(limit),
            "--json", _PR_LIST_JSON,
        ]
        data = self._run_json(cmd)
        return [self._parse_pr_info(item) for item in data]

    def view_pull_request(self, number: int) -> PullRequestDetails:
        """Fetch full details for a pull request, including comments."""
        cmd = [
            "gh", "pr", "view", str(number),
            "--json", _PR_VIEW_JSON,
        ]
        data = self._run_json(cmd)
        return self._parse_pr_details(data)

    def merge_pull_request(
        self,
        number: int,
        merge_method: MergeMethod = "merge",
        delete_branch: bool = False,
    ) -> None:
        """Merge a pull request on GitHub."""
        cmd = ["gh", "pr", "merge", str(number)]
        if merge_method == "squash":
            cmd.append("--squash")
        elif merge_method == "rebase":
            cmd.append("--rebase")
        else:
            cmd.append("--merge")
        if delete_branch:
            cmd.append("--delete-branch")
        self._run_simple(cmd)
        logger.info("Merged PR #{} ({})", number, merge_method)

    def close_pull_request(self, number: int) -> None:
        """Close an open pull request."""
        self._run_simple(["gh", "pr", "close", str(number)])
        logger.info("Closed PR #{}", number)

    def reopen_pull_request(self, number: int) -> None:
        """Reopen a closed pull request."""
        self._run_simple(["gh", "pr", "reopen", str(number)])
        logger.info("Reopened PR #{}", number)

    def comment_on_pull_request(self, number: int, body: str) -> None:
        """Add a general comment to a pull request."""
        if not body.strip():
            raise PullRequestError("Comment body is required")
        self._run_simple(
            ["gh", "pr", "comment", str(number), "--body", body.strip()]
        )
        logger.info("Commented on PR #{}", number)

    def review_pull_request(
        self,
        number: int,
        event: ReviewEvent,
        body: str = "",
    ) -> None:
        """Submit a PR review (approve, request changes, or comment)."""
        cmd = ["gh", "pr", "review", str(number)]
        if event == "approve":
            cmd.append("--approve")
        elif event == "request-changes":
            cmd.append("--request-changes")
        else:
            cmd.append("--comment")
        if body.strip():
            cmd.extend(["--body", body.strip()])
        self._run_simple(cmd)
        logger.info("Reviewed PR #{} ({})", number, event)

    def create_pull_request(
        self,
        title: str,
        body: str = "",
        base: str | None = None,
        draft: bool = False,
    ) -> PullRequestInfo:
        """Create a new pull request.

        Args:
            title: PR title.
            body: PR body/description.
            base: Base branch (defaults to repo default).
            draft: Whether to create as a draft PR.

        Returns:
            PullRequestInfo for the newly created PR.
        """
        cmd = ["gh", "pr", "create", "--title", title]
        if body:
            cmd.extend(["--body", body])
        if base:
            cmd.extend(["--base", base])
        if draft:
            cmd.append("--draft")

        try:
            result = subprocess_env.run(
                cmd,
                cwd=self._repo_path,
                capture_output=True,
                text=True,
                timeout=_GH_TIMEOUT,
            )
        except FileNotFoundError as exc:
            raise PullRequestError("gh CLI not found") from exc
        except subprocess.TimeoutExpired as exc:
            raise PullRequestError("gh command timed out") from exc

        if result.returncode != 0:
            raise PullRequestError(
                f"Failed to create PR: {result.stderr.strip()}"
            )

        # gh pr create prints the PR URL to stdout
        pr_url = result.stdout.strip()
        logger.info("Created PR: {}", pr_url)

        view_cmd = ["gh", "pr", "view", pr_url, "--json", _PR_LIST_JSON]
        data = self._run_json(view_cmd)
        return self._parse_pr_info(data)

    def get_pr_for_branch(self, branch_name: str) -> PullRequestInfo | None:
        """Get an open PR for the given head branch, or None."""
        cmd = [
            "gh", "pr", "list",
            "--head", branch_name,
            "--state", "open",
            "--limit", "1",
            "--json", _PR_LIST_JSON,
        ]
        data = self._run_json(cmd)
        if not data:
            return None
        return self._parse_pr_info(data[0])

    @staticmethod
    def _author_login(author: object) -> str:
        if isinstance(author, dict):
            return author.get("login", "")
        return str(author) if author else ""

    @classmethod
    def _parse_pr_info(cls, item: dict) -> PullRequestInfo:
        return PullRequestInfo(
            number=item["number"],
            title=item["title"],
            state=item["state"],
            author=cls._author_login(item.get("author")),
            base_branch=item["baseRefName"],
            head_branch=item["headRefName"],
            url=item["url"],
            is_draft=item.get("isDraft", False),
        )

    @classmethod
    def _parse_pr_details(cls, data: dict) -> PullRequestDetails:
        comments: list[PullRequestCommentInfo] = []
        for item in data.get("comments") or []:
            comments.append(PullRequestCommentInfo(
                author=cls._author_login(item.get("author")),
                body=item.get("body", ""),
                created_at=item.get("createdAt", ""),
                kind="comment",
            ))
        for item in data.get("reviews") or []:
            body = item.get("body", "")
            state = item.get("state", "")
            if not body and state in ("APPROVED", "CHANGES_REQUESTED"):
                body = state.replace("_", " ").title()
            comments.append(PullRequestCommentInfo(
                author=cls._author_login(item.get("author")),
                body=body,
                created_at=item.get("submittedAt", "") or item.get("createdAt", ""),
                kind="review",
            ))
        comments.sort(key=lambda c: c.created_at)

        return PullRequestDetails(
            number=data["number"],
            title=data["title"],
            body=data.get("body") or "",
            state=data["state"],
            author=cls._author_login(data.get("author")),
            base_branch=data["baseRefName"],
            head_branch=data["headRefName"],
            url=data["url"],
            is_draft=data.get("isDraft", False),
            mergeable=data.get("mergeable") or "UNKNOWN",
            merge_state_status=data.get("mergeStateStatus") or "",
            review_decision=data.get("reviewDecision") or "",
            comments=tuple(comments),
        )

    def _run_json(self, cmd: list[str]) -> list | dict:
        """Run a ``gh`` command and parse JSON output."""
        result = self._run(cmd)
        return json.loads(result.stdout)

    def _run_simple(self, cmd: list[str]) -> None:
        """Run a ``gh`` command that does not return JSON."""
        result = self._run(cmd)
        if result.returncode != 0:
            raise PullRequestError(
                f"gh command failed: {result.stderr.strip()}"
            )

    def _run(self, cmd: list[str]) -> subprocess.CompletedProcess[str]:
        """Run a ``gh`` command and return the completed process."""
        try:
            result = subprocess_env.run(
                cmd,
                cwd=self._repo_path,
                capture_output=True,
                text=True,
                timeout=_GH_TIMEOUT,
            )
        except FileNotFoundError as exc:
            raise PullRequestError("gh CLI not found") from exc
        except subprocess.TimeoutExpired as exc:
            raise PullRequestError("gh command timed out") from exc

        if result.returncode != 0:
            raise PullRequestError(
                f"gh command failed: {result.stderr.strip()}"
            )
        return result
