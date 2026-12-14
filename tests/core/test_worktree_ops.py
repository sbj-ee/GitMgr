"""Tests for WorktreeEngine."""

from unittest.mock import MagicMock, patch

import pytest

from gitmgr.core.exceptions import WorktreeError
from gitmgr.core.worktree_ops import WorktreeEngine


class TestWorktreeEngine:
    """Tests for worktree operations via subprocess."""

    @patch("gitmgr.core.worktree_ops.subprocess_env.run")
    def test_list_worktrees(self, mock_run):
        """Test parsing of worktree list output."""
        # Mock git worktree list --porcelain output
        mock_output = """worktree /path/to/main
HEAD 1234567890abcdef1234567890abcdef12345678
branch refs/heads/main

worktree /path/to/feature
HEAD abcdef1234567890abcdef1234567890abcdef12
branch refs/heads/feature

"""
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = mock_output
        mock_run.return_value = mock_result

        engine = WorktreeEngine("/fake/repo")
        worktrees = engine.list_worktrees()

        # Verify parsing
        assert len(worktrees) == 2

        assert worktrees[0].path == "/path/to/main"
        assert worktrees[0].branch == "main"
        assert worktrees[0].head_oid == "1234567890abcdef1234567890abcdef12345678"
        assert not worktrees[0].is_bare
        assert not worktrees[0].is_locked

        assert worktrees[1].path == "/path/to/feature"
        assert worktrees[1].branch == "feature"

    @patch("gitmgr.core.worktree_ops.subprocess_env.run")
    def test_add_worktree(self, mock_run):
        """Test adding a worktree."""
        # Mock successful add
        mock_add_result = MagicMock()
        mock_add_result.returncode = 0
        mock_add_result.stderr = ""

        # Mock list output after add
        mock_list_result = MagicMock()
        mock_list_result.returncode = 0
        mock_list_result.stdout = """worktree /new/worktree
HEAD abcdef1234567890abcdef1234567890abcdef12
branch refs/heads/feature

"""
        # First call is add, second is list
        mock_run.side_effect = [mock_add_result, mock_list_result]

        engine = WorktreeEngine("/fake/repo")
        worktree = engine.add_worktree("/new/worktree", "feature", create_branch=False)

        # Verify command was called
        assert mock_run.call_count == 2
        add_call = mock_run.call_args_list[0]
        assert add_call[1]["cwd"] == "/fake/repo"
        assert "worktree" in add_call[0][0]
        assert "add" in add_call[0][0]
        assert "/new/worktree" in add_call[0][0]
        assert "feature" in add_call[0][0]

        # Verify result
        assert worktree.path == "/new/worktree"
        assert worktree.branch == "feature"

    @patch("gitmgr.core.worktree_ops.subprocess_env.run")
    def test_add_worktree_create_branch(self, mock_run):
        """Test adding a worktree with branch creation."""
        # Mock successful add
        mock_add_result = MagicMock()
        mock_add_result.returncode = 0

        # Mock list
        mock_list_result = MagicMock()
        mock_list_result.returncode = 0
        mock_list_result.stdout = ""

        mock_run.side_effect = [mock_add_result, mock_list_result]

        engine = WorktreeEngine("/fake/repo")
        worktree = engine.add_worktree("/new/worktree", "new-branch", create_branch=True)

        # Verify -b flag was used
        add_call = mock_run.call_args_list[0]
        cmd = add_call[0][0]
        assert "-b" in cmd
        assert "new-branch" in cmd

    @patch("gitmgr.core.worktree_ops.subprocess_env.run")
    def test_remove_worktree(self, mock_run):
        """Test removing a worktree."""
        # Mock successful remove
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stderr = ""
        mock_run.return_value = mock_result

        engine = WorktreeEngine("/fake/repo")
        engine.remove_worktree("/old/worktree")

        # Verify command
        assert mock_run.called
        call_args = mock_run.call_args
        cmd = call_args[0][0]
        assert "worktree" in cmd
        assert "remove" in cmd
        assert "/old/worktree" in cmd

    @patch("gitmgr.core.worktree_ops.subprocess_env.run")
    def test_remove_worktree_force(self, mock_run):
        """Test force removing a worktree."""
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_run.return_value = mock_result

        engine = WorktreeEngine("/fake/repo")
        engine.remove_worktree("/old/worktree", force=True)

        # Verify --force flag
        call_args = mock_run.call_args
        cmd = call_args[0][0]
        assert "--force" in cmd

    @patch("gitmgr.core.worktree_ops.subprocess_env.run")
    def test_git_not_found(self, mock_run):
        """Test error when git is not in PATH."""
        mock_run.side_effect = FileNotFoundError()

        engine = WorktreeEngine("/fake/repo")

        with pytest.raises(WorktreeError, match="git not found"):
            engine.list_worktrees()

    @patch("gitmgr.core.worktree_ops.subprocess_env.run")
    def test_list_worktrees_failure(self, mock_run):
        """Test error handling for failed list command."""
        mock_result = MagicMock()
        mock_result.returncode = 1
        mock_result.stderr = "fatal: not a git repository"
        mock_run.return_value = mock_result

        engine = WorktreeEngine("/fake/repo")

        with pytest.raises(WorktreeError, match="git worktree list failed"):
            engine.list_worktrees()
