"""Custom delegate for sidebar branch items with ahead/behind badges."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QRectF, Qt
from PySide6.QtGui import QFontMetrics, QPainter
from PySide6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem

from gitmgr.utils.theme import get_theme_colors

# Custom data roles for ahead/behind counts
AHEAD_ROLE = Qt.ItemDataRole.UserRole + 10
BEHIND_ROLE = Qt.ItemDataRole.UserRole + 11

_BADGE_GAP = 6
_BADGE_MARGIN = 8


class SidebarBranchDelegate(QStyledItemDelegate):
    """Delegate that right-aligns ahead/behind badges on branch items."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        # Let the default painting handle background, selection, icon, text
        super().paint(painter, option, index)

        ahead = index.data(AHEAD_ROLE)
        behind = index.data(BEHIND_ROLE)
        if not ahead and not behind:
            return

        colors = get_theme_colors()
        segments: list[tuple[str, object]] = []
        if ahead:
            segments.append((f"\u2191{ahead}", colors["success_fg"]))
        if behind:
            segments.append((f"\u2193{behind}", colors["danger_fg"]))

        painter.save()
        fm = QFontMetrics(option.font)
        painter.setFont(option.font)

        x = option.rect.right() - _BADGE_MARGIN
        for text, color in reversed(segments):
            badge_width = fm.horizontalAdvance(text)
            x -= badge_width
            badge_rect = QRectF(
                x,
                option.rect.top(),
                badge_width,
                option.rect.height(),
            )
            painter.setPen(color)
            painter.drawText(
                badge_rect,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                text,
            )
            x -= _BADGE_GAP

        painter.restore()
