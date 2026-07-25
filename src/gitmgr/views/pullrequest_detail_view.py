"""Pull request detail panel for in-app review and merge."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import PullRequestDetails, PullRequestInfo
from gitmgr.utils.constants import apply_compact_layout


class PullRequestDetailPanel(QWidget):
    """Shows PR details and merge/review/comment actions.

    Signals:
        merge_requested(int, str, bool): number, method, delete_branch
        close_requested(int)
        reopen_requested(int)
        comment_requested(int, str)
        review_requested(int, str, str): number, event, body
        open_in_browser_requested(str)
        reload_requested(int)
    """

    merge_requested = Signal(int, str, bool)
    close_requested = Signal(int)
    reopen_requested = Signal(int)
    comment_requested = Signal(int, str)
    review_requested = Signal(int, str, str)
    open_in_browser_requested = Signal(str)
    reload_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pr: PullRequestInfo | None = None
        self._details: PullRequestDetails | None = None
        self._setup_ui()

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        apply_compact_layout(outer)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(scroll)

        content = QWidget()
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setSpacing(3)
        layout.setContentsMargins(0, 0, 0, 0)

        self._title_label = QLabel("Select a pull request")
        self._title_label.setWordWrap(True)
        font = self._title_label.font()
        font.setBold(True)
        self._title_label.setFont(font)
        layout.addWidget(self._title_label)

        self._meta_label = QLabel()
        self._meta_label.setWordWrap(True)
        self._meta_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        layout.addWidget(self._meta_label)

        self._status_label = QLabel()
        self._status_label.setWordWrap(True)
        layout.addWidget(self._status_label)

        action_row = QHBoxLayout()
        self._browser_btn = QPushButton("Open in Browser")
        self._browser_btn.clicked.connect(self._on_open_browser)
        action_row.addWidget(self._browser_btn)

        self._reload_btn = QPushButton("Reload")
        self._reload_btn.clicked.connect(self._on_reload)
        action_row.addWidget(self._reload_btn)
        action_row.addStretch()
        layout.addLayout(action_row)

        body_group = QGroupBox("Description")
        body_layout = QVBoxLayout(body_group)
        self._body_view = QPlainTextEdit()
        self._body_view.setReadOnly(True)
        self._body_view.setMaximumHeight(120)
        body_layout.addWidget(self._body_view)
        layout.addWidget(body_group)

        comments_group = QGroupBox("Comments & Reviews")
        comments_layout = QVBoxLayout(comments_group)
        self._comments_view = QPlainTextEdit()
        self._comments_view.setReadOnly(True)
        self._comments_view.setMaximumHeight(140)
        comments_layout.addWidget(self._comments_view)
        layout.addWidget(comments_group)

        review_group = QGroupBox("Review")
        review_layout = QVBoxLayout(review_group)
        self._review_body = QPlainTextEdit()
        self._review_body.setPlaceholderText("Review comment (optional)...")
        self._review_body.setMaximumHeight(56)
        review_layout.addWidget(self._review_body)

        review_buttons = QHBoxLayout()
        self._approve_btn = QPushButton("Approve")
        self._approve_btn.clicked.connect(
            lambda: self._emit_review("approve")
        )
        review_buttons.addWidget(self._approve_btn)

        self._changes_btn = QPushButton("Request Changes")
        self._changes_btn.clicked.connect(
            lambda: self._emit_review("request-changes")
        )
        review_buttons.addWidget(self._changes_btn)

        self._review_comment_btn = QPushButton("Review Comment")
        self._review_comment_btn.clicked.connect(
            lambda: self._emit_review("comment")
        )
        review_buttons.addWidget(self._review_comment_btn)
        review_buttons.addStretch()
        review_layout.addLayout(review_buttons)
        layout.addWidget(review_group)

        comment_group = QGroupBox("Comment")
        comment_layout = QVBoxLayout(comment_group)
        self._comment_body = QPlainTextEdit()
        self._comment_body.setPlaceholderText("Add a comment...")
        self._comment_body.setMaximumHeight(56)
        comment_layout.addWidget(self._comment_body)

        self._comment_btn = QPushButton("Post Comment")
        self._comment_btn.clicked.connect(self._on_post_comment)
        comment_layout.addWidget(self._comment_btn)
        layout.addWidget(comment_group)

        merge_group = QGroupBox("Merge")
        merge_layout = QFormLayout(merge_group)
        self._merge_method = QComboBox()
        self._merge_method.addItems(["Merge commit", "Squash", "Rebase"])
        merge_layout.addRow("Strategy:", self._merge_method)

        self._delete_branch_check = QCheckBox("Delete head branch after merge")
        merge_layout.addRow("", self._delete_branch_check)

        merge_buttons = QHBoxLayout()
        self._merge_btn = QPushButton("Merge Pull Request")
        self._merge_btn.clicked.connect(self._on_merge)
        merge_buttons.addWidget(self._merge_btn)

        self._close_btn = QPushButton("Close")
        self._close_btn.clicked.connect(self._on_close)
        merge_buttons.addWidget(self._close_btn)

        self._reopen_btn = QPushButton("Reopen")
        self._reopen_btn.clicked.connect(self._on_reopen)
        merge_buttons.addWidget(self._reopen_btn)
        merge_buttons.addStretch()
        merge_layout.addRow("", merge_buttons)
        layout.addWidget(merge_group)

        layout.addStretch()
        self._set_actions_enabled(False)

    def show_loading(self, pr: PullRequestInfo):
        """Show a loading state while details are fetched."""
        self._pr = pr
        self._details = None
        title = pr.title
        if pr.is_draft:
            title = f"[Draft] {title}"
        self._title_label.setText(f"#{pr.number} {title}")
        self._meta_label.setText(
            f"{pr.author} · {pr.head_branch} → {pr.base_branch}"
        )
        self._status_label.setText("Loading details...")
        self._body_view.clear()
        self._comments_view.clear()
        self._set_actions_enabled(False)

    def show_details(self, details: PullRequestDetails):
        """Populate the panel with full PR details."""
        self._details = details
        title = details.title
        if details.is_draft:
            title = f"[Draft] {title}"
        self._title_label.setText(f"#{details.number} {title}")
        self._meta_label.setText(
            f"{details.author} · {details.head_branch} → {details.base_branch}"
        )

        status_parts = [details.state]
        if details.review_decision:
            status_parts.append(details.review_decision.replace("_", " "))
        if details.mergeable:
            status_parts.append(f"mergeable: {details.mergeable}")
        if details.merge_state_status:
            status_parts.append(details.merge_state_status.replace("_", " "))
        self._status_label.setText(" · ".join(status_parts))

        self._body_view.setPlainText(details.body or "(No description)")
        self._comments_view.setPlainText(self._format_comments(details))

        is_open = details.state == "OPEN"
        can_merge = is_open and details.mergeable == "MERGEABLE"
        self._set_actions_enabled(True)
        self._merge_btn.setEnabled(can_merge and not details.is_draft)
        self._close_btn.setEnabled(is_open)
        self._reopen_btn.setEnabled(details.state == "CLOSED")
        self._approve_btn.setEnabled(is_open)
        self._changes_btn.setEnabled(is_open)
        self._review_comment_btn.setEnabled(is_open)
        self._comment_btn.setEnabled(is_open)

    def show_error(self, message: str):
        """Show an error while loading or updating a PR."""
        self._status_label.setText(f"Error: {message}")
        self._set_actions_enabled(False)
        if self._pr:
            self._reload_btn.setEnabled(True)
            self._browser_btn.setEnabled(True)

    def clear(self):
        """Reset the panel to its initial empty state."""
        self._pr = None
        self._details = None
        self._title_label.setText("Select a pull request")
        self._meta_label.clear()
        self._status_label.clear()
        self._body_view.clear()
        self._comments_view.clear()
        self._review_body.clear()
        self._comment_body.clear()
        self._set_actions_enabled(False)

    @staticmethod
    def _format_comments(details: PullRequestDetails) -> str:
        if not details.comments:
            return "(No comments yet)"
        lines = []
        for comment in details.comments:
            prefix = "Review" if comment.kind == "review" else "Comment"
            header = f"{prefix} by {comment.author}"
            if comment.created_at:
                header += f" · {comment.created_at}"
            lines.append(header)
            lines.append(comment.body or "(empty)")
            lines.append("")
        return "\n".join(lines).strip()

    def _set_actions_enabled(self, enabled: bool):
        for widget in (
            self._browser_btn,
            self._reload_btn,
            self._approve_btn,
            self._changes_btn,
            self._review_comment_btn,
            self._comment_btn,
            self._merge_btn,
            self._close_btn,
            self._reopen_btn,
            self._merge_method,
            self._delete_branch_check,
            self._review_body,
            self._comment_body,
        ):
            widget.setEnabled(enabled)

    def _current_number(self) -> int | None:
        if self._details:
            return self._details.number
        if self._pr:
            return self._pr.number
        return None

    @Slot()
    def _on_open_browser(self):
        url = ""
        if self._details:
            url = self._details.url
        elif self._pr:
            url = self._pr.url
        if url:
            self.open_in_browser_requested.emit(url)

    @Slot()
    def _on_reload(self):
        number = self._current_number()
        if number is not None:
            self.reload_requested.emit(number)

    @Slot()
    def _on_post_comment(self):
        number = self._current_number()
        if number is None:
            return
        self.comment_requested.emit(number, self._comment_body.toPlainText())

    def _emit_review(self, event: str):
        number = self._current_number()
        if number is None:
            return
        self.review_requested.emit(
            number, event, self._review_body.toPlainText()
        )

    @Slot()
    def _on_merge(self):
        number = self._current_number()
        if number is None:
            return
        method_map = {
            0: "merge",
            1: "squash",
            2: "rebase",
        }
        method = method_map.get(self._merge_method.currentIndex(), "merge")
        self.merge_requested.emit(
            number, method, self._delete_branch_check.isChecked()
        )

    @Slot()
    def _on_close(self):
        number = self._current_number()
        if number is not None:
            self.close_requested.emit(number)

    @Slot()
    def _on_reopen(self):
        number = self._current_number()
        if number is not None:
            self.reopen_requested.emit(number)
