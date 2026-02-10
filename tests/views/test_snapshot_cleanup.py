"""Tests for TP17 snapshot auto-cleanup wiring."""

from __future__ import annotations

import pytest

from gitmgr.utils.settings import SettingsManager


def test_snapshot_auto_cleanup_days_setting():
    """SettingsManager should have snapshot_auto_cleanup_days property."""
    mgr = SettingsManager()
    assert hasattr(mgr, "snapshot_auto_cleanup_days")
    # Default should be 30
    assert mgr.snapshot_auto_cleanup_days == 30
