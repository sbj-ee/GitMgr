"""A wide branch graph is squeezed and capped so descriptions stay readable."""

import pytest
from PySide6.QtCore import QModelIndex, QRect
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QStyleOptionViewItem

from gitmgr.core.datatypes import GraphNode
from gitmgr.delegates.graph_delegate import (
    GRAPH_PADDING,
    LANE_WIDTH,
    MAX_GRAPH_FRACTION,
    MIN_GRAPH_LANES,
    MIN_LANE_WIDTH,
    GraphMessageDelegate,
)


def _delegate(lanes: int) -> GraphMessageDelegate:
    d = GraphMessageDelegate()
    node = GraphNode(commit=None, column=0,
                     incoming_lanes=tuple(range(lanes)),
                     outgoing_lanes=tuple(range(lanes)))
    d.set_graph_nodes([node])
    return d


def test_narrow_graph_keeps_full_lane_spacing(qapp):
    lane_w, width = _delegate(3).graph_layout(600)
    assert lane_w == LANE_WIDTH
    assert width == 3 * LANE_WIDTH + 4 + GRAPH_PADDING


@pytest.mark.parametrize("cell", [300, 450, 600, 900])
def test_wide_graph_fits_within_its_share(qapp, cell):
    lane_w, width = _delegate(17).graph_layout(cell)
    cap = max(MIN_GRAPH_LANES * LANE_WIDTH, int(cell * MAX_GRAPH_FRACTION))
    assert width - GRAPH_PADDING <= cap
    assert MIN_LANE_WIDTH <= lane_w <= LANE_WIDTH
    # Most of the column is left for the description.
    assert cell - width >= cell * 0.55 or cell < 300


def test_old_full_width_would_have_taken_most_of_the_column(qapp):
    d = _delegate(17)
    assert d.graph_width > 300 * 0.9  # what every row used to reserve


def test_squeezed_graph_paints_without_errors(qapp):
    d = _delegate(17)
    img = QImage(400, 26, QImage.Format.Format_ARGB32)
    painter = QPainter(img)
    opt = QStyleOptionViewItem()
    opt.rect = QRect(0, 0, 400, 26)
    d.paint(painter, opt, QModelIndex())
    painter.end()
