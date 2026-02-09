"""Tests for search operations."""

from __future__ import annotations

import os

import pygit2
import pytest

from gitmgr.core.search_ops import SearchEngine, SearchError


@pytest.fixture
def repo_for_search(tmp_path):
    """Create a repo with some files for searching."""
    repo = pygit2.init_repository(str(tmp_path), initial_head="main")
    repo.config["user.name"] = "Test User"
    repo.config["user.email"] = "test@example.com"
    sig = pygit2.Signature("Test User", "test@example.com")

    # Create files
    (tmp_path / "hello.py").write_text("def hello():\n    print('Hello World')\n")
    (tmp_path / "math.py").write_text("def add(a, b):\n    return a + b\n")

    repo.index.add("hello.py")
    repo.index.add("math.py")
    repo.index.write()
    tree = repo.index.write_tree()
    repo.create_commit("refs/heads/main", sig, sig, "Initial commit", tree, [])
    repo.set_head("refs/heads/main")

    return str(tmp_path)


def test_grep_finds_match(repo_for_search):
    """grep finds matching lines."""
    engine = SearchEngine(repo_for_search)
    results = engine.grep("Hello")
    assert len(results) >= 1
    assert any(r.path == "hello.py" for r in results)


def test_grep_case_insensitive(repo_for_search):
    """grep with case_sensitive=False finds case-insensitive matches."""
    engine = SearchEngine(repo_for_search)
    results = engine.grep("hello", case_sensitive=False)
    assert len(results) >= 1


def test_grep_no_match(repo_for_search):
    """grep returns empty list for no matches."""
    engine = SearchEngine(repo_for_search)
    results = engine.grep("nonexistent_xyz_pattern")
    assert len(results) == 0


def test_pickaxe_finds_commit(repo_for_search):
    """pickaxe finds commits that added text."""
    engine = SearchEngine(repo_for_search)
    commits = engine.pickaxe("Hello World")
    assert len(commits) >= 1
    assert commits[0]["message"] == "Initial commit"
