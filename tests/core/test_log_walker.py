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
