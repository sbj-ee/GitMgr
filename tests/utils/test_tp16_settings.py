"""Tests for TP16 settings properties."""

from __future__ import annotations

import pytest

from gitmgr.utils.settings import SettingsManager


def test_pull_strategy_default():
    """Default pull strategy is 'merge'."""
    sm = SettingsManager()
    assert sm.pull_strategy == "merge"


def test_pull_strategy_round_trip():
    sm = SettingsManager()
    sm.pull_strategy = "rebase"
    assert sm.pull_strategy == "rebase"
    sm.pull_strategy = "merge"  # restore


def test_diff_algorithm_default():
    sm = SettingsManager()
    assert sm.diff_algorithm == "myers"


def test_diff_algorithm_round_trip():
    sm = SettingsManager()
    sm.diff_algorithm = "patience"
    assert sm.diff_algorithm == "patience"
    sm.diff_algorithm = "myers"


def test_commit_subject_limit_default():
    sm = SettingsManager()
    assert sm.commit_subject_limit == 72


def test_commit_subject_limit_round_trip():
    sm = SettingsManager()
    sm.commit_subject_limit = 80
    assert sm.commit_subject_limit == 80
    sm.commit_subject_limit = 72


def test_max_diff_file_size_default():
    sm = SettingsManager()
    assert sm.max_diff_file_size_kb == 1024


def test_max_diff_file_size_round_trip():
    sm = SettingsManager()
    sm.max_diff_file_size_kb = 512
    assert sm.max_diff_file_size_kb == 512
    sm.max_diff_file_size_kb = 1024


def test_diff_word_wrap_default():
    sm = SettingsManager()
    assert sm.diff_word_wrap is False


def test_diff_word_wrap_round_trip():
    sm = SettingsManager()
    sm.diff_word_wrap = True
    assert sm.diff_word_wrap is True
    sm.diff_word_wrap = False


def test_confirm_destructive_default():
    sm = SettingsManager()
    assert sm.confirm_destructive_ops is True


def test_confirm_destructive_round_trip():
    sm = SettingsManager()
    sm.confirm_destructive_ops = False
    assert sm.confirm_destructive_ops is False
    sm.confirm_destructive_ops = True


def test_gpg_sign_commits_default():
    sm = SettingsManager()
    assert sm.gpg_sign_commits is False


def test_gpg_sign_commits_round_trip():
    sm = SettingsManager()
    sm.gpg_sign_commits = True
    assert sm.gpg_sign_commits is True
    sm.gpg_sign_commits = False
