"""Repository statistics computation."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import pygit2
from loguru import logger


@dataclass(frozen=True)
class ContributorStats:
    """Statistics for a single contributor."""

    name: str
    email: str
    commit_count: int


@dataclass(frozen=True)
class RepositoryStats:
    """Aggregate statistics for a repository."""

    total_commits: int
    contributors: list[ContributorStats] = field(default_factory=list)
    tracked_files: int = 0
    total_branches: int = 0
    total_tags: int = 0
    first_commit_date: str | None = None
    last_commit_date: str | None = None
    repository_size_mb: float = 0.0


class StatsEngine:
    """Computes repository statistics by walking the commit graph."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo

    def compute_stats(self) -> RepositoryStats:
        """Walk the full history and return aggregate statistics.

        Handles unborn HEAD gracefully by returning zero stats.
        """
        total_commits = 0
        contributor_map: dict[str, tuple[str, int]] = {}  # email -> (name, count)
        first_time: int | None = None
        first_offset: int = 0
        last_time: int | None = None
        last_offset: int = 0

        # Walk all commits from HEAD
        try:
            head_oid = self._repo.head.target
        except pygit2.GitError:
            logger.debug("Unborn HEAD, returning zero stats")
            return RepositoryStats(
                total_commits=0,
                contributors=[],
                tracked_files=0,
                total_branches=self._count_branches(),
                total_tags=self._count_tags(),
                repository_size_mb=self._measure_git_dir(),
            )

        walker = self._repo.walk(
            head_oid,
            pygit2.GIT_SORT_TOPOLOGICAL | pygit2.GIT_SORT_TIME,
        )

        for commit in walker:
            total_commits += 1
            author = commit.author
            email = author.email
            name = author.name

            if email in contributor_map:
                existing_name, existing_count = contributor_map[email]
                contributor_map[email] = (existing_name, existing_count + 1)
            else:
                contributor_map[email] = (name, 1)

            commit_time = commit.author.time
            commit_offset = commit.author.offset

            if first_time is None or commit_time < first_time:
                first_time = commit_time
                first_offset = commit_offset

            if last_time is None or commit_time > last_time:
                last_time = commit_time
                last_offset = commit_offset

        # Build sorted contributor list (descending by commit count)
        contributors = sorted(
            [
                ContributorStats(name=name, email=email, commit_count=count)
                for email, (name, count) in contributor_map.items()
            ],
            key=lambda c: c.commit_count,
            reverse=True,
        )

        # Count tracked files from HEAD tree
        tracked_files = self._count_tracked_files()

        # Format dates
        first_commit_date = self._format_timestamp(first_time, first_offset)
        last_commit_date = self._format_timestamp(last_time, last_offset)

        logger.debug(
            "Stats computed: {} commits, {} contributors, {} files",
            total_commits,
            len(contributors),
            tracked_files,
        )

        return RepositoryStats(
            total_commits=total_commits,
            contributors=contributors,
            tracked_files=tracked_files,
            total_branches=self._count_branches(),
            total_tags=self._count_tags(),
            first_commit_date=first_commit_date,
            last_commit_date=last_commit_date,
            repository_size_mb=self._measure_git_dir(),
        )

    def _count_tracked_files(self) -> int:
        """Count all tracked files by walking the HEAD tree recursively."""
        try:
            head_commit = self._repo.head.peel(pygit2.Commit)
        except pygit2.GitError:
            return 0
        return self._count_tree_entries(head_commit.tree)

    def _count_tree_entries(self, tree: pygit2.Tree) -> int:
        """Recursively count non-tree entries in a tree."""
        count = 0
        for entry in tree:
            if entry.type_str == "tree":
                count += self._count_tree_entries(self._repo.get(entry.id))
            else:
                count += 1
        return count

    def _count_branches(self) -> int:
        """Count local and remote branches."""
        local = len(list(self._repo.branches.local))
        remote = len(list(self._repo.branches.remote))
        return local + remote

    def _count_tags(self) -> int:
        """Count all tags."""
        return sum(
            1 for ref in self._repo.references if ref.startswith("refs/tags/")
        )

    def _measure_git_dir(self) -> float:
        """Measure the .git directory size in megabytes."""
        git_path = self._repo.path  # ends with '/' typically
        total_bytes = 0
        try:
            for dirpath, _dirnames, filenames in os.walk(git_path):
                for fname in filenames:
                    filepath = os.path.join(dirpath, fname)
                    try:
                        total_bytes += os.path.getsize(filepath)
                    except OSError:
                        pass
        except OSError:
            logger.warning("Could not measure .git directory size")
            return 0.0
        return total_bytes / (1024 * 1024)

    @staticmethod
    def _format_timestamp(time: int | None, offset: int) -> str | None:
        """Format a git timestamp + offset to an ISO 8601 string."""
        if time is None:
            return None
        tz = timezone(timedelta(minutes=offset))
        dt = datetime.fromtimestamp(time, tz=tz)
        return dt.isoformat()
