"""Commit log traversal, filtering, and search."""

from __future__ import annotations

import datetime
from typing import Optional

import pygit2
from loguru import logger

from gitmgr.core.datatypes import CommitInfo
from gitmgr.core.exceptions import RepositoryError


class LogWalker:
    """Walks commit history and provides filtered commit lists."""

    def __init__(self, repo: pygit2.Repository):
        self._repo = repo

    def walk(
        self,
        start_oid: str | None = None,
        max_count: int = 500,
        skip: int = 0,
    ) -> list[CommitInfo]:
        """Walk commit history from a starting point.

        Args:
            start_oid: OID to start from. Defaults to HEAD.
            max_count: Maximum number of commits to return.
            skip: Number of commits to skip before collecting.

        Returns:
            List of CommitInfo ordered newest-first.
        """
        if self._repo.head_is_unborn:
            return []

        if start_oid is None:
            start_oid = str(self._repo.head.target)

        try:
            oid = pygit2.Oid(hex=start_oid)
        except ValueError as exc:
            raise RepositoryError(f"Invalid OID: {start_oid}") from exc

        commits = []
        walker = self._repo.walk(oid, pygit2.GIT_SORT_TIME)

        skipped = 0
        for commit in walker:
            if skipped < skip:
                skipped += 1
                continue
            commits.append(self._make_commit_info(commit))
            if len(commits) >= max_count:
                break

        return commits

    def walk_after(self, after_oid: str, max_count: int = 500) -> list[CommitInfo]:
        """Return commits older than ``after_oid`` (exclusive).

        More efficient than ``skip`` for paginated history loading because
        each page continues from the previous batch instead of re-walking
        from HEAD.
        """
        if self._repo.head_is_unborn:
            return []

        try:
            start_oid = pygit2.Oid(hex=after_oid)
        except ValueError as exc:
            raise RepositoryError(f"Invalid OID: {after_oid}") from exc

        walker = self._repo.walk(
            self._repo.head.target, pygit2.GIT_SORT_TIME
        )
        commits: list[CommitInfo] = []
        passed = False
        for commit in walker:
            if not passed:
                if commit.id == start_oid:
                    passed = True
                continue
            commits.append(self._make_commit_info(commit))
            if len(commits) >= max_count:
                break
        return commits

    def walk_all_branches(self, max_count: int = 500) -> list[CommitInfo]:
        """Walk commits from all branch tips, deduplicating.

        Returns commits ordered by time (newest first).
        """
        if self._repo.head_is_unborn:
            return []

        seen = set()
        all_commits = []

        # Collect starting points from all branches
        start_oids = []
        for name in self._repo.branches.local:
            branch = self._repo.branches[name]
            start_oids.append(branch.target)
        for name in self._repo.branches.remote:
            branch = self._repo.branches[name]
            start_oids.append(branch.target)

        if not start_oids:
            return self.walk(max_count=max_count)

        # Walk from each starting point
        for start in start_oids:
            walker = self._repo.walk(start, pygit2.GIT_SORT_TIME)
            for commit in walker:
                oid_str = str(commit.id)
                if oid_str not in seen:
                    seen.add(oid_str)
                    all_commits.append((commit.committer.time, commit))

        # Sort by time descending and take max_count
        all_commits.sort(key=lambda x: x[0], reverse=True)
        return [
            self._make_commit_info(c) for _, c in all_commits[:max_count]
        ]

    def search(
        self,
        query: str,
        field: str = "message",
        max_count: int = 100,
    ) -> list[CommitInfo]:
        """Search commits by message, author, or email.

        Args:
            query: Search string (case-insensitive substring match).
            field: One of 'message', 'author', 'email'.
            max_count: Maximum results.
        """
        if self._repo.head_is_unborn:
            return []

        query_lower = query.lower()
        results = []

        walker = self._repo.walk(
            self._repo.head.target, pygit2.GIT_SORT_TIME
        )
        for commit in walker:
            if field == "message":
                if query_lower in commit.message.lower():
                    results.append(self._make_commit_info(commit))
            elif field == "author":
                if query_lower in commit.author.name.lower():
                    results.append(self._make_commit_info(commit))
            elif field == "email":
                if query_lower in commit.author.email.lower():
                    results.append(self._make_commit_info(commit))

            if len(results) >= max_count:
                break

        return results

    def file_history(self, path: str, max_count: int = 100) -> list[CommitInfo]:
        """Get commits that modified a specific file.

        Args:
            path: File path relative to repo root.
            max_count: Maximum results.
        """
        if self._repo.head_is_unborn:
            return []

        results = []
        walker = self._repo.walk(
            self._repo.head.target, pygit2.GIT_SORT_TIME
        )
        for commit in walker:
            if self._commit_touches_file(commit, path):
                results.append(self._make_commit_info(commit))
                if len(results) >= max_count:
                    break

        return results

    def compare_branches(
        self, branch_a: str, branch_b: str,
    ) -> tuple[list[CommitInfo], list[CommitInfo]]:
        """Get commits unique to each branch.

        Returns (commits_in_a_only, commits_in_b_only).
        """
        # Resolve branch names to OIDs
        try:
            ref_a = self._repo.branches.get(branch_a)
            if ref_a is None:
                raise RepositoryError(f"Branch not found: {branch_a}")
            oid_a = ref_a.target
        except (KeyError, pygit2.GitError) as exc:
            raise RepositoryError(f"Cannot resolve branch: {branch_a}") from exc

        try:
            ref_b = self._repo.branches.get(branch_b)
            if ref_b is None:
                raise RepositoryError(f"Branch not found: {branch_b}")
            oid_b = ref_b.target
        except (KeyError, pygit2.GitError) as exc:
            raise RepositoryError(f"Cannot resolve branch: {branch_b}") from exc

        merge_base = self._repo.merge_base(oid_a, oid_b)

        # Commits in A not in B
        a_only = []
        walker_a = self._repo.walk(
            oid_a, pygit2.GIT_SORT_TOPOLOGICAL | pygit2.GIT_SORT_TIME
        )
        if merge_base:
            walker_a.hide(merge_base)
        for commit in walker_a:
            a_only.append(self._make_commit_info(commit))

        # Commits in B not in A
        b_only = []
        walker_b = self._repo.walk(
            oid_b, pygit2.GIT_SORT_TOPOLOGICAL | pygit2.GIT_SORT_TIME
        )
        if merge_base:
            walker_b.hide(merge_base)
        for commit in walker_b:
            b_only.append(self._make_commit_info(commit))

        return a_only, b_only

    def _commit_touches_file(self, commit: pygit2.Commit, path: str) -> bool:
        """Check if a commit modified the given file."""
        if not commit.parents:
            # Initial commit - check if file is in tree
            try:
                commit.tree[path]
                return True
            except KeyError:
                return False

        parent = commit.parents[0]
        try:
            diff = parent.tree.diff_to_tree(commit.tree)
            for patch in diff:
                if (patch.delta.old_file.path == path or
                        patch.delta.new_file.path == path):
                    return True
        except pygit2.GitError:
            pass
        return False

    def _make_commit_info(self, commit: pygit2.Commit) -> CommitInfo:
        """Build a CommitInfo from a pygit2 Commit."""
        from datetime import timezone, timedelta

        def _sig_to_dt(sig: pygit2.Signature) -> datetime.datetime:
            tz = timezone(timedelta(minutes=sig.offset))
            return datetime.datetime.fromtimestamp(sig.time, tz=tz)

        return CommitInfo(
            oid=str(commit.id),
            short_oid=str(commit.short_id),
            message=commit.message,
            summary=commit.message.split("\n", 1)[0],
            author_name=commit.author.name,
            author_email=commit.author.email,
            author_date=_sig_to_dt(commit.author),
            committer_name=commit.committer.name,
            committer_email=commit.committer.email,
            committer_date=_sig_to_dt(commit.committer),
            parent_oids=[str(p) for p in commit.parent_ids],
        )
