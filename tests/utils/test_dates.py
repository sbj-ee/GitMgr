"""Tests for relative date formatting."""

from __future__ import annotations

import datetime as dt

import pytest

from gitmgr.utils.dates import format_full, format_relative

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (dt.timedelta(seconds=5), "just now"),
        (dt.timedelta(minutes=1), "1 minute ago"),
        (dt.timedelta(minutes=59), "59 minutes ago"),
        (dt.timedelta(hours=1), "1 hour ago"),
        (dt.timedelta(hours=23), "23 hours ago"),
        (dt.timedelta(days=1), "yesterday"),
        (dt.timedelta(days=6), "6 days ago"),
        (dt.timedelta(days=7), "Dec 7"),
        (dt.timedelta(days=60), "Oct 15"),
        (dt.timedelta(days=400), "Nov 9, 2025"),
    ],
)
def test_format_relative(delta, expected):
    assert format_relative(NOW - delta, now=NOW) == expected


def test_future_date_shows_absolute():
    assert format_relative(NOW + dt.timedelta(days=2), now=NOW) == "Dec 16"


def test_other_timezone_compares_correctly():
    tz = dt.timezone(dt.timedelta(hours=-6))
    two_hours_ago = (NOW - dt.timedelta(hours=2)).astimezone(tz)
    assert format_relative(two_hours_ago, now=NOW) == "2 hours ago"


def test_mixed_naive_and_aware_does_not_raise():
    naive = dt.datetime(2026, 12, 14, 9, 0)
    assert format_relative(naive, now=NOW) == "3 hours ago"


def test_format_full_includes_offset():
    tz = dt.timezone(dt.timedelta(hours=-6))
    when = dt.datetime(2026, 11, 12, 15, 14, tzinfo=tz)
    assert format_full(when) == "2026-11-12 15:14 -0600"
