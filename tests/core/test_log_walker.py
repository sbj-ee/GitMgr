"""Tests for LogWalker."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.log_walker import LogWalker


class TestWalk:
    def test_walk_returns_commits(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        walker = LogWalker(repo)

        commits = walker.walk()
        assert len(commits) == 2  # Initial + "Add hello.txt"

    def test_walk_order_newest_first(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        walker = LogWalker(repo)

        commits = walker.walk()
        assert commits[0].summary == "Add hello.txt"
        assert commits[1].summary == "Initial commit"

    def test_walk_max_count(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        walker = LogWalker(repo)

        commits = walker.walk(max_count=1)
        assert len(commits) == 1

    def test_walk_skip(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        walker = LogWalker(repo)

        commits = walker.walk(skip=1)
        assert len(commits) == 1
        assert commits[0].summary == "Initial commit"

    def test_walk_after(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        walker = LogWalker(repo)

        first_page = walker.walk(max_count=1)
        assert len(first_page) == 1
        assert first_page[0].summary == "Add hello.txt"

        second_page = walker.walk_after(first_page[0].oid, max_count=10)
        assert len(second_page) == 1
        assert second_page[0].summary == "Initial commit"

    def test_walk_empty_repo(self, tmp_path):
        repo_path = str(tmp_path / "empty")
        repo = pygit2.init_repository(repo_path)
        walker = LogWalker(repo)

        commits = walker.walk()
        assert commits == []


class TestSearch:
    def test_search_by_message(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        walker = LogWalker(repo)

        results = walker.search("hello")
        assert len(results) == 1
        assert results[0].summary == "Add hello.txt"

    def test_search_case_insensitive(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        walker = LogWalker(repo)

        results = walker.search("HELLO")
        assert len(results) == 1

    def test_search_by_author(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        walker = LogWalker(repo)

        results = walker.search("Test User", field="author")
        assert len(results) == 2

    def test_search_no_results(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        walker = LogWalker(repo)

        results = walker.search("nonexistent")
        assert results == []


class TestCompareBranches:
    def test_compare_same_branch_returns_empty(self, temp_repo_with_branches):
        repo = pygit2.Repository(temp_repo_with_branches)
        walker = LogWalker(repo)

        a_only, b_only = walker.compare_branches("main", "feature")
        # feature was created at same commit as main, so no difference
        assert a_only == []
        assert b_only == []

    def test_compare_diverged_branches(self, temp_repo_with_branches):
        repo = pygit2.Repository(temp_repo_with_branches)

        # Add a commit on main
        sig = pygit2.Signature("Test User", "test@example.com")
        from pathlib import Path
        extra = Path(repo.workdir) / "main_file.txt"
        extra.write_text("on main\n")
        repo.index.add("main_file.txt")
        repo.index.write()
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Main commit", tree, [parent],
        )

        # Add a commit on feature
        repo.checkout(repo.references["refs/heads/feature"])
        repo.set_head("refs/heads/feature")
        feat = Path(repo.workdir) / "feature_file.txt"
        feat.write_text("on feature\n")
        repo.index.add("feature_file.txt")
        repo.index.write()
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/feature", sig, sig, "Feature commit", tree, [parent],
        )

        walker = LogWalker(repo)
        a_only, b_only = walker.compare_branches("main", "feature")

        assert len(a_only) == 1
        assert a_only[0].summary == "Main commit"
        assert len(b_only) == 1
        assert b_only[0].summary == "Feature commit"

    def test_compare_with_ahead_only(self, temp_repo_with_branches):
        repo = pygit2.Repository(temp_repo_with_branches)

        # Add a commit only on main
        sig = pygit2.Signature("Test User", "test@example.com")
        from pathlib import Path
        extra = Path(repo.workdir) / "new.txt"
        extra.write_text("new\n")
        repo.index.add("new.txt")
        repo.index.write()
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Ahead commit", tree, [parent],
        )

        walker = LogWalker(repo)
        a_only, b_only = walker.compare_branches("main", "feature")

        assert len(a_only) == 1
        assert len(b_only) == 0


class TestFileHistory:
    def test_file_history(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        walker = LogWalker(repo)

        history = walker.file_history("hello.txt")
        assert len(history) == 1
        assert history[0].summary == "Add hello.txt"

    def test_file_history_nonexistent(self, temp_repo_with_files):
        repo = pygit2.Repository(temp_repo_with_files)
        walker = LogWalker(repo)

        history = walker.file_history("nope.txt")
        assert history == []
