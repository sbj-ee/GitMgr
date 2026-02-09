"""Tests for graph delegate HiDPI scaling."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from gitmgr.delegates.graph_delegate import (
    GraphMessageDelegate,
    LINE_WIDTH,
    NODE_RADIUS,
)


def test_graph_delegate_creates():
    """GraphMessageDelegate can be instantiated."""
    delegate = GraphMessageDelegate()
    assert delegate is not None
    assert delegate._nodes == []
    assert delegate._max_graph_width == 0


def test_graph_constants_exist():
    """LINE_WIDTH and NODE_RADIUS constants exist for scaling."""
    assert LINE_WIDTH == 2.0
    assert NODE_RADIUS == 5
