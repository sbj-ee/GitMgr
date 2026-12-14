"""Custom delegate for painting the commit graph inline with the message."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from gitmgr.core.datatypes import GraphNode, RefLabel, RefType

# Color palette for branch lanes (Tower-inspired muted tones)
LANE_COLORS = [
    QColor("#4078c0"),  # blue
    QColor("#6cc644"),  # green
    QColor("#bd2c00"),  # red
    QColor("#6e5494"),  # purple
    QColor("#c9510c"),  # orange
    QColor("#0086b3"),  # teal
    QColor("#795da3"),  # violet
    QColor("#183691"),  # dark blue
]

LANE_WIDTH = 18
NODE_RADIUS = 5
LINE_WIDTH = 2.0
GRAPH_PADDING = 8  # padding between graph and text
GRAPH_LEFT_MARGIN = 4

# Wide graphs (many parallel branches) are squeezed so the commit
# descriptions stay readable: the graph gets at most this share of the
# Description column (but always room for a few full-width lanes), lanes
# shrink toward MIN_LANE_WIDTH, and anything still wider is clipped.
MAX_GRAPH_FRACTION = 0.35
MIN_GRAPH_LANES = 4
MIN_LANE_WIDTH = 8

# Ref label pill styling
PILL_HEIGHT = 16
PILL_HPAD = 5       # horizontal text padding inside pill
PILL_SPACING = 4    # gap between consecutive pills
PILL_RADIUS = 3     # rounded rectangle corner radius

# Colors for ref label types
PILL_COLORS = {
    RefType.LOCAL_BRANCH: QColor("#4078c0"),   # blue
    RefType.REMOTE_BRANCH: QColor("#6e5494"),  # purple
    RefType.TAG: QColor("#e8a230"),            # amber
    RefType.HEAD: QColor("#28a745"),           # green
}
PILL_HEAD_COLOR = QColor("#28a745")            # green for HEAD branch
PILL_TEXT_COLOR = QColor(255, 255, 255)        # white text on filled pills (both themes)


class GraphMessageDelegate(QStyledItemDelegate):
    """Paints the commit graph inline with the message text.

    The graph lanes are drawn at the left of the cell, and the commit
    message text starts immediately after the graph area.  This avoids
    a fixed-width graph column that can't adapt to branch depth.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._nodes: list[GraphNode] = []
        self._max_graph_width: int = 0
        self._lane_count: int = 0

    def set_graph_nodes(self, nodes: list[GraphNode]):
        """Update the graph data and recompute the max width."""
        self._nodes = nodes
        self._max_graph_width = self._compute_max_graph_width()

    def _compute_max_graph_width(self) -> int:
        """Compute a consistent graph width from the max lane used."""
        if not self._nodes:
            self._lane_count = 0
            return 0
        max_col = 0
        for node in self._nodes:
            max_col = max(max_col, node.column)
            for c in node.parent_columns:
                max_col = max(max_col, c)
            for c in node.incoming_lanes:
                max_col = max(max_col, c)
            for c in node.outgoing_lanes:
                max_col = max(max_col, c)
        self._lane_count = max_col + 1
        return self._lane_count * LANE_WIDTH + GRAPH_PADDING

    @property
    def graph_width(self) -> int:
        """The pixel width the graph would use at full lane spacing."""
        return self._max_graph_width

    def graph_layout(self, cell_width: int) -> tuple[float, int]:
        """Lane spacing and total graph width (incl. padding) for a cell.

        Full LANE_WIDTH spacing when the graph fits in MAX_GRAPH_FRACTION of
        the column; otherwise lanes are squeezed (down to MIN_LANE_WIDTH)
        and the graph is clipped at that share.
        """
        lanes = self._lane_count
        if lanes <= 0:
            return float(LANE_WIDTH), 0
        cap = max(MIN_GRAPH_LANES * LANE_WIDTH,
                  int(cell_width * MAX_GRAPH_FRACTION))
        full = lanes * LANE_WIDTH + GRAPH_LEFT_MARGIN
        if full <= cap:
            return float(LANE_WIDTH), full + GRAPH_PADDING
        lane_w = max(float(MIN_LANE_WIDTH), (cap - GRAPH_LEFT_MARGIN) / lanes)
        width = min(int(lanes * lane_w) + GRAPH_LEFT_MARGIN, cap)
        return lane_w, width + GRAPH_PADDING

    def _lane_x(self, left: float, col: int, lane_w: float = LANE_WIDTH) -> float:
        """Get the x center coordinate for a lane column."""
        return left + GRAPH_LEFT_MARGIN + col * lane_w + lane_w / 2

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        """Paint graph + message text in one cell."""
        row = index.row()
        if row >= len(self._nodes):
            super().paint(painter, option, index)
            return

        node = self._nodes[row]
        rect = option.rect
        painter.save()
        painter.setClipRect(rect)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # HiDPI scaling
        dpr = painter.device().devicePixelRatioF() if painter.device() else 1.0
        lane_w, gw = self.graph_layout(rect.width())
        # Squeezed lanes get proportionally smaller dots and thinner lines.
        node_radius = min(NODE_RADIUS, lane_w * 0.42) * dpr
        line_width = min(LINE_WIDTH, max(lane_w / 4, 1.25)) * dpr

        # Background for selection
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, option.palette.highlight())

        left = float(rect.left())
        mid_y = float(rect.center().y())
        top_y = float(rect.top())
        bot_y = float(rect.bottom())
        incoming = set(node.incoming_lanes)
        outgoing = set(node.outgoing_lanes)

        # ── Graph drawing ────────────────────────────────────────────

        # Lanes beyond the capped width are cut off, not drawn over text.
        painter.save()
        painter.setClipRect(QRectF(rect.left(), rect.top(),
                                   max(gw - GRAPH_PADDING / 2, 0), rect.height()))

        # Helper to get stable lane color from lane_color_map
        lcm = node.lane_color_map

        def _lane_color(col: int) -> QColor:
            ci = lcm.get(col, col)
            return LANE_COLORS[ci % len(LANE_COLORS)]

        # 1. Through-lines: lanes continuing straight through this row
        through = (incoming & outgoing) - {node.column}
        for col in through:
            color = _lane_color(col)
            painter.setPen(QPen(color, line_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            x = self._lane_x(left, col, lane_w)
            painter.drawLine(QPointF(x, top_y), QPointF(x, bot_y))

        # 2. Incoming line to this node from above
        if node.column in incoming:
            color = _lane_color(node.column)
            painter.setPen(QPen(color, line_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            x = self._lane_x(left, node.column, lane_w)
            painter.drawLine(QPointF(x, top_y), QPointF(x, mid_y))

        # 3. Outgoing lines from node to parent lanes
        for pcol in node.parent_columns:
            color = _lane_color(pcol)
            painter.setPen(QPen(color, line_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            x_node = self._lane_x(left, node.column, lane_w)
            x_parent = self._lane_x(left, pcol, lane_w)
            if node.column == pcol:
                painter.drawLine(QPointF(x_node, mid_y), QPointF(x_node, bot_y))
            else:
                path = QPainterPath()
                path.moveTo(x_node, mid_y)
                ctrl_y = mid_y + (bot_y - mid_y) * 0.5
                path.cubicTo(x_node, ctrl_y, x_parent, ctrl_y, x_parent, bot_y)
                painter.drawPath(path)

        # 4. Incoming merge curves (lanes converging into this node)
        for col in incoming - {node.column}:
            if col not in outgoing and col not in through:
                color = _lane_color(col)
                painter.setPen(QPen(color, line_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                x_from = self._lane_x(left, col, lane_w)
                x_to = self._lane_x(left, node.column, lane_w)
                path = QPainterPath()
                path.moveTo(x_from, top_y)
                ctrl_y = top_y + (mid_y - top_y) * 0.5
                path.cubicTo(x_from, ctrl_y, x_to, ctrl_y, x_to, mid_y)
                painter.drawPath(path)

        # 5. Node circle (ring: theme-aware center, colored border)
        node_x = self._lane_x(left, node.column, lane_w)
        color = LANE_COLORS[node.color_index % len(LANE_COLORS)]
        painter.setPen(QPen(color, 2.5 * dpr))
        painter.setBrush(option.palette.base().color())
        painter.drawEllipse(QPointF(node_x, mid_y), node_radius, node_radius)
        painter.restore()  # end of graph clip

        # ── Ref label pills ───────────────────────────────────────────

        pill_x = rect.left() + gw
        pill_width = 0
        if node.ref_labels:
            fm = QFontMetrics(option.font)
            pill_width = self._measure_pills(node.ref_labels, fm)
            self._draw_pills(painter, node.ref_labels, pill_x, mid_y, fm)

        # ── Message text ─────────────────────────────────────────────

        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        text_left = rect.left() + gw + pill_width
        text_rect = QRectF(
            text_left, rect.top(),
            rect.right() - text_left, rect.height(),
        )
        if option.state & QStyle.StateFlag.State_Selected:
            painter.setPen(option.palette.highlightedText().color())
        else:
            painter.setPen(option.palette.text().color())
        painter.setFont(option.font)
        # Elide so a narrow column ends with "…" rather than a cut-off word.
        text = QFontMetrics(option.font).elidedText(
            text, Qt.TextElideMode.ElideRight, max(int(text_rect.width()) - 4, 0),
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            text,
        )

        painter.restore()

    def _measure_pills(self, labels: list[RefLabel], fm: QFontMetrics) -> int:
        """Return the total pixel width needed for all ref label pills."""
        total = 0
        for label in labels:
            text_w = fm.horizontalAdvance(label.name)
            total += text_w + PILL_HPAD * 2 + PILL_SPACING
        return total

    def _draw_pills(
        self,
        painter: QPainter,
        labels: list[RefLabel],
        x: float,
        y_center: float,
        fm: QFontMetrics,
    ):
        """Draw ref label pills starting at x, centered on y_center."""
        for label in labels:
            bg = PILL_HEAD_COLOR if label.is_head else PILL_COLORS.get(
                label.ref_type, PILL_COLORS[RefType.LOCAL_BRANCH]
            )
            text_w = fm.horizontalAdvance(label.name)
            pill_w = text_w + PILL_HPAD * 2
            pill_rect = QRectF(x, y_center - PILL_HEIGHT / 2, pill_w, PILL_HEIGHT)

            if label.ref_type == RefType.TAG:
                # Outlined pill for tags
                painter.setPen(QPen(bg, 1.5))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(pill_rect, PILL_RADIUS, PILL_RADIUS)
                painter.setPen(bg)
            else:
                # Filled pill for branches
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(bg)
                painter.drawRoundedRect(pill_rect, PILL_RADIUS, PILL_RADIUS)
                painter.setPen(PILL_TEXT_COLOR)

            text_rect = QRectF(x + PILL_HPAD, pill_rect.top(), text_w, PILL_HEIGHT)
            painter.drawText(
                text_rect,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                label.name,
            )
            x += pill_w + PILL_SPACING

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        # Base height from font, ensure enough for graph nodes
        fm = QFontMetrics(option.font)
        text_height = fm.height() + 6
        return QSize(200, max(text_height, 26))


# Keep the old name as an alias for backwards compatibility in tests
GraphDelegate = GraphMessageDelegate
