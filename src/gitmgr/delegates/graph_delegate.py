"""Custom delegate for painting the commit graph in the history view."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem

from gitmgr.core.datatypes import GraphNode

# Color palette for branch lanes
LANE_COLORS = [
    QColor("#0366d6"),  # blue
    QColor("#28a745"),  # green
    QColor("#d73a49"),  # red
    QColor("#6f42c1"),  # purple
    QColor("#e36209"),  # orange
    QColor("#005cc5"),  # dark blue
    QColor("#22863a"),  # dark green
    QColor("#cb2431"),  # dark red
]

LANE_WIDTH = 16
NODE_RADIUS = 4


class GraphDelegate(QStyledItemDelegate):
    """Paints the commit graph lanes and nodes.

    Requires the model to provide GraphNode via a custom role.
    """

    def __init__(self, graph_nodes: list[GraphNode] | None = None, parent=None):
        super().__init__(parent)
        self._nodes: list[GraphNode] = graph_nodes or []

    def set_graph_nodes(self, nodes: list[GraphNode]):
        """Update the graph data."""
        self._nodes = nodes

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        """Paint the graph cell."""
        row = index.row()
        if row >= len(self._nodes):
            super().paint(painter, option, index)
            return

        node = self._nodes[row]
        rect = option.rect
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw selected/hover background
        if option.state & QStyleOptionViewItem.StateFlag.State_Selected:
            painter.fillRect(rect, option.palette.highlight())

        mid_y = rect.center().y()

        # Draw edges to parent columns
        for pcol in node.parent_columns:
            color = LANE_COLORS[pcol % len(LANE_COLORS)]
            pen = QPen(color, 2)
            painter.setPen(pen)

            x1 = rect.left() + node.column * LANE_WIDTH + LANE_WIDTH // 2
            x2 = rect.left() + pcol * LANE_WIDTH + LANE_WIDTH // 2

            if node.column == pcol:
                # Straight line down
                painter.drawLine(x1, mid_y, x1, rect.bottom())
            else:
                # Diagonal line to parent lane
                painter.drawLine(x1, mid_y, x2, rect.bottom())

        # Draw lines from above (continuation from parent row)
        # This is handled by the row above drawing to its bottom

        # Draw the node circle
        node_x = rect.left() + node.column * LANE_WIDTH + LANE_WIDTH // 2
        color = LANE_COLORS[node.column % len(LANE_COLORS)]
        painter.setPen(QPen(color, 2))
        painter.setBrush(color)
        painter.drawEllipse(
            node_x - NODE_RADIUS,
            mid_y - NODE_RADIUS,
            NODE_RADIUS * 2,
            NODE_RADIUS * 2,
        )

        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        row = index.row()
        if row < len(self._nodes):
            # Width based on maximum column used
            max_col = self._nodes[row].column
            for pcol in self._nodes[row].parent_columns:
                max_col = max(max_col, pcol)
            width = (max_col + 2) * LANE_WIDTH
            return QSize(max(width, 60), option.rect.height() or 24)
        return QSize(60, 24)
