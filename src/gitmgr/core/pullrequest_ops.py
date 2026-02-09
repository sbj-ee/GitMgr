"""Pull request operations via the GitHub CLI (gh)."""

from __future__ import annotations

import json
import shutil
import subprocess

from loguru import logger

from gitmgr.core.datatypes import PullRequestInfo
from gitmgr.core.exceptions import PullRequestError

_GH_TIMEOUT = 30  # seconds


class PullRequestEngine:
    """Wraps the ``gh`` CLI to list and create GitHub pull requests."""

    def __init__(self, repo_path: str):
        self._repo_path = repo_path

    @staticmethod
    def is_gh_available() -> bool:
        """Return True if the ``gh`` CLI is on the PATH."""
        return shutil.which("gh") is not None

    def is_gh_authenticated(self) -> bool:
        """Return True if ``gh auth status`` succeeds."""
        try:
            result = subprocess.run(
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
            "--json", "number,title,state,author,baseRefName,headRefName,url,isDraft",
        ]
        data = self._run_json(cmd)
        results = []
        for item in data:
            author = item.get("author", {})
            author_login = author.get("login", "") if isinstance(author, dict) else str(author)
            results.append(PullRequestInfo(
                number=item["number"],
                title=item["title"],
                state=item["state"],
                author=author_login,
                base_branch=item["baseRefName"],
                head_branch=item["headRefName"],
                url=item["url"],
                is_draft=item.get("isDraft", False),
            ))
        return results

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
            result = subprocess.run(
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

        # Fetch full info for the new PR
        view_cmd = [
            "gh", "pr", "view", pr_url,
            "--json", "number,title,state,author,baseRefName,headRefName,url,isDraft",
        ]
        data = self._run_json(view_cmd)
        author = data.get("author", {})
        author_login = author.get("login", "") if isinstance(author, dict) else str(author)
        return PullRequestInfo(
            number=data["number"],
            title=data["title"],
            state=data["state"],
            author=author_login,
            base_branch=data["baseRefName"],
            head_branch=data["headRefName"],
            url=data["url"],
            is_draft=data.get("isDraft", False),
        )

    def get_pr_for_branch(self, branch_name: str) -> PullRequestInfo | None:
        """Get an open PR for the given head branch, or None."""
        cmd = [
            "gh", "pr", "list",
            "--head", branch_name,
            "--state", "open",
            "--limit", "1",
            "--json", "number,title,state,author,baseRefName,headRefName,url,isDraft",
        ]
        data = self._run_json(cmd)
        if not data:
            return None
        item = data[0]
        author = item.get("author", {})
        author_login = author.get("login", "") if isinstance(author, dict) else str(author)
        return PullRequestInfo(
            number=item["number"],
            title=item["title"],
            state=item["state"],
            author=author_login,
            base_branch=item["baseRefName"],
            head_branch=item["headRefName"],
            url=item["url"],
            is_draft=item.get("isDraft", False),
        )

    def _run_json(self, cmd: list[str]) -> list | dict:
        """Run a ``gh`` command and parse JSON output."""
        try:
            result = subprocess.run(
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
        return json.loads(result.stdout)
