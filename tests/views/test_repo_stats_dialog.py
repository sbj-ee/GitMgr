"""Tests for repository statistics dialog."""

from __future__ import annotations

import pytest

from gitmgr.core.stats_ops import ContributorStats, RepositoryStats
from gitmgr.views.repo_stats_dialog import RepoStatsDialog


def test_dialog_creation(qtbot):
    """RepoStatsDialog creates and shows correct window title."""
    stats = RepositoryStats(
        total_commits=100,
        contributors=[
            ContributorStats("Alice", "alice@test.com", 60),
            ContributorStats("Bob", "bob@test.com", 40),
        ],
        tracked_files=50,
        total_branches=5,
        total_tags=3,
        first_commit_date="2024-01-01T00:00:00",
        last_commit_date="2024-12-31T23:59:59",
        repository_size_mb=1.5,
    )
    dialog = RepoStatsDialog(stats)
    qtbot.addWidget(dialog)
    assert dialog.windowTitle() == "Repository Statistics"


def test_dialog_with_empty_stats(qtbot):
    """RepoStatsDialog handles zero stats without error."""
    stats = RepositoryStats(
        total_commits=0,
        contributors=[],
        tracked_files=0,
        total_branches=0,
        total_tags=0,
    )
    dialog = RepoStatsDialog(stats)
    qtbot.addWidget(dialog)
    assert dialog.windowTitle() == "Repository Statistics"


def test_dialog_minimum_size(qtbot):
    """RepoStatsDialog has minimum dimensions set."""
    stats = RepositoryStats(total_commits=0)
    dialog = RepoStatsDialog(stats)
    qtbot.addWidget(dialog)
    assert dialog.minimumWidth() == 500
    assert dialog.minimumHeight() == 400
