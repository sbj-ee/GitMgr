"""Human-friendly date formatting (no Qt dependency)."""

from __future__ import annotations

import datetime as _dt


def format_relative(
    when: _dt.datetime, now: _dt.datetime | None = None,
) -> str:
    """Format a timestamp relative to now, like "3 hours ago".

    Recent times are relative; within the last week as days; older
    dates fall back to "Jul 25" (this year) or "Jul 25, 2024".
    """
    if now is None:
        now = _dt.datetime.now(tz=when.tzinfo)
    if (when.tzinfo is None) != (now.tzinfo is None):
        # Mixed naive/aware: compare in the naive local frame.
        when = when.replace(tzinfo=None)
        now = now.replace(tzinfo=None)

    seconds = (now - when).total_seconds()
    if seconds < 0:
        # Clock skew or future-dated commits: show the absolute date.
        return _absolute_short(when, now)
    if seconds < 60:
        return "just now"
    minutes = int(seconds // 60)
    if minutes < 60:
        return _plural(minutes, "minute")
    hours = minutes // 60
    if hours < 24:
        return _plural(hours, "hour")
    days = hours // 24
    if days == 1:
        return "yesterday"
    if days < 7:
        return f"{days} days ago"
    return _absolute_short(when, now)


def format_full(when: _dt.datetime) -> str:
    """Full timestamp for tooltips, e.g. "2026-11-12 15:14 -0600"."""
    if when.tzinfo is not None:
        return when.strftime("%Y-%m-%d %H:%M %z")
    return when.strftime("%Y-%m-%d %H:%M")


def _plural(n: int, unit: str) -> str:
    return f"{n} {unit}{'' if n == 1 else 's'} ago"


def _absolute_short(when: _dt.datetime, now: _dt.datetime) -> str:
    month_day = f"{when.strftime('%b')} {when.day}"
    if when.year == now.year:
        return month_day
    return f"{month_day}, {when.year}"
