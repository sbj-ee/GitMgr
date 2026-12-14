"""Search operations: grep and pickaxe."""

from __future__ import annotations

import subprocess
from gitmgr.core import subprocess_env
from dataclasses import dataclass
from datetime import datetime, timezone

from loguru import logger

from gitmgr.core.exceptions import GitMgrError


class SearchError(GitMgrError):
    """Raised when a search operation fails."""


@dataclass
class GrepResult:
    """A single grep match."""
    path: str
    line_number: int
    content: str


class SearchEngine:
    """Handles search operations in a git repository."""

    def __init__(self, repo_path: str):
        self._repo_path = repo_path

    def grep(self, pattern: str, case_sensitive: bool = True, max_results: int = 500) -> list[GrepResult]:
        """Search for pattern in tracked files using git grep.

        Args:
            pattern: Search pattern (regex).
            case_sensitive: Whether search is case-sensitive.
            max_results: Maximum number of results to return.

        Returns:
            List of GrepResult.
        """
        cmd = ["git", "grep", "-n"]
        if not case_sensitive:
            cmd.append("-i")
        cmd.append("--")
        cmd.append(pattern)

        try:
            result = subprocess_env.run(
                cmd,
                cwd=self._repo_path,
                capture_output=True,
                text=True,
                timeout=30,
            )
            # git grep returns 1 for no matches, 0 for matches, >1 for errors
            if result.returncode > 1:
                raise SearchError(f"git grep failed: {result.stderr.strip()}")

            results = []
            for line in result.stdout.splitlines():
                if not line:
                    continue
                # Format: "path:lineno:content"
                parts = line.split(":", 2)
                if len(parts) >= 3:
                    try:
                        results.append(GrepResult(
                            path=parts[0],
                            line_number=int(parts[1]),
                            content=parts[2],
                        ))
                    except ValueError:
                        continue
                if len(results) >= max_results:
                    break

            logger.debug("grep '{}': {} results", pattern, len(results))
            return results
        except subprocess.TimeoutExpired:
            raise SearchError("Search timed out")

    def pickaxe(self, text: str, max_results: int = 200) -> list[dict]:
        """Find commits that added or removed text using git log -S.

        Args:
            text: The text to search for.
            max_results: Maximum number of commits to return.

        Returns:
            List of dicts with keys: oid, author_name, author_email, date, message.
        """
        cmd = [
            "git", "log",
            f"-S{text}",
            f"-{max_results}",
            "--format=%H|%an|%ae|%aI|%s",
        ]

        try:
            result = subprocess_env.run(
                cmd,
                cwd=self._repo_path,
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode != 0:
                raise SearchError(f"Pickaxe search failed: {result.stderr.strip()}")

            commits = []
            for line in result.stdout.splitlines():
                if not line:
                    continue
                parts = line.split("|", 4)
                if len(parts) >= 5:
                    commits.append({
                        "oid": parts[0],
                        "author_name": parts[1],
                        "author_email": parts[2],
                        "date": parts[3],
                        "message": parts[4],
                    })

            logger.debug("pickaxe '{}': {} commits", text, len(commits))
            return commits
        except subprocess.TimeoutExpired:
            raise SearchError("Pickaxe search timed out")
