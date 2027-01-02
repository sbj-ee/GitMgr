"""Main application window."""

import os
import sys
from collections import OrderedDict
from typing import Optional

import pygit2
from loguru import logger
from PySide6.QtCore import QEvent, QSettings, QSize, Qt, QTimer, Slot
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTabBar,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gitmgr.constants import (
    APP_DISPLAY_NAME,
    APP_NAME,
    APP_VERSION,
    CENTER_PANEL_MIN_WIDTH,
    COMMIT_DIFF_CACHE_SIZE,
    COMMIT_LOADING_DELAY_MS,
    RIGHT_PANEL_DEFAULT_WIDTH,
    RIGHT_PANEL_MIN_WIDTH,
    SIDEBAR_DEFAULT_WIDTH,
    SIDEBAR_MIN_WIDTH,
    SPLITTER_HANDLE_WIDTH,
    STATUS_DEBOUNCE_MS,
)
from gitmgr.core import subprocess_env
from gitmgr.core.blame_engine import BlameEngine
from gitmgr.core.commit_ops import CommitEngine
from gitmgr.core.datatypes import CommitInfo, FileEntry
from gitmgr.core.merge_ops import MergeEngine
from gitmgr.core.repository import GitRepository
from gitmgr.core.stash_ops import StashEngine
from gitmgr.core.staging import StagingEngine
from gitmgr.core.exceptions import UndoError
from gitmgr.core.undo_ops import UndoEngine, UndoStack
from gitmgr.core.pullrequest_ops import PullRequestEngine
from gitmgr.core.remote_ops import RemoteEngine
from gitmgr.core.tag_ops import TagEngine
from gitmgr.views.blame_view import BlameView
from gitmgr.views.branch_comparison_view import BranchComparisonView
from gitmgr.views.command_palette import CommandPalette, PaletteCommand
from gitmgr.views.conflict_view import ConflictView
from gitmgr.views.commit_detail import CommitDetailView
from gitmgr.views.commit_panel import CommitPanel
from gitmgr.views.create_pr_dialog import CreatePRDialog
from gitmgr.views.diff_viewer import DiffViewer
from gitmgr.views.image_diff_view import ImageDiffView, is_image_path
from gitmgr.views.launch_watch import watch_launch
from gitmgr.views.history_view import HistoryView
from gitmgr.views.pullrequest_view import PullRequestView
from gitmgr.views.rebase_view import RebaseView
from gitmgr.views.reflog_view import ReflogView
from gitmgr.views.sidebar import Sidebar
from gitmgr.views.error_indicator import ErrorIndicator
from gitmgr.views.statusbar_progress import StatusBarProgress
from gitmgr.views.revision_browser import RevisionBrowserView
from gitmgr.views.welcome_view import WelcomeView
from gitmgr.views.working_copy_view import WorkingCopyView
from gitmgr.workers.commit_diff_worker import CommitDiffWorker
from gitmgr.workers.diff_worker import DiffWorker
from gitmgr.workers.fetch_worker import FetchWorker
from gitmgr.workers.log_worker import LogWorker
from gitmgr.workers.commit_worker import CommitWorker, MergeWorker, WorkerRelay
from gitmgr.workers.pull_worker import PullWorker
from gitmgr.workers.pr_worker import (
    PullRequestActionWorker,
    PullRequestDetailWorker,
    PullRequestWorker,
)
from gitmgr.workers.push_worker import PushWorker
from gitmgr.utils.icons import app_icon, ui_icon
from gitmgr.utils.settings import SettingsManager
from gitmgr.workers.status_worker import StatusWorker


class MainWindow(QMainWindow):
    """Main application window with sidebar, center panel, and detail panel."""

    def __init__(self, app=None):
        super().__init__()
        self._app = app  # GitMgrApp for multi-window management
        self._repo_path: Optional[str] = None
        self._repo: Optional[GitRepository] = None
        self._settings = QSettings()

        # Diff viewer options state
        self._settings_mgr = SettingsManager()
        self._diff_ignore_ws: bool = self._settings_mgr.diff_ignore_whitespace
        self._diff_context_lines: int = self._settings_mgr.diff_context_lines
        # In-flight commit diff (History selection); superseded ones are
        # cancelled and their results ignored.
        self._commit_diff_worker: CommitDiffWorker | None = None
        self._pending_commit_oid: str | None = None
        self._pending_commit: CommitInfo | None = None
        # Commits shown by Compare Commits in the main diff viewer, for
        # External Diff; cleared when a working-copy diff replaces it.
        self._compare_oids: tuple[str, str] | None = None
        # Recently viewed commit diffs, so revisiting a commit is instant.
        # Keyed by (repo path, oid, ignore-whitespace, context lines).
        self._commit_diff_cache: OrderedDict = OrderedDict()
        # Shows "Loading changes…" only if a diff is slow, so quick ones
        # replace the panel in one step instead of blanking it first.
        self._commit_loading_timer = QTimer(self)
        self._commit_loading_timer.setSingleShot(True)
        self._commit_loading_timer.setInterval(COMMIT_LOADING_DELAY_MS)
        self._commit_loading_timer.timeout.connect(self._show_pending_commit_loading)
        self._current_diff_file: Optional[str] = None
        self._current_diff_source: str = ""  # "unstaged"/"staged"/"commit:<oid>"

        # Tab state
        self._tab_states: list[dict] = []
        self._current_tab_index: int = -1
        self._switching_tabs: bool = False
        self._undo_guard: bool = False
        self._empty_undo_stack = UndoStack()
        self._commit_running: bool = False
        self._merge_running: bool = False

        # Navigation history (per-tab, stored in tab_states)
        self._nav_back: list[tuple[int, dict]] = []
        self._nav_forward: list[tuple[int, dict]] = []

        # Debounce timer for auto-refresh
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(STATUS_DEBOUNCE_MS)
        self._refresh_timer.timeout.connect(self._refresh_status)

        # Auto-fetch timer (interval configured from settings when repo opens)
        self._auto_fetch_timer = QTimer(self)
        self._auto_fetch_timer.timeout.connect(self._auto_fetch)

        self._setup_ui()
        self._setup_menus()
        self._setup_toolbar()
        self._setup_statusbar()
        self._setup_command_palette()
        self._restore_geometry()
        self._sync_theme_menu()

        # Show welcome screen at startup (and hide the right-hand panel,
        # which the welcome page does not use)
        self._center_stack.setCurrentWidget(self._welcome_view)
        self._apply_layout_for_center_page(
            self._center_stack.indexOf(self._welcome_view)
        )

        # Restore saved tabs from previous session
        self._restore_tabs()

        logger.info("MainWindow initialized")

    def _setup_ui(self):
        """Build the main layout with three-panel splitter."""
        self.setWindowTitle(APP_DISPLAY_NAME)
        self.setMinimumSize(QSize(900, 600))

        # Central widget with horizontal splitter
        self._main_splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: Sidebar with branches, tags, stashes, remotes
        self._sidebar = Sidebar()
        self._sidebar.setMinimumWidth(SIDEBAR_MIN_WIDTH)
        self._sidebar.working_copy_clicked.connect(
            lambda: self._navigate_to_page(0)
        )
        self._sidebar.history_clicked.connect(
            lambda: self._navigate_to_page(1)
        )
        self._sidebar.branch_checkout_requested.connect(self._on_checkout_branch)
        self._sidebar.branch_create_requested.connect(self._on_create_branch)
        self._sidebar.branch_delete_requested.connect(self._on_delete_branch)
        self._sidebar.branch_merge_requested.connect(self._on_merge_branch)
        self._sidebar.tag_delete_requested.connect(self._on_delete_tag)
        self._sidebar.stash_apply_requested.connect(self._on_stash_apply)
        self._sidebar.stash_pop_requested.connect(self._on_stash_pop)
        self._sidebar.stash_drop_requested.connect(self._on_stash_drop)
        self._sidebar.stash_selected.connect(self._on_stash_selected)
        self._sidebar.submodule_update_requested.connect(
            self._on_submodule_update
        )
        self._sidebar.branch_compare_requested.connect(
            self._on_branch_compare_with_current
        )
        self._sidebar.pull_requests_clicked.connect(self._on_show_pull_requests)
        self._sidebar.delete_stale_branches_requested.connect(
            self._on_delete_stale_branches
        )
        self._sidebar.show_branch_in_history.connect(
            self._on_show_branch_in_history
        )
        self._sidebar.tag_export_zip_requested.connect(
            self._on_tag_export_zip
        )
        self._sidebar.branch_rename_requested.connect(
            self._on_rename_branch
        )
        self._sidebar.branch_merge_drag_requested.connect(
            self._on_merge_branch_drag
        )
        self._sidebar.remote_add_requested.connect(self._on_add_remote)
        self._sidebar.remote_edit_requested.connect(self._on_edit_remote)
        self._sidebar.remote_remove_requested.connect(self._on_remove_remote)
        self._sidebar.remote_branch_delete_requested.connect(
            self._on_delete_remote_branch
        )
        self._sidebar.remote_prune_requested.connect(self._on_prune_remote)
        self._sidebar.branch_set_upstream_requested.connect(
            self._on_set_branch_upstream
        )
        self._sidebar.tag_push_requested.connect(self._on_push_tag)
        self._sidebar.remote_branch_checkout_requested.connect(
            self._on_checkout_remote_branch
        )
        self._sidebar.stash_branch_requested.connect(self._on_stash_branch)
        # TP16 signals
        if hasattr(self._sidebar, "worktree_open_requested"):
            self._sidebar.worktree_open_requested.connect(self._on_worktree_open)
        if hasattr(self._sidebar, "worktree_remove_requested"):
            self._sidebar.worktree_remove_requested.connect(
                self._on_worktree_remove
            )
        if hasattr(self._sidebar, "submodule_deinit_requested"):
            self._sidebar.submodule_deinit_requested.connect(
                self._on_submodule_deinit
            )
        if hasattr(self._sidebar, "submodule_recursive_update_requested"):
            self._sidebar.submodule_recursive_update_requested.connect(
                self._on_submodule_recursive_update
            )

        # Center: Working copy + commit panel in a vertical splitter
        center_widget = QWidget()
        center_layout = QVBoxLayout(center_widget)
        center_layout.setContentsMargins(0, 0, 0, 0)

        # Detached HEAD banner
        self._detached_banner = QFrame()
        self._detached_banner.setStyleSheet(
            "QFrame { background-color: #fff3cd; border: 1px solid #ffc107; "
            "border-radius: 4px; padding: 4px 8px; }"
        )
        banner_layout = QHBoxLayout(self._detached_banner)
        banner_layout.setContentsMargins(8, 4, 8, 4)
        warn_label = QLabel("\u26a0")
        warn_label.setStyleSheet("font-size: 16px;")
        banner_layout.addWidget(warn_label)
        self._detached_banner_label = QLabel("HEAD is detached.")
        self._detached_banner_label.setStyleSheet("color: #856404;")
        banner_layout.addWidget(self._detached_banner_label, stretch=1)
        create_branch_btn = QPushButton("Create Branch")
        create_branch_btn.setFixedHeight(24)
        create_branch_btn.clicked.connect(self._on_detached_create_branch)
        banner_layout.addWidget(create_branch_btn)
        self._detached_banner.hide()
        center_layout.addWidget(self._detached_banner)

        # Merge conflict banner
        self._conflict_banner = QFrame()
        self._conflict_banner.setObjectName("conflictBanner")
        conflict_banner_layout = QHBoxLayout(self._conflict_banner)
        conflict_banner_layout.setContentsMargins(8, 4, 8, 4)
        conflict_warn = QLabel("\u26a0")
        conflict_warn.setObjectName("conflictBannerIcon")
        conflict_banner_layout.addWidget(conflict_warn)
        self._conflict_banner_label = QLabel("Merge conflicts need resolution.")
        self._conflict_banner_label.setObjectName("conflictBannerLabel")
        conflict_banner_layout.addWidget(self._conflict_banner_label, stretch=1)
        self._conflict_banner_btn = QPushButton("Open Conflict Wizard")
        self._conflict_banner_btn.setFixedHeight(24)
        self._conflict_banner_btn.clicked.connect(
            lambda: self._open_conflict_wizard(True)
        )
        conflict_banner_layout.addWidget(self._conflict_banner_btn)
        self._conflict_banner.hide()
        center_layout.addWidget(self._conflict_banner)

        self._center_stack = QStackedWidget()

        # Working copy view (page 0)
        self._working_copy = WorkingCopyView()
        self._working_copy.file_selected.connect(self._on_file_selected)
        self._working_copy.stage_file_requested.connect(self._on_stage_file)
        self._working_copy.unstage_file_requested.connect(self._on_unstage_file)
        self._working_copy.stage_files_requested.connect(self._on_stage_files)
        self._working_copy.unstage_files_requested.connect(
            self._on_unstage_files
        )
        self._working_copy.stage_all_requested.connect(self._on_stage_all)
        self._working_copy.unstage_all_requested.connect(self._on_unstage_all)
        self._working_copy.discard_file_requested.connect(self._on_discard_file)
        self._working_copy.gitignore_requested.connect(self._on_add_to_gitignore)
        self._working_copy.blame_requested.connect(self._show_blame)
        self._working_copy.file_history_requested.connect(self._on_file_history)
        self._working_copy.reveal_in_history_requested.connect(
            self._on_reveal_in_history
        )
        self._center_stack.addWidget(self._working_copy)

        # History view (page 1)
        self._history_view = HistoryView()
        self._history_view.commit_selected.connect(self._on_commit_selected)
        self._history_view.cherry_pick_requested.connect(self._on_cherry_pick)
        self._history_view.export_patch_requested.connect(self._on_export_patch)
        self._history_view.browse_commit_requested.connect(
            self._on_browse_commit_files
        )
        self._history_view.checkout_file_requested.connect(
            self._on_checkout_file_from_commit
        )
        self._history_view.export_zip_requested.connect(self._on_export_zip)
        self._history_view.revert_requested.connect(self._on_revert_commit)
        self._history_view.reset_requested.connect(self._on_reset_to_commit)
        self._history_view.compare_commits_requested.connect(
            self._on_compare_commits
        )
        self._history_view.pickaxe_requested.connect(self._on_pickaxe_search)
        self._history_view.filter_cleared.connect(self._on_history_filter_cleared)
        self._history_view.create_branch_requested.connect(
            self._on_create_branch_at_commit
        )
        self._history_view.create_tag_requested.connect(
            self._on_create_tag_at_commit
        )
        self._history_view.load_more_requested.connect(self._load_more_history)
        self._center_stack.addWidget(self._history_view)

        # Conflict view (page 2)
        self._conflict_view = ConflictView()
        self._conflict_view.conflict_resolved.connect(self._on_conflict_resolved)
        self._conflict_view.merge_aborted.connect(self._on_merge_abort)
        self._conflict_view.merge_completed.connect(self._on_merge_complete)
        self._conflict_view.external_merge_requested.connect(
            self._on_external_merge
        )
        self._conflict_view.resolve_all_ours_requested.connect(
            self._on_resolve_all_ours
        )
        self._conflict_view.resolve_all_theirs_requested.connect(
            self._on_resolve_all_theirs
        )
        self._center_stack.addWidget(self._conflict_view)

        # Reflog view (page 3)
        self._reflog_view = ReflogView()
        self._reflog_view.undo_requested.connect(self._on_undo_to)
        self._center_stack.addWidget(self._reflog_view)

        # Rebase view (page 4)
        self._rebase_view = RebaseView()
        self._rebase_view.rebase_requested.connect(self._on_execute_rebase)
        self._rebase_view.rebase_cancelled.connect(self._on_cancel_rebase)
        self._center_stack.addWidget(self._rebase_view)

        # Welcome view (page 5) — shown when no repo is open
        self._welcome_view = WelcomeView()
        self._welcome_view.repo_selected.connect(self.open_repository)
        self._welcome_view.open_requested.connect(self._on_open_repository)
        self._welcome_view.clone_requested.connect(self._on_clone_repository)
        self._center_stack.addWidget(self._welcome_view)

        # Branch comparison view (page 6)
        self._branch_compare_view = BranchComparisonView()
        self._branch_compare_view.compare_requested.connect(
            self._on_branch_compare
        )
        self._branch_compare_view.commit_selected.connect(
            self._on_commit_selected
        )
        self._center_stack.addWidget(self._branch_compare_view)

        # Pull request list view (page 7)
        self._pr_view = PullRequestView()
        self._pr_view.pr_selected.connect(self._on_pr_selected)
        self._pr_view.create_pr_requested.connect(self._on_create_pr)
        self._pr_view.refresh_requested.connect(self._on_refresh_prs)
        self._pr_view.merge_requested.connect(self._on_pr_merge_requested)
        self._pr_view.close_requested.connect(self._on_pr_close_requested)
        self._pr_view.reopen_requested.connect(self._on_pr_reopen_requested)
        self._pr_view.comment_requested.connect(self._on_pr_comment_requested)
        self._pr_view.review_requested.connect(self._on_pr_review_requested)
        self._pr_view.open_in_browser_requested.connect(self._on_open_pr_url)
        self._pr_view.reload_detail_requested.connect(self._load_pr_details)
        self._pr_view.setup_github_requested.connect(self._on_setup_github_for_prs)
        self._center_stack.addWidget(self._pr_view)
        self._selected_pr_number: int | None = None
        self._pr_select_after_load: int | None = None
        self._history_loading_more = False

        # Revision browser view (page 8)
        self._revision_browser = RevisionBrowserView()
        self._center_stack.addWidget(self._revision_browser)

        # Grep panel (page 9)
        from gitmgr.views.grep_panel import GrepPanel
        self._grep_panel = GrepPanel()
        self._grep_panel.search_requested.connect(self._on_grep_search)
        self._grep_panel.result_selected.connect(self._on_grep_result_selected)
        self._center_stack.addWidget(self._grep_panel)

        center_layout.addWidget(self._center_stack, stretch=1)

        self._commit_panel = CommitPanel()
        self._commit_panel.commit_requested.connect(self._on_commit)
        self._commit_panel.amend_toggled.connect(self._on_amend_toggled)
        self._working_copy.attach_commit_panel(self._commit_panel)

        center_widget.setMinimumWidth(CENTER_PANEL_MIN_WIDTH)

        # Right: Stacked widget (diff viewer / commit detail)
        self._right_stack = QStackedWidget()
        self._right_stack.setMinimumWidth(RIGHT_PANEL_MIN_WIDTH)

        self._diff_viewer = DiffViewer()
        self._diff_viewer.stage_hunk_requested.connect(self._on_stage_hunk)
        self._diff_viewer.unstage_hunk_requested.connect(self._on_unstage_hunk)
        self._diff_viewer.discard_hunk_requested.connect(self._on_discard_hunk)
        self._diff_viewer.discard_lines_requested.connect(self._on_discard_lines)
        self._diff_viewer.stage_lines_requested.connect(self._on_stage_lines)
        self._diff_viewer.unstage_lines_requested.connect(self._on_unstage_lines)
        self._diff_viewer.stage_selected_hunks_requested.connect(self._on_stage_selected_hunks)
        self._diff_viewer.unstage_selected_hunks_requested.connect(self._on_unstage_selected_hunks)
        self._diff_viewer.discard_selected_hunks_requested.connect(self._on_discard_selected_hunks)
        self._diff_viewer.external_diff_requested.connect(self._on_external_diff)
        self._diff_viewer.whitespace_toggled.connect(self._on_diff_whitespace_toggled)
        self._diff_viewer.context_lines_changed.connect(self._on_diff_context_changed)
        self._diff_viewer.word_wrap_toggled.connect(self._on_diff_word_wrap_toggled)
        self._diff_viewer.split_mode_changed.connect(self._on_diff_split_mode_changed)
        # Restore persisted diff options
        self._diff_viewer.set_whitespace_ignore(self._diff_ignore_ws)
        self._diff_viewer.set_context_lines(self._diff_context_lines)
        self._diff_viewer.set_word_wrap(self._settings_mgr.diff_word_wrap)
        self._diff_viewer.set_split_mode(
            self._settings_mgr.diff_mode == "side_by_side"
        )
        self._right_stack.addWidget(self._diff_viewer)  # page 0

        self._commit_detail = CommitDetailView()
        self._commit_detail.parent_clicked.connect(self._on_parent_commit_clicked)
        self._commit_detail.diff_viewer.external_diff_requested.connect(
            self._on_commit_external_diff
        )
        self._right_stack.addWidget(self._commit_detail)  # page 1

        self._blame_view = BlameView()
        self._blame_view.commit_reveal_requested.connect(
            self._on_blame_reveal_commit
        )
        self._right_stack.addWidget(self._blame_view)  # page 2

        self._image_diff_view = ImageDiffView()
        self._right_stack.addWidget(self._image_diff_view)  # page 3

        self._main_splitter.addWidget(self._sidebar)
        self._main_splitter.addWidget(center_widget)
        self._main_splitter.addWidget(self._right_stack)

        self._main_splitter.setHandleWidth(SPLITTER_HANDLE_WIDTH)
        self._main_splitter.setStretchFactor(0, 0)
        self._main_splitter.setStretchFactor(1, 5)
        self._main_splitter.setStretchFactor(2, 4)
        self._main_splitter.setCollapsible(0, False)
        self._main_splitter.setCollapsible(1, False)
        self._main_splitter.setCollapsible(2, True)

        # Width to restore when the right panel reappears; None until the
        # user has seen it at a real size (pre-show sizes are placeholders).
        self._saved_right_width: int | None = None
        self._main_splitter.setSizes([
            SIDEBAR_DEFAULT_WIDTH,
            480,
            RIGHT_PANEL_DEFAULT_WIDTH,
        ])

        # Tab bar above the splitter
        self._tab_bar = QTabBar()
        self._tab_bar.setObjectName("repoTabBar")
        self._tab_bar.setTabsClosable(True)
        self._tab_bar.setMovable(True)
        self._tab_bar.setExpanding(False)
        self._tab_bar.currentChanged.connect(self._on_tab_switched)
        self._tab_bar.tabCloseRequested.connect(self._on_tab_close_requested)
        self._tab_bar.hide()  # Hidden until a repo is opened

        # "+" button for opening new repos
        add_tab_btn = QToolButton()
        add_tab_btn.setText("+")
        add_tab_btn.setToolTip("Open Repository...")
        add_tab_btn.setAutoRaise(True)
        add_tab_btn.setFixedSize(24, 24)
        add_tab_btn.clicked.connect(self._on_open_repository)
        self._add_tab_btn = add_tab_btn

        # Root layout: tab bar + splitter
        root_widget = QWidget()
        root_layout = QVBoxLayout(root_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        tab_row = QHBoxLayout()
        tab_row.setContentsMargins(0, 0, 0, 0)
        tab_row.setSpacing(0)
        tab_row.addWidget(self._tab_bar)
        tab_row.addWidget(self._add_tab_btn)
        root_layout.addLayout(tab_row)
        root_layout.addWidget(self._main_splitter)
        self.setCentralWidget(root_widget)
        self._apply_layout_for_center_page(self._center_stack.currentIndex())

    def _pages_with_right_panel(self) -> set[int]:
        """Center pages that use the right-hand diff/detail column."""
        return {
            self._center_stack.indexOf(self._working_copy),
            self._center_stack.indexOf(self._history_view),
        }

    def _apply_layout_for_center_page(self, page_index: int):
        """Rebalance columns so each view gets appropriate space."""
        show_right = page_index in self._pages_with_right_panel()
        if page_index == self._center_stack.indexOf(self._history_view):
            self._diff_viewer.set_placeholder("Select a commit to see its details")
        else:
            self._diff_viewer.set_placeholder("Select a file to see its changes")
        main_sizes = self._main_splitter.sizes()
        if len(main_sizes) < 3:
            main_sizes = [
                SIDEBAR_DEFAULT_WIDTH,
                480,
                self._saved_right_width or RIGHT_PANEL_DEFAULT_WIDTH,
            ]

        sidebar_w = max(main_sizes[0], SIDEBAR_MIN_WIDTH)
        center_w = main_sizes[1]
        right_w = main_sizes[2]

        if show_right:
            self._right_stack.show()
            if right_w <= 0:
                if self._saved_right_width is None:
                    # First appearance: split the space instead of a sliver.
                    right_w = max(RIGHT_PANEL_DEFAULT_WIDTH, int(center_w * 0.45))
                else:
                    right_w = max(self._saved_right_width, RIGHT_PANEL_MIN_WIDTH)
                center_w = max(CENTER_PANEL_MIN_WIDTH, center_w - right_w)
            self._main_splitter.setSizes([sidebar_w, center_w, right_w])
            return

        if right_w > 0 and self.isVisible():
            self._saved_right_width = right_w
        self._right_stack.hide()
        self._main_splitter.setSizes([
            sidebar_w,
            max(CENTER_PANEL_MIN_WIDTH, center_w + right_w),
            0,
        ])

    def _setup_menus(self):
        """Create the menu bar."""
        menubar = self.menuBar()
        # Draw the menu bar inside the window except on macOS. On Linux,
        # Qt hands menus to any global-menu service that is registered
        # (e.g. GNOME's Fildem extension); under Wayland those often show
        # nothing, leaving the app with no menus and menu shortcuts that
        # may not fire.
        menubar.setNativeMenuBar(sys.platform == "darwin")

        # File menu
        file_menu = menubar.addMenu("&File")

        open_action = QAction("&Open Repository...", self)
        open_action.setShortcut(QKeySequence("Ctrl+O"))
        open_action.triggered.connect(self._on_open_repository)
        file_menu.addAction(open_action)

        clone_action = QAction("&Clone Repository...", self)
        clone_action.setShortcut(QKeySequence("Ctrl+Shift+O"))
        clone_action.triggered.connect(self._on_clone_repository)
        file_menu.addAction(clone_action)

        bookmark_action = QAction("&Bookmark Current Repository", self)
        bookmark_action.triggered.connect(self._on_bookmark_current_repo)
        file_menu.addAction(bookmark_action)

        self._recent_menu = file_menu.addMenu("Recent Repositories")
        self._update_recent_repos_menu()

        file_menu.addSeparator()

        new_window_action = QAction("&New Window", self)
        new_window_action.setShortcut(QKeySequence("Ctrl+Shift+N"))
        new_window_action.triggered.connect(self._on_new_window)
        file_menu.addAction(new_window_action)

        file_menu.addSeparator()

        quit_action = QAction("&Quit", self)
        quit_action.setShortcut(QKeySequence("Ctrl+Q"))
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        # Repository menu
        repo_menu = menubar.addMenu("&Repository")

        self._refresh_action = QAction("&Refresh", self)
        self._refresh_action.setShortcut(QKeySequence("F5"))
        self._refresh_action.setEnabled(False)
        self._refresh_action.triggered.connect(self._refresh_status)
        repo_menu.addAction(self._refresh_action)

        search_action = QAction("&Search Commits...", self)
        search_action.setShortcut(QKeySequence("Ctrl+Shift+F"))
        search_action.setEnabled(False)
        search_action.triggered.connect(self._on_search)
        repo_menu.addAction(search_action)
        self._search_action = search_action

        grep_action = QAction("Search in &Files...", self)
        grep_action.setShortcut(QKeySequence("Ctrl+Shift+G"))
        grep_action.setEnabled(False)
        grep_action.triggered.connect(self._on_show_grep_panel)
        repo_menu.addAction(grep_action)
        self._grep_action = grep_action

        terminal_action = QAction("Open in &Terminal", self)
        terminal_action.setShortcut(QKeySequence("Ctrl+Alt+T"))
        terminal_action.setEnabled(False)
        terminal_action.triggered.connect(self._on_open_terminal)
        repo_menu.addAction(terminal_action)
        self._terminal_action = terminal_action

        repo_menu.addSeparator()

        self._undo_commit_action = QAction("&Undo", self)
        self._undo_commit_action.setShortcut(QKeySequence("Ctrl+Z"))
        self._undo_commit_action.setEnabled(False)
        self._undo_commit_action.triggered.connect(self._on_universal_undo)
        repo_menu.addAction(self._undo_commit_action)

        self._apply_patch_action = QAction("&Apply Patch...", self)
        self._apply_patch_action.setEnabled(False)
        self._apply_patch_action.triggered.connect(self._on_apply_patch)
        repo_menu.addAction(self._apply_patch_action)

        repo_menu.addSeparator()

        self._compare_branches_action = QAction("Compare &Branches...", self)
        self._compare_branches_action.setEnabled(False)
        self._compare_branches_action.triggered.connect(
            self._on_show_branch_compare
        )
        repo_menu.addAction(self._compare_branches_action)

        self._resolve_conflicts_action = QAction("Resolve &Conflicts...", self)
        self._resolve_conflicts_action.setEnabled(False)
        self._resolve_conflicts_action.triggered.connect(
            lambda: self._open_conflict_wizard(True)
        )
        repo_menu.addAction(self._resolve_conflicts_action)

        self._connection_action = QAction("GitHub &Connection...", self)
        self._connection_action.triggered.connect(self._on_setup_github_connection)
        repo_menu.addAction(self._connection_action)

        self._pull_requests_action = QAction("&Pull Requests...", self)
        self._pull_requests_action.setEnabled(False)
        self._pull_requests_action.triggered.connect(self._on_show_pull_requests)
        repo_menu.addAction(self._pull_requests_action)

        self._stats_action = QAction("S&tatistics...", self)
        self._stats_action.setEnabled(False)
        self._stats_action.triggered.connect(self._on_show_statistics)
        repo_menu.addAction(self._stats_action)

        repo_menu.addSeparator()

        # Git Flow submenu
        self._gitflow_menu = repo_menu.addMenu("&Git Flow")
        self._gitflow_menu.setEnabled(False)

        self._gitflow_init_action = QAction("&Initialize Git Flow...", self)
        self._gitflow_init_action.triggered.connect(self._on_gitflow_init)
        self._gitflow_menu.addAction(self._gitflow_init_action)

        self._gitflow_menu.addSeparator()

        self._gitflow_start_feature = QAction("Start &Feature...", self)
        self._gitflow_start_feature.triggered.connect(
            self._on_gitflow_start_feature
        )
        self._gitflow_menu.addAction(self._gitflow_start_feature)

        self._gitflow_finish_feature = QAction("Finish F&eature...", self)
        self._gitflow_finish_feature.triggered.connect(
            self._on_gitflow_finish_feature
        )
        self._gitflow_menu.addAction(self._gitflow_finish_feature)

        self._gitflow_menu.addSeparator()

        self._gitflow_start_release = QAction("Start &Release...", self)
        self._gitflow_start_release.triggered.connect(
            self._on_gitflow_start_release
        )
        self._gitflow_menu.addAction(self._gitflow_start_release)

        self._gitflow_finish_release = QAction("Finish Re&lease...", self)
        self._gitflow_finish_release.triggered.connect(
            self._on_gitflow_finish_release
        )
        self._gitflow_menu.addAction(self._gitflow_finish_release)

        self._gitflow_menu.addSeparator()

        self._gitflow_start_hotfix = QAction("Start &Hotfix...", self)
        self._gitflow_start_hotfix.triggered.connect(
            self._on_gitflow_start_hotfix
        )
        self._gitflow_menu.addAction(self._gitflow_start_hotfix)

        self._gitflow_finish_hotfix = QAction("Finish Ho&tfix...", self)
        self._gitflow_finish_hotfix.triggered.connect(
            self._on_gitflow_finish_hotfix
        )
        self._gitflow_menu.addAction(self._gitflow_finish_hotfix)

        # Branch menu
        branch_menu = menubar.addMenu("&Branch")
        branch_menu.setEnabled(False)
        self._branch_menu = branch_menu

        create_tag_action = QAction("Create &Tag...", self)
        create_tag_action.triggered.connect(self._on_create_tag)
        branch_menu.addAction(create_tag_action)

        branch_menu.addSeparator()

        rebase_action = QAction("&Interactive Rebase...", self)
        rebase_action.triggered.connect(self._on_start_rebase)
        branch_menu.addAction(rebase_action)

        branch_menu.addSeparator()

        self._auto_stash_action = QAction("Auto-Stash on Branch Switch", self)
        self._auto_stash_action.setCheckable(True)
        self._auto_stash_action.setChecked(
            self._settings.value("branch/auto_stash", True, type=bool)
        )
        self._auto_stash_action.toggled.connect(
            lambda checked: self._settings.setValue("branch/auto_stash", checked)
        )
        branch_menu.addAction(self._auto_stash_action)

        # Remote menu
        remote_menu = menubar.addMenu("Re&mote")
        remote_menu.setEnabled(False)
        self._remote_menu = remote_menu

        pref_action = QAction("&Preferences...", self)
        pref_action.setShortcut(QKeySequence("Ctrl+,"))
        pref_action.setMenuRole(QAction.MenuRole.PreferencesRole)
        pref_action.triggered.connect(self._on_preferences)

        # View menu
        view_menu = menubar.addMenu("&View")

        wc_action = QAction("&Working Copy", self)
        wc_action.setShortcut(QKeySequence("Ctrl+1"))
        wc_action.triggered.connect(lambda: self._navigate_to_page(0))
        view_menu.addAction(wc_action)

        history_action = QAction("&History", self)
        history_action.setShortcut(QKeySequence("Ctrl+2"))
        history_action.triggered.connect(lambda: self._navigate_to_page(1))
        view_menu.addAction(history_action)

        conflict_action = QAction("Conflict &Wizard", self)
        conflict_action.setShortcut(QKeySequence("Ctrl+4"))
        conflict_action.triggered.connect(lambda: self._open_conflict_wizard(True))
        view_menu.addAction(conflict_action)

        reflog_action = QAction("&Reflog", self)
        reflog_action.setShortcut(QKeySequence("Ctrl+3"))
        reflog_action.triggered.connect(self._on_show_reflog)
        view_menu.addAction(reflog_action)

        view_menu.addSeparator()

        self._theme_action = QAction("Switch to &Dark Theme", self)
        self._theme_action.triggered.connect(self._on_toggle_theme)
        view_menu.addAction(self._theme_action)

        view_menu.addSeparator()

        palette_action = QAction("Command &Palette...", self)
        palette_action.setShortcut(QKeySequence("Ctrl+Shift+P"))
        palette_action.triggered.connect(self._show_command_palette)
        view_menu.addAction(palette_action)

        # Help menu
        help_menu = menubar.addMenu("&Help")

        git_config_action = QAction("Git &Config...", self)
        git_config_action.triggered.connect(self._on_show_git_config)
        help_menu.addAction(git_config_action)

        help_menu.addAction(pref_action)

        help_menu.addSeparator()

        self._check_updates_action = QAction("Check for &Updates…", self)
        self._check_updates_action.setMenuRole(QAction.MenuRole.ApplicationSpecificRole)
        self._check_updates_action.triggered.connect(self._on_check_for_updates)
        help_menu.addAction(self._check_updates_action)

        about_action = QAction("&About GitMgr", self)
        about_action.triggered.connect(self._on_about)
        help_menu.addAction(about_action)

    def _setup_toolbar(self):
        """Create the main toolbar."""
        toolbar = QToolBar("Main Toolbar")
        toolbar.setObjectName("MainToolbar")
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(20, 20))
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.addToolBar(toolbar)

        logo_btn = QToolButton(self)
        logo_btn.setObjectName("appLogoButton")
        logo_btn.setIcon(app_icon())
        logo_btn.setIconSize(QSize(24, 24))
        logo_btn.setToolTip(APP_DISPLAY_NAME)
        logo_btn.setAutoRaise(True)
        logo_btn.setFixedSize(30, 30)
        logo_btn.clicked.connect(self._on_about)
        toolbar.addWidget(logo_btn)
        toolbar.addSeparator()

        self._back_action = QAction(ui_icon("back"), "Back", self)
        self._back_action.setToolTip("Navigate back (Alt+Left)")
        self._back_action.setShortcut(QKeySequence("Alt+Left"))
        self._back_action.setEnabled(False)
        self._back_action.triggered.connect(self._nav_go_back)
        toolbar.addAction(self._back_action)

        self._forward_action = QAction(ui_icon("forward"), "Forward", self)
        self._forward_action.setToolTip("Navigate forward (Alt+Right)")
        self._forward_action.setShortcut(QKeySequence("Alt+Right"))
        self._forward_action.setEnabled(False)
        self._forward_action.triggered.connect(self._nav_go_forward)
        toolbar.addAction(self._forward_action)
        # History navigation is icon-only to keep it compact.
        for nav_action in (self._back_action, self._forward_action):
            nav_btn = toolbar.widgetForAction(nav_action)
            if nav_btn is not None:
                nav_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)

        toolbar.addSeparator()

        self._commit_action = QAction(ui_icon("commit"), "Commit", self)
        self._commit_action.setToolTip("Create commit from staged changes")
        self._commit_action.setEnabled(False)
        toolbar.addAction(self._commit_action)

        toolbar.addSeparator()

        # Pull button with merge/rebase dropdown
        self._pull_btn = QToolButton(self)
        self._pull_btn.setText("Pull")
        self._pull_btn.setIcon(ui_icon("pull"))
        self._pull_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        # Leave room for the label beside the split-menu arrow.
        self._pull_btn.setMinimumWidth(
            self._pull_btn.fontMetrics().horizontalAdvance("Push") + 40
        )
        self._pull_btn.setToolTip("Pull changes from remote")
        self._pull_btn.setEnabled(False)
        self._pull_btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self._pull_btn.clicked.connect(self._on_pull)
        pull_menu = QMenu(self._pull_btn)
        pull_merge_action = pull_menu.addAction("Pull (Merge)")
        pull_merge_action.triggered.connect(self._on_pull)
        pull_rebase_action = pull_menu.addAction("Pull (Rebase)")
        pull_rebase_action.triggered.connect(self._on_pull_rebase)
        self._pull_btn.setMenu(pull_menu)
        toolbar.addWidget(self._pull_btn)

        # Push button with force-with-lease dropdown
        self._push_btn = QToolButton(self)
        self._push_btn.setText("Push")
        self._push_btn.setIcon(ui_icon("push"))
        self._push_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        # Leave room for the label beside the split-menu arrow.
        self._push_btn.setMinimumWidth(
            self._push_btn.fontMetrics().horizontalAdvance("Push") + 40
        )
        self._push_btn.setToolTip("Push changes to remote")
        self._push_btn.setEnabled(False)
        self._push_btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self._push_btn.clicked.connect(self._on_push)
        push_menu = QMenu(self._push_btn)
        push_normal_action = push_menu.addAction("Push")
        push_normal_action.triggered.connect(self._on_push)
        push_lease_action = push_menu.addAction("Force Push (with lease)")
        push_lease_action.triggered.connect(self._on_force_push_with_lease)
        self._push_btn.setMenu(push_menu)
        toolbar.addWidget(self._push_btn)

        self._fetch_action = QAction(ui_icon("fetch"), "Fetch", self)
        self._fetch_action.setToolTip("Fetch from remote")
        self._fetch_action.setEnabled(False)
        self._fetch_action.triggered.connect(self._on_fetch)
        toolbar.addAction(self._fetch_action)

        self._sync_action = QAction(ui_icon("sync"), "Sync", self)
        self._sync_action.setToolTip("Pull then push (Ctrl+Shift+Y)")
        self._sync_action.setShortcut(QKeySequence("Ctrl+Shift+Y"))
        self._sync_action.setEnabled(False)
        self._sync_action.triggered.connect(self._on_sync)
        toolbar.addAction(self._sync_action)

        toolbar.addSeparator()

        self._branch_action = QAction(ui_icon("branch"), "Branch", self)
        self._branch_action.setToolTip("Create new branch (Ctrl+B)")
        self._branch_action.setShortcut(QKeySequence("Ctrl+B"))
        self._branch_action.setEnabled(False)
        self._branch_action.triggered.connect(self._on_create_branch)
        toolbar.addAction(self._branch_action)

        self._stash_action = QAction(ui_icon("stash"), "Stash", self)
        self._stash_action.setToolTip("Save changes to stash")
        self._stash_action.setEnabled(False)
        self._stash_action.triggered.connect(self._on_stash_save)
        toolbar.addAction(self._stash_action)

    def _setup_statusbar(self):
        """Create the status bar."""
        status = QStatusBar()
        self.setStatusBar(status)

        self._branch_label = QLabel("No repository")
        branch_font = self._branch_label.font()
        branch_font.setBold(True)
        self._branch_label.setFont(branch_font)
        status.addWidget(self._branch_label)

        self._repo_state_label = QLabel("")
        self._repo_state_label.setStyleSheet(
            "background-color: #e67e22; color: white; padding: 2px 8px; "
            "border-radius: 3px; font-weight: bold; font-size: 11px;"
        )
        self._repo_state_label.hide()
        self._repo_state_label.installEventFilter(self)
        status.addWidget(self._repo_state_label)

        self._error_indicator = ErrorIndicator(self)
        status.addPermanentWidget(self._error_indicator)

        self._progress_widget = StatusBarProgress()
        status.addPermanentWidget(self._progress_widget)

        self._push_pull_label = QLabel("")
        status.addPermanentWidget(self._push_pull_label)

        self._sync_label = QLabel("")
        status.addPermanentWidget(self._sync_label)

    def _restore_geometry(self):
        """Restore window geometry and splitter state from settings."""
        geometry = self._settings.value("mainwindow/geometry")
        if geometry:
            self.restoreGeometry(geometry)
        state = self._settings.value("mainwindow/state")
        if state:
            self.restoreState(state)
        splitter_state = self._settings.value("mainwindow/splitter")
        if splitter_state:
            self._main_splitter.restoreState(splitter_state)
        self._apply_layout_for_center_page(self._center_stack.currentIndex())

    def _setup_command_palette(self):
        """Create the command palette and register all commands."""
        self._palette = CommandPalette(parent=self)
        self._palette.register_commands([
            PaletteCommand(
                "Open Repository", "Open a Git repository",
                self._on_open_repository, "Ctrl+O",
                category="File", requires_repo=False,
            ),
            PaletteCommand(
                "Refresh", "Refresh file status",
                self._refresh_status, "F5", category="Repository",
            ),
            PaletteCommand(
                "Search Commits", "Search commit history",
                self._on_search, "Ctrl+Shift+F", category="Repository",
            ),
            PaletteCommand(
                "Show Working Copy", "Switch to working copy view",
                lambda: self._navigate_to_page(0),
                "Ctrl+1", category="View",
            ),
            PaletteCommand(
                "Show History", "Switch to commit history view",
                lambda: self._navigate_to_page(1),
                "Ctrl+2", category="View",
            ),
            PaletteCommand(
                "Open Conflict Wizard", "Resolve merge conflicts step by step",
                lambda: self._open_conflict_wizard(True),
                "Ctrl+4", category="Repository",
            ),
            PaletteCommand(
                "GitHub Connection", "Set up GitHub authentication",
                self._on_setup_github_connection, "",
                category="Repository", requires_repo=False,
            ),
            PaletteCommand(
                "Commit", "Create a commit from staged changes",
                lambda: self._commit_panel.setFocus(), "",
                category="Repository",
            ),
            PaletteCommand(
                "Stage All", "Stage all changes",
                self._on_stage_all, "Ctrl+Shift+A", category="Staging",
            ),
            PaletteCommand(
                "Unstage All", "Unstage all staged changes",
                self._on_unstage_all, "Ctrl+Shift+U", category="Staging",
            ),
            PaletteCommand(
                "Discard All Changes", "Discard all uncommitted changes",
                self._on_discard_all_changes, "Ctrl+Shift+D", category="Staging",
            ),
            PaletteCommand(
                "Fetch", "Fetch from remote",
                self._on_fetch, "", category="Remote",
            ),
            PaletteCommand(
                "Pull", "Pull from remote (merge)",
                self._on_pull, "", category="Remote",
            ),
            PaletteCommand(
                "Pull (Rebase)", "Pull from remote with rebase",
                self._on_pull_rebase, "", category="Remote",
            ),
            PaletteCommand(
                "Push", "Push to remote",
                self._on_push, "", category="Remote",
            ),
            PaletteCommand(
                "Stash Changes", "Save working directory to stash",
                self._on_stash_save, "", category="Stash",
            ),
            PaletteCommand(
                "Create Branch", "Create and checkout a new branch",
                self._on_create_branch, "Ctrl+B", category="Branch",
            ),
            PaletteCommand(
                "Create Tag", "Create a new tag at HEAD",
                self._on_create_tag, "", category="Tags",
            ),
            PaletteCommand(
                "Undo", "Undo the last Git operation",
                self._on_universal_undo, "Ctrl+Z", category="Repository",
            ),
            PaletteCommand(
                "Show Reflog", "View HEAD reflog with undo",
                self._on_show_reflog, "Ctrl+3", category="View",
            ),
            PaletteCommand(
                "Preferences", "Open application preferences",
                self._on_preferences, "Ctrl+,", category="Application",
                requires_repo=False,
            ),
            PaletteCommand(
                "Check for Updates", "Look for a newer GitMgr release",
                self._on_check_for_updates, "", category="Application",
                requires_repo=False,
            ),
            PaletteCommand(
                "Git Config", "Show effective Git configuration",
                self._on_show_git_config, "", category="Application",
                requires_repo=False,
            ),
            PaletteCommand(
                "Toggle Theme", "Switch between light and dark theme",
                self._on_toggle_theme, "", category="View",
                requires_repo=False,
            ),
            PaletteCommand(
                "Compare Branches", "Compare two branches side by side",
                self._on_show_branch_compare, "", category="Repository",
            ),
            PaletteCommand(
                "Git Flow: Initialize", "Initialize Git Flow in this repo",
                self._on_gitflow_init, "", category="Git Flow",
            ),
            PaletteCommand(
                "Git Flow: Start Feature", "Create a new feature branch",
                self._on_gitflow_start_feature, "", category="Git Flow",
            ),
            PaletteCommand(
                "Git Flow: Finish Feature", "Merge feature into develop",
                self._on_gitflow_finish_feature, "", category="Git Flow",
            ),
            PaletteCommand(
                "Git Flow: Start Release", "Create a new release branch",
                self._on_gitflow_start_release, "", category="Git Flow",
            ),
            PaletteCommand(
                "Git Flow: Finish Release", "Merge release into main and develop",
                self._on_gitflow_finish_release, "", category="Git Flow",
            ),
            PaletteCommand(
                "Git Flow: Start Hotfix", "Create a new hotfix branch",
                self._on_gitflow_start_hotfix, "", category="Git Flow",
            ),
            PaletteCommand(
                "Git Flow: Finish Hotfix", "Merge hotfix into main and develop",
                self._on_gitflow_finish_hotfix, "", category="Git Flow",
            ),
            PaletteCommand(
                "Pull Requests", "View and manage pull requests",
                self._on_show_pull_requests, "", category="Repository",
            ),
            PaletteCommand(
                "Create Pull Request", "Create a new pull request",
                self._on_create_pr, "", category="Repository",
            ),
            PaletteCommand(
                "Clone Repository", "Clone a remote Git repository",
                self._on_clone_repository, "Ctrl+Shift+O",
                category="File", requires_repo=False,
            ),
            PaletteCommand(
                "Apply Patch", "Apply a .patch file to working directory",
                self._on_apply_patch, "", category="Repository",
            ),
            PaletteCommand(
                "Bookmark Repository", "Bookmark the current repository",
                self._on_bookmark_current_repo, "", category="File",
            ),
            PaletteCommand(
                "Navigate Back", "Go back in navigation history",
                self._nav_go_back, "Alt+Left", category="View",
            ),
            PaletteCommand(
                "Navigate Forward", "Go forward in navigation history",
                self._nav_go_forward, "Alt+Right", category="View",
            ),
            PaletteCommand(
                "Export as ZIP", "Export current commit as ZIP archive",
                lambda: self._on_export_zip(self._repo.head_oid) if self._repo else None,
                "", category="Repository",
            ),
            PaletteCommand(
                "Sync", "Pull then push to remote",
                self._on_sync, "Ctrl+Shift+Y", category="Remote",
            ),
            PaletteCommand(
                "Statistics", "Show repository statistics",
                self._on_show_statistics, "", category="Repository",
            ),
            PaletteCommand(
                "Open in Editor", "Open selected file in external editor",
                self._on_open_in_editor, "Ctrl+E", category="File",
            ),
        ])

        # Ctrl+Shift+P is bound on the View > Command Palette action; a
        # second QShortcut with the same key would make it ambiguous and
        # Qt would fire neither.
        from PySide6.QtGui import QShortcut

        # Tab shortcuts
        close_tab_shortcut = QShortcut(QKeySequence("Ctrl+W"), self)
        close_tab_shortcut.activated.connect(self._close_current_tab)

        next_tab_shortcut = QShortcut(QKeySequence("Ctrl+Tab"), self)
        next_tab_shortcut.activated.connect(self._next_tab)

        prev_tab_shortcut = QShortcut(QKeySequence("Ctrl+Shift+Tab"), self)
        prev_tab_shortcut.activated.connect(self._prev_tab)

        # Staging shortcuts
        stage_all_shortcut = QShortcut(QKeySequence("Ctrl+Shift+A"), self)
        stage_all_shortcut.activated.connect(self._on_stage_all)

        unstage_all_shortcut = QShortcut(QKeySequence("Ctrl+Shift+U"), self)
        unstage_all_shortcut.activated.connect(self._on_unstage_all)

        discard_all_shortcut = QShortcut(QKeySequence("Ctrl+Shift+D"), self)
        discard_all_shortcut.activated.connect(self._on_discard_all_changes)

        # Open in editor
        editor_shortcut = QShortcut(QKeySequence("Ctrl+E"), self)
        editor_shortcut.activated.connect(self._on_open_in_editor)

    @Slot()
    def _close_current_tab(self):
        """Close the active tab (Ctrl+W)."""
        if self._current_tab_index >= 0:
            self._on_tab_close_requested(self._current_tab_index)

    @Slot()
    def _next_tab(self):
        """Switch to next tab (Ctrl+Tab)."""
        if len(self._tab_states) > 1:
            new_idx = (self._current_tab_index + 1) % len(self._tab_states)
            self._tab_bar.setCurrentIndex(new_idx)

    @Slot()
    def _prev_tab(self):
        """Switch to previous tab (Ctrl+Shift+Tab)."""
        if len(self._tab_states) > 1:
            new_idx = (self._current_tab_index - 1) % len(self._tab_states)
            self._tab_bar.setCurrentIndex(new_idx)

    @Slot()
    def _show_command_palette(self):
        """Show the command palette."""
        self._palette.set_has_repo(self._repo_path is not None)
        self._palette.show_palette()

    def closeEvent(self, event):
        """Save window geometry, splitter state, and open tabs on close."""
        self._settings.setValue("mainwindow/geometry", self.saveGeometry())
        self._settings.setValue("mainwindow/state", self.saveState())
        self._settings.setValue(
            "mainwindow/splitter", self._main_splitter.saveState()
        )
        # Persist open tabs
        self._save_current_tab_state()
        tab_paths = [t["repo_path"] for t in self._tab_states]
        self._settings.setValue("open_tabs", tab_paths)
        self._settings.setValue("active_tab_index", self._current_tab_index)
        # Remove from app-level window tracking
        if self._app:
            self._app.remove_window(self)
        super().closeEvent(event)

    @Slot()
    def _on_new_window(self):
        """Open a new application window."""
        if self._app:
            window = self._app.create_window()
            window.show()
        else:
            # Fallback if no app manager
            window = MainWindow()
            window.show()

    # ── Repository management ────────────────────────────────────────

    @Slot()
    def _on_open_repository(self):
        """Show file dialog to open a repository."""
        start_dir = os.path.expanduser("~")
        if self._repo_path:
            start_dir = os.path.dirname(self._repo_path)

        path = QFileDialog.getExistingDirectory(
            self,
            "Open Git Repository",
            start_dir,
            QFileDialog.Option.ShowDirsOnly,
        )
        if path:
            self.open_repository(path)

    def open_repository(self, path: str):
        """Open a Git repository at the given path (in a new or existing tab)."""
        # Walk up to find .git directory
        check = path
        while check != os.path.dirname(check):
            if os.path.isdir(os.path.join(check, ".git")):
                path = check
                break
            check = os.path.dirname(check)

        git_dir = os.path.join(path, ".git")
        if not os.path.isdir(git_dir):
            QMessageBox.warning(
                self,
                "Not a Repository",
                f"No Git repository found at:\n{path}",
            )
            return

        # Check if this repo already has a tab
        for i, state in enumerate(self._tab_states):
            if state["repo_path"] == path:
                self._tab_bar.setCurrentIndex(i)
                return

        # Save current tab state before opening new one
        self._save_current_tab_state()

        # Create new tab state
        new_state = {
            "repo_path": path,
            "center_page_index": 0,
            "right_page_index": 0,
            "commit_draft": "",
            "nav_back": [],
            "nav_forward": [],
        }
        self._tab_states.append(new_state)

        # Add tab to bar
        repo_name = os.path.basename(path)
        self._switching_tabs = True
        new_index = self._tab_bar.addTab(repo_name)
        self._tab_bar.setTabToolTip(new_index, path)
        self._tab_bar.show()
        self._tab_bar.setCurrentIndex(new_index)
        self._switching_tabs = False

        # Activate the new tab
        self._current_tab_index = new_index
        self._repo_path = path
        self._repo = GitRepository(path)
        self._add_recent_repo(path)
        self._welcome_view.refresh_recents()
        self._update_window_for_repo()
        self._refresh_status()
        self._refresh_history()
        self._refresh_sidebar()
        self._update_sync_indicators()
        self._update_conflict_banner()
        self._configure_auto_fetch_timer()

        # Set commit panel context
        branch = self._repo.head_branch_name or ""
        self._commit_panel.set_branch_name(branch)
        try:
            name, _ = self._repo.get_user_config()
            self._commit_panel.set_author_name(name)
        except Exception:
            pass

        logger.info("Opened repository in tab {}: {}", new_index, path)

    # ── Tab management ────────────────────────────────────────────────

    def _save_current_tab_state(self):
        """Snapshot current UI state into the active tab state dict."""
        if (
            self._current_tab_index < 0
            or self._current_tab_index >= len(self._tab_states)
        ):
            return
        state = self._tab_states[self._current_tab_index]
        state["center_page_index"] = self._center_stack.currentIndex()
        state["right_page_index"] = self._right_stack.currentIndex()
        state["commit_draft"] = self._commit_panel.message
        state["nav_back"] = list(self._nav_back)
        state["nav_forward"] = list(self._nav_forward)

    def _restore_tab_state(self, index: int):
        """Load state from self._tab_states[index] into the UI."""
        if index < 0 or index >= len(self._tab_states):
            return
        state = self._tab_states[index]
        self._current_tab_index = index
        self._repo_path = state["repo_path"]
        self._repo = GitRepository(state["repo_path"])
        self._update_window_for_repo()
        self._refresh_status()
        self._refresh_history()
        self._refresh_sidebar()
        self._update_sync_indicators()
        self._update_conflict_banner()
        self._center_stack.setCurrentIndex(state["center_page_index"])
        self._right_stack.setCurrentIndex(state["right_page_index"])
        self._commit_panel.set_message_draft(state["commit_draft"])
        self._apply_layout_for_center_page(state["center_page_index"])
        self._nav_back = list(state.get("nav_back", []))
        self._nav_forward = list(state.get("nav_forward", []))
        self._update_nav_actions()
        self._configure_auto_fetch_timer()

    @Slot(int)
    def _on_tab_switched(self, index: int):
        """Handle tab bar selection change."""
        if self._switching_tabs or index < 0:
            return
        if index == self._current_tab_index:
            return
        self._save_current_tab_state()
        self._restore_tab_state(index)

    @Slot(int)
    def _on_tab_close_requested(self, index: int):
        """Close a repository tab."""
        if index < 0 or index >= len(self._tab_states):
            return

        self._switching_tabs = True

        if len(self._tab_states) == 1:
            # Closing last tab — show welcome screen
            self._tab_states.clear()
            self._tab_bar.removeTab(0)
            self._tab_bar.hide()
            self._current_tab_index = -1
            self._repo_path = None
            self._repo = None
            self._center_stack.setCurrentWidget(self._welcome_view)
            self._apply_layout_for_center_page(
                self._center_stack.indexOf(self._welcome_view)
            )
            self._auto_fetch_timer.stop()
            self.setWindowTitle(APP_DISPLAY_NAME)
            self._commit_panel.clear_message()
            self._diff_viewer.clear()
            self._switching_tabs = False
            return

        # Remove the tab state
        self._tab_states.pop(index)
        self._tab_bar.removeTab(index)

        # Determine which tab to switch to
        new_index = min(index, len(self._tab_states) - 1)
        self._tab_bar.setCurrentIndex(new_index)
        self._switching_tabs = False

        # Restore the new current tab
        self._restore_tab_state(new_index)

    def _restore_tabs(self):
        """Restore tabs from previous session."""
        tab_paths = self._settings.value("open_tabs", []) or []
        active = self._settings.value("active_tab_index", 0)
        if not tab_paths:
            return

        valid_paths = [p for p in tab_paths if os.path.isdir(
            os.path.join(p, ".git")
        )]
        if not valid_paths:
            return

        for path in valid_paths:
            self.open_repository(path)

        # Restore active tab
        try:
            active_idx = int(active)
        except (TypeError, ValueError):
            active_idx = 0
        if 0 <= active_idx < len(self._tab_states):
            self._tab_bar.setCurrentIndex(active_idx)

    def _update_window_for_repo(self):
        """Update the UI after opening a repository."""
        if not self._repo_path or not self._repo:
            return

        repo_name = os.path.basename(self._repo_path)
        self.setWindowTitle(f"{repo_name} - {APP_DISPLAY_NAME}")

        branch = self._repo.head_branch_name or "(detached)"
        self._branch_label.setText(f"  {branch}  |  {repo_name}")

        # Enable toolbar actions
        self._commit_action.setEnabled(True)
        self._pull_btn.setEnabled(True)
        self._push_btn.setEnabled(True)
        self._fetch_action.setEnabled(True)
        self._sync_action.setEnabled(True)
        self._branch_action.setEnabled(True)
        self._stash_action.setEnabled(True)
        self._refresh_action.setEnabled(True)
        self._search_action.setEnabled(True)
        self._grep_action.setEnabled(True)
        self._terminal_action.setEnabled(True)
        self._undo_commit_action.setEnabled(True)
        self._update_undo_action()
        self._compare_branches_action.setEnabled(True)
        self._apply_patch_action.setEnabled(True)
        self._pull_requests_action.setEnabled(True)
        self._stats_action.setEnabled(True)
        self._gitflow_menu.setEnabled(True)
        self._branch_menu.setEnabled(True)
        self._remote_menu.setEnabled(True)

        # Show working copy view
        self._center_stack.setCurrentIndex(0)
        self._apply_layout_for_center_page(0)

        # Check for detached HEAD
        self._check_detached_head()

        # Update repository state badge (merge, rebase, etc.)
        self._update_repo_state_badge()

        # Set web repo info for "Open on GitHub" context menus
        web_info = self._get_web_repo_info()
        self._history_view.set_web_repo_info(web_info)
        self._sidebar.set_web_repo_info(web_info)

        # Auto-cleanup old snapshots
        days = self._settings_mgr.snapshot_auto_cleanup_days
        if days > 0:
            try:
                from gitmgr.core.snapshot_ops import SnapshotEngine
                snap_engine = SnapshotEngine(pygit2.Repository(self._repo_path))
                deleted = snap_engine.cleanup_old_snapshots(days)
                if deleted:
                    logger.info("Auto-cleaned {} old snapshots", deleted)
            except Exception:
                pass  # non-critical

    # ── Status refresh ───────────────────────────────────────────────

    @Slot()
    def _refresh_status(self):
        """Refresh file status from the repository."""
        if not self._repo_path:
            return

        from PySide6.QtCore import QThreadPool

        worker = StatusWorker(self._repo_path)
        worker.signals.finished.connect(self._on_status_loaded)
        worker.signals.error.connect(self._on_worker_error)
        QThreadPool.globalInstance().start(worker)

    @Slot(object)
    def _on_status_loaded(self, result: dict):
        """Handle status refresh completion."""
        staged = result["staged"]
        unstaged = result["unstaged"]
        self._working_copy.refresh(unstaged, staged)

        total = len(staged) + len(unstaged)
        if total:
            self._sync_label.setText(f"{total} change(s)")
        else:
            self._sync_label.setText("Clean")

        # Update repo state badge (merge/rebase may have completed)
        self._update_repo_state_badge()
        self._update_conflict_banner()

    def _open_conflict_wizard(self, navigate: bool = True) -> bool:
        """Load unresolved conflicts into the wizard and optionally show it."""
        if not self._repo_path:
            return False
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = MergeEngine(repo)
            conflict_data = engine.get_conflicts()
            if not conflict_data:
                if navigate:
                    QMessageBox.information(
                        self,
                        "No Conflicts",
                        "There are no unresolved merge conflicts.",
                    )
                return False
            self._conflict_view.set_conflicts(conflict_data)
            if navigate:
                self._navigate_to_page(2)
            return True
        except Exception as exc:
            logger.error("Failed to open conflict wizard: {}", exc)
            if navigate:
                QMessageBox.warning(
                    self,
                    "Conflict Wizard",
                    f"Could not load conflicts:\n{exc}",
                )
            return False

    def _update_conflict_banner(self):
        """Show a banner when the repo has unresolved merge conflicts."""
        if not hasattr(self, "_conflict_banner") or not self._repo_path:
            if hasattr(self, "_conflict_banner"):
                self._conflict_banner.hide()
            if hasattr(self, "_resolve_conflicts_action"):
                self._resolve_conflicts_action.setEnabled(False)
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = MergeEngine(repo)
            conflicts = engine.get_conflicts()
            count = len(conflicts)
            if count > 0:
                noun = "conflict" if count == 1 else "conflicts"
                self._conflict_banner_label.setText(
                    f"{count} merge {noun} need resolution."
                )
                self._conflict_banner.show()
                self._resolve_conflicts_action.setEnabled(True)
            else:
                self._conflict_banner.hide()
                self._resolve_conflicts_action.setEnabled(False)
        except Exception as exc:
            logger.debug("Conflict banner update skipped: {}", exc)
            self._conflict_banner.hide()
            self._resolve_conflicts_action.setEnabled(False)

    # ── File selection and diff ──────────────────────────────────────

    @Slot(object)
    def _on_file_selected(self, entry: FileEntry):
        """Show diff for the selected file."""
        if not self._repo_path:
            return

        # Track current diff state for refresh
        self._current_diff_file = entry.path
        self._current_diff_source = "staged" if entry.is_staged else "unstaged"

        from PySide6.QtCore import QThreadPool

        worker = DiffWorker(
            self._repo_path, entry.path, is_staged=entry.is_staged,
            ignore_whitespace=self._diff_ignore_ws,
            context_lines=self._diff_context_lines,
        )
        worker.signals.finished.connect(self._on_diff_loaded)
        worker.signals.error.connect(self._on_worker_error)
        QThreadPool.globalInstance().start(worker)

    @Slot(object)
    def _on_diff_loaded(self, result: dict):
        """Handle diff computation completion."""
        diff = result["diff"]
        is_staged = result["is_staged"]

        if diff and diff.is_binary:
            file_path = diff.new_path or diff.old_path or ""
            if is_image_path(file_path) and self._repo_path:
                self._show_image_diff(file_path, is_staged)
                return

        self._right_stack.setCurrentIndex(0)  # Show diff viewer
        # Working-copy diffs are editable; a previous commit comparison may
        # have left the shared viewer read-only.
        self._diff_viewer.set_read_only(False)
        self._compare_oids = None
        if diff:
            self._diff_viewer.display_diff(diff, is_staged=is_staged)
        else:
            self._diff_viewer.clear()

    # ── History ──────────────────────────────────────────────────────

    def _refresh_history(self):
        """Load the first page of commit history in background."""
        if not self._repo_path:
            return

        from PySide6.QtCore import QThreadPool

        self._history_loading_more = False
        worker = LogWorker(self._repo_path)
        worker.signals.finished.connect(self._on_history_loaded)
        worker.signals.error.connect(self._on_history_load_error)
        QThreadPool.globalInstance().start(worker)

    def _load_more_history(self):
        """Load the next page of commit history when the user scrolls down."""
        if not self._repo_path or self._history_loading_more:
            return

        commits = self._history_view.model.commits()
        if not commits or not self._history_view.model.canFetchMore():
            return

        from PySide6.QtCore import QThreadPool

        self._history_loading_more = True
        worker = LogWorker(self._repo_path, after_oid=commits[-1].oid)
        worker.signals.finished.connect(self._on_history_more_loaded)
        worker.signals.error.connect(self._on_history_load_error)
        QThreadPool.globalInstance().start(worker)

    @Slot(object)
    def _on_history_loaded(self, result: dict):
        """Handle the initial history page."""
        self._history_loading_more = False
        commits = result["commits"]
        has_more = result["has_more"]
        ref_map = result.get("ref_map")
        self._history_view.set_commits(commits, has_more, ref_map=ref_map)

    @Slot(object)
    def _on_history_more_loaded(self, result: dict):
        """Handle an appended history page."""
        self._history_loading_more = False
        self._history_view.append_commits(
            result["commits"],
            result["has_more"],
            ref_map=result.get("ref_map"),
        )

    @Slot(str, str)
    def _on_history_load_error(self, message: str, traceback: str):
        """Handle history pagination errors."""
        self._history_loading_more = False
        self._history_view.reset_loading_state()
        self._on_worker_error(message, traceback)

    @Slot(object)
    def _commit_cache_key(self, oid: str) -> tuple:
        return (self._repo_path, oid, self._diff_ignore_ws, self._diff_context_lines)

    def _on_commit_selected(self, commit: CommitInfo):
        """Show commit detail with file diffs in right panel."""
        if self._right_stack.currentIndex() == 1 and (
            self._pending_commit_oid == commit.oid
            or (self._pending_commit_oid is None
                and self._commit_detail.current_oid == commit.oid)
        ):
            return  # Already showing or loading it
        self._right_stack.setCurrentIndex(1)  # Show commit detail

        if self._commit_diff_worker is not None:
            self._commit_diff_worker.cancel()
            self._commit_diff_worker = None
        self._commit_loading_timer.stop()
        self._pending_commit_oid = None
        self._pending_commit = None

        if not self._repo_path:
            self._commit_detail.display_commit(commit, file_diffs=None)
            return

        key = self._commit_cache_key(commit.oid)
        cached = self._commit_diff_cache.get(key)
        if cached is not None:
            self._commit_diff_cache.move_to_end(key)
            self._commit_detail.display_commit(commit, file_diffs=cached)
            return

        # The previous commit stays on screen until this one's diff is ready,
        # then the whole panel switches at once. If the diff is slow, the
        # header and a loading notice appear after a short delay.
        self._pending_commit_oid = commit.oid
        self._pending_commit = commit
        self._commit_loading_timer.start()

        from PySide6.QtCore import QThreadPool

        worker = CommitDiffWorker(
            self._repo_path, commit.oid,
            ignore_whitespace=self._diff_ignore_ws,
            context_lines=self._diff_context_lines,
        )
        worker.signals.finished.connect(self._on_commit_diff_loaded)
        worker.signals.error.connect(
            lambda msg, tb, oid=commit.oid: self._on_commit_diff_error(oid, msg, tb)
        )
        self._commit_diff_worker = worker
        QThreadPool.globalInstance().start(worker)

    def _show_pending_commit_loading(self):
        """The diff is taking a while: show the header and a loading notice."""
        commit = self._pending_commit
        if commit is not None and self._commit_detail.current_oid != commit.oid:
            self._commit_detail.display_commit(commit, loading=True)

    @Slot(object)
    def _on_commit_diff_loaded(self, result: dict):
        """Show a commit's file diffs, unless the user has moved on."""
        oid = result.get("oid")
        if oid != self._pending_commit_oid:
            return  # Stale: another commit was selected meanwhile
        commit = self._pending_commit
        diffs = result.get("diffs")
        self._commit_loading_timer.stop()
        self._pending_commit_oid = None
        self._pending_commit = None
        self._commit_diff_worker = None
        if diffs is not None:
            self._commit_diff_cache[self._commit_cache_key(oid)] = diffs
            while len(self._commit_diff_cache) > COMMIT_DIFF_CACHE_SIZE:
                self._commit_diff_cache.popitem(last=False)
        if self._commit_detail.current_oid == oid or commit is None:
            self._commit_detail.set_file_diffs(diffs)
        else:
            self._commit_detail.display_commit(commit, file_diffs=diffs)

    def _on_commit_diff_error(self, oid: str, message: str, traceback: str):
        """Report a failed commit diff and clear its loading state."""
        if oid != self._pending_commit_oid:
            return
        commit = self._pending_commit
        self._commit_loading_timer.stop()
        self._pending_commit_oid = None
        self._pending_commit = None
        self._commit_diff_worker = None
        if commit is not None and self._commit_detail.current_oid != oid:
            self._commit_detail.display_commit(commit, loading=True)
        if self._commit_detail.current_oid == oid:
            self._commit_detail.show_load_error()
        self._on_worker_error(f"Could not load changes for {oid[:8]}: {message}", traceback)

    @Slot(str)
    def _on_parent_commit_clicked(self, oid: str):
        """Navigate to a parent commit in the history view."""
        self._navigate_to_page(1)  # Show history view
        if not self._history_view.select_commit_by_oid(oid):
            self.statusBar().showMessage(
                "Parent commit not in current history view", 3000
            )

    # ── Sidebar refresh ──────────────────────────────────────────────

    def _refresh_sidebar(self):
        """Refresh sidebar with current repo data."""
        if not self._repo:
            return

        submodules = []
        try:
            from gitmgr.core.submodule_ops import SubmoduleEngine
            engine = SubmoduleEngine(self._repo.pygit2_repo)
            submodules = engine.list_submodules()
        except Exception as exc:
            logger.debug("Submodule listing: {}", exc)

        stale = []
        try:
            from gitmgr.core.branch_ops import BranchEngine
            from gitmgr.utils.settings import SettingsManager
            be = BranchEngine(self._repo.pygit2_repo)
            days = SettingsManager().stale_branch_threshold_days
            head = self._repo.head_branch_name
            stale = be.list_stale_branches(days=days, merged_into=head)
        except Exception as exc:
            logger.debug("Stale branch detection: {}", exc)

        self._sidebar.refresh(
            branches=self._repo.list_branches(),
            tags=self._repo.list_tags(),
            stashes=self._repo.list_stashes(),
            remotes=self._repo.list_remotes(),
            head_branch=self._repo.head_branch_name,
            submodules=submodules,
            stale_branches=stale,
        )

    # ── Branch operations ────────────────────────────────────────────

    @Slot(str)
    def _on_checkout_branch(self, name: str):
        """Checkout a branch with auto-stash support."""
        if not self._repo_path:
            return

        auto_stash = self._settings.value("branch/auto_stash", True, type=bool)

        try:
            from gitmgr.core.branch_ops import BranchEngine
            repo = pygit2.Repository(self._repo_path)
            engine = BranchEngine(repo)
            result = engine.checkout_branch_with_auto_stash(
                name, auto_stash=auto_stash,
            )

            if result["stashed_from"]:
                self._record_auto_stash(
                    result["stashed_from"], result["auto_stash_oid"],
                )
                self.statusBar().showMessage(
                    f"Auto-stashed changes on {result['stashed_from']}, "
                    f"checked out {name}", 5000,
                )
            else:
                self.statusBar().showMessage(f"Checked out: {name}", 3000)

            self._repo = GitRepository(self._repo_path)
            self._refresh_sidebar()
            self._refresh_status()
            self._refresh_history()
            self._update_window_for_repo()

            self._offer_auto_stash_pop(name)

        except Exception as exc:
            logger.error("Checkout failed: {}", exc)
            QMessageBox.warning(self, "Checkout Failed", str(exc))

    # ── Auto-stash helpers ────────────────────────────────────────────

    def _auto_stash_key(self, branch_name: str) -> str:
        """QSettings key for auto-stash tracking."""
        import hashlib
        repo_hash = hashlib.md5(
            self._repo_path.encode()
        ).hexdigest()[:8]
        return f"auto_stash/{repo_hash}/{branch_name}"

    def _record_auto_stash(self, branch_name: str, stash_oid: str):
        self._settings.setValue(
            self._auto_stash_key(branch_name), stash_oid,
        )

    def _get_auto_stash(self, branch_name: str) -> str | None:
        return self._settings.value(
            self._auto_stash_key(branch_name), None,
        )

    def _clear_auto_stash(self, branch_name: str):
        self._settings.remove(self._auto_stash_key(branch_name))

    def _offer_auto_stash_pop(self, branch_name: str):
        """If the target branch has an auto-stash, offer to pop it."""
        stash_oid = self._get_auto_stash(branch_name)
        if not stash_oid:
            return

        stashes = self._repo.list_stashes()
        matching_index = None
        for stash in stashes:
            if stash.oid == stash_oid:
                matching_index = stash.index
                break

        if matching_index is None:
            self._clear_auto_stash(branch_name)
            return

        reply = QMessageBox.question(
            self,
            "Restore Auto-Stashed Changes",
            f"Branch '{branch_name}' has auto-stashed changes.\n"
            "Restore them now?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            try:
                from gitmgr.core.stash_ops import StashEngine
                repo = pygit2.Repository(self._repo_path)
                StashEngine(repo).pop(matching_index)
                self._clear_auto_stash(branch_name)
                self._refresh_status()
                self._refresh_sidebar()
                self.statusBar().showMessage(
                    f"Restored auto-stashed changes on {branch_name}", 5000,
                )
            except Exception as exc:
                logger.error("Auto-stash pop failed: {}", exc)
                QMessageBox.warning(self, "Restore Failed", str(exc))
        else:
            self._clear_auto_stash(branch_name)

    # ── Pull Request integration ────────────────────────────────────

    @Slot()
    def _on_show_pull_requests(self):
        """Switch to the pull requests view and start loading PRs."""
        if not self._repo_path:
            return

        pr_index = self._center_stack.indexOf(self._pr_view)
        self._navigate_to_page(pr_index)

        if not PullRequestEngine.is_gh_available():
            self._pr_view.show_unavailable(
                "GitHub CLI (gh) is not installed.\n\n"
                "Install it from https://cli.github.com/ to use "
                "pull request features.",
                show_setup=True,
            )
            return

        engine = PullRequestEngine(self._repo_path)
        if not engine.is_gh_authenticated():
            self._pr_view.show_unavailable(
                "GitHub CLI (gh) is not authenticated.\n\n"
                "Use the connection assistant to sign in with GitHub.",
                show_setup=True,
            )
            return

        self._load_pull_requests("open")

    def _load_pull_requests(self, state: str, select_number: int | None = None):
        """Start a background worker to load pull requests."""
        from PySide6.QtCore import QThreadPool

        self._pr_select_after_load = select_number
        worker = PullRequestWorker(self._repo_path, state=state)
        worker.signals.finished.connect(self._on_pr_list_loaded)
        worker.signals.error.connect(self._on_pr_list_error)
        QThreadPool.globalInstance().start(worker)
        self.statusBar().showMessage("Loading pull requests...", 5000)

    @Slot(object)
    def _on_pr_list_loaded(self, prs):
        """Handle pull request list results."""
        self._pr_view.refresh(prs, select_number=self._pr_select_after_load)
        self._pr_select_after_load = None
        self.statusBar().showMessage(
            f"Loaded {len(prs)} pull request(s)", 3000,
        )

    @Slot(str, str)
    def _on_pr_list_error(self, msg, tb):
        """Handle pull request list error."""
        self._pr_view.show_unavailable(f"Failed to load PRs:\n{msg}")
        logger.error("PR list error: {}", msg)

    @Slot(str)
    def _on_refresh_prs(self, state: str):
        """Refresh pull requests with the given state filter."""
        if self._repo_path:
            self._load_pull_requests(state)

    @Slot(object)
    def _on_pr_selected(self, pr):
        """Load pull request details in the detail panel."""
        self._selected_pr_number = pr.number
        self._load_pr_details(pr.number)

    def _load_pr_details(self, number: int):
        """Start a background worker to load PR details."""
        from PySide6.QtCore import QThreadPool

        if not self._repo_path:
            return

        self._selected_pr_number = number
        worker = PullRequestDetailWorker(self._repo_path, number)
        worker.signals.finished.connect(self._on_pr_details_loaded)
        worker.signals.error.connect(self._on_pr_details_error)
        QThreadPool.globalInstance().start(worker)
        self.statusBar().showMessage(f"Loading PR #{number}...", 3000)

    @Slot(object)
    def _on_pr_details_loaded(self, details):
        """Handle loaded PR details."""
        if self._selected_pr_number != details.number:
            return
        self._pr_view.show_details(details)
        self.statusBar().showMessage(
            f"Loaded PR #{details.number}", 3000,
        )

    @Slot(str, str)
    def _on_pr_details_error(self, msg, tb):
        """Handle PR detail load error."""
        logger.error("PR detail error: {}", msg)
        self._pr_view.show_detail_error(msg)
        self.statusBar().showMessage(f"Failed to load PR details: {msg}", 5000)

    @Slot(str)
    def _on_open_pr_url(self, url: str):
        """Open a pull request URL in the browser."""
        subprocess_env.open_url(url)

    def _run_pr_action(
        self,
        action: str,
        number: int,
        *,
        merge_method: str = "merge",
        delete_branch: bool = False,
        body: str = "",
        review_event: str = "comment",
        confirm_message: str | None = None,
        success_message: str | None = None,
    ):
        """Run a PR action on a background worker."""
        from PySide6.QtCore import QThreadPool

        if not self._repo_path:
            return
        if confirm_message and not self._confirm_destructive(confirm_message):
            return

        worker = PullRequestActionWorker(
            self._repo_path,
            action,
            number,
            merge_method=merge_method,
            delete_branch=delete_branch,
            body=body,
            review_event=review_event,
        )
        worker.signals.finished.connect(
            lambda _: self._on_pr_action_finished(number, success_message)
        )
        worker.signals.error.connect(self._on_pr_action_error)
        QThreadPool.globalInstance().start(worker)
        self.statusBar().showMessage(f"Running PR action: {action}...", 5000)

    def _on_pr_action_finished(
        self, number: int, success_message: str | None
    ):
        """Refresh PR list and details after an action completes."""
        if success_message:
            self.statusBar().showMessage(success_message, 5000)
        state = self._pr_view.current_state_filter
        self._load_pull_requests(state, select_number=number)
        self._load_pr_details(number)

    @Slot(str, str)
    def _on_pr_action_error(self, msg, tb):
        """Handle PR action error."""
        logger.error("PR action error: {}", msg)
        QMessageBox.warning(self, "Pull Request Action Failed", msg)

    @Slot(int, str, bool)
    def _on_pr_merge_requested(self, number: int, method: str, delete_branch: bool):
        branch_msg = "\nThe head branch will be deleted." if delete_branch else ""
        self._run_pr_action(
            "merge",
            number,
            merge_method=method,
            delete_branch=delete_branch,
            confirm_message=(
                f"Merge pull request #{number} using {method}?{branch_msg}"
            ),
            success_message=f"Merged PR #{number}",
        )

    @Slot(int)
    def _on_pr_close_requested(self, number: int):
        self._run_pr_action(
            "close",
            number,
            confirm_message=f"Close pull request #{number}?",
            success_message=f"Closed PR #{number}",
        )

    @Slot(int)
    def _on_pr_reopen_requested(self, number: int):
        self._run_pr_action(
            "reopen",
            number,
            success_message=f"Reopened PR #{number}",
        )

    @Slot(int, str)
    def _on_pr_comment_requested(self, number: int, body: str):
        if not body.strip():
            QMessageBox.warning(self, "Missing Comment", "Comment text is required.")
            return
        self._run_pr_action(
            "comment",
            number,
            body=body,
            success_message=f"Comment posted on PR #{number}",
        )

    @Slot(int, str, str)
    def _on_pr_review_requested(self, number: int, event: str, body: str):
        label = event.replace("-", " ")
        self._run_pr_action(
            "review",
            number,
            body=body,
            review_event=event,
            success_message=f"Submitted {label} review on PR #{number}",
        )

    @Slot()
    def _on_create_pr(self):
        """Show the create PR dialog and create the PR."""
        if not self._repo_path:
            return

        try:
            repo = pygit2.Repository(self._repo_path)
            branches = list(repo.branches.local)
        except Exception:
            branches = []

        default_base = "main" if "main" in branches else (
            "master" if "master" in branches else ""
        )

        dialog = CreatePRDialog(branches, default_base, parent=self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return

        if not dialog.title:
            QMessageBox.warning(self, "Missing Title", "PR title is required.")
            return

        try:
            engine = PullRequestEngine(self._repo_path)
            pr = engine.create_pull_request(
                title=dialog.title,
                body=dialog.body,
                base=dialog.base_branch or None,
                draft=dialog.is_draft,
            )
            self.statusBar().showMessage(
                f"Created PR #{pr.number}: {pr.title}", 5000,
            )
            # Refresh the list
            self._load_pull_requests("open")
        except Exception as exc:
            logger.error("Failed to create PR: {}", exc)
            QMessageBox.warning(self, "Create PR Failed", str(exc))

    @Slot()
    def _on_create_branch(self):
        """Create and checkout a new branch from HEAD."""
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(
            self, "Create Branch", "Branch name:"
        )
        if not ok or not name.strip():
            return
        name = name.strip()
        try:
            from gitmgr.core.branch_ops import BranchEngine
            repo = pygit2.Repository(self._repo_path)
            engine = BranchEngine(repo)
            engine.create_branch(name)
            engine.checkout_branch(name)
            self._repo = GitRepository(self._repo_path)
            self._refresh_sidebar()
            self._refresh_status()
            self._refresh_history()
            self._update_window_for_repo()
            self.statusBar().showMessage(
                f"Created and checked out branch: {name}", 5000
            )
        except Exception as exc:
            logger.error("Create branch failed: {}", exc)
            QMessageBox.warning(self, "Create Branch Failed", str(exc))

    @Slot(str)
    def _on_delete_branch(self, name: str):
        """Delete a branch after confirmation."""
        if not self._repo_path:
            return
        if not self._confirm_destructive(f"Delete branch '{name}'?"):
            return
        try:
            from gitmgr.core.branch_ops import BranchEngine
            repo = pygit2.Repository(self._repo_path)
            self._record_undo_entry(UndoEngine.record_branch_delete(repo, name))
            engine = BranchEngine(repo)
            engine.delete_branch(name)
            self._refresh_sidebar()
            self.statusBar().showMessage(f"Deleted branch: {name}", 3000)
        except Exception as exc:
            logger.error("Delete branch failed: {}", exc)
            QMessageBox.warning(self, "Delete Failed", str(exc))

    # ── Merge operations ─────────────────────────────────────────────

    @Slot(str)
    def _on_merge_branch(self, name: str):
        """Merge a branch into the current HEAD."""
        if not self._repo_path or self._merge_running:
            return
        repo_path = self._repo_path
        try:
            undo = UndoEngine.record_head(
                pygit2.Repository(repo_path), f"merge: {name}", reset_mode="keep"
            )
        except UndoError as exc:
            logger.debug("Could not record undo point: {}", exc)
            undo = None

        def done(result: dict):
            self._merge_running = False
            if result["result"] != "up_to_date":
                self._record_undo_for(repo_path, undo)
            if self._repo_path != repo_path:
                return  # The user switched tabs; that tab refreshes when shown
            if result["result"] == "conflicts":
                self._open_conflict_wizard(True)
            else:
                self.statusBar().showMessage(
                    f"Merged '{name}' ({result['result']})", 5000
                )
            self._refresh_status()
            self._refresh_history()
            self._refresh_sidebar()

        def failed(message: str, _tb: str):
            self._merge_running = False
            logger.error("Merge failed: {}", message)
            QMessageBox.warning(self, "Merge Failed", message)

        self._merge_running = True
        self.statusBar().showMessage(f"Merging '{name}'...")
        self._run_worker(MergeWorker(repo_path, name), done, failed)

    @Slot(str, bytes)
    def _on_conflict_resolved(self, path: str, content: bytes):
        """Handle resolution of a single conflict."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = MergeEngine(repo)
            engine.resolve_conflict(path, content)
            self._conflict_view.mark_resolved(path)
            self._update_conflict_banner()
            self.statusBar().showMessage(f"Resolved: {path}", 3000)
        except Exception as exc:
            logger.error("Resolve conflict failed: {}", exc)
            QMessageBox.warning(self, "Resolve Failed", str(exc))

    @Slot()
    def _on_resolve_all_ours(self):
        """Resolve all conflicts using 'ours' version."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = MergeEngine(repo)
            paths = [c["path"] for c in self._conflict_view._conflicts]
            engine.resolve_all_ours(paths)
            for path in paths:
                self._conflict_view.mark_resolved(path)
            self._update_conflict_banner()
            self.statusBar().showMessage(
                f"Resolved {len(paths)} conflict(s) using ours", 3000
            )
        except Exception as exc:
            logger.error("Resolve all ours failed: {}", exc)
            QMessageBox.warning(self, "Resolve Failed", str(exc))

    @Slot()
    def _on_resolve_all_theirs(self):
        """Resolve all conflicts using 'theirs' version."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = MergeEngine(repo)
            paths = [c["path"] for c in self._conflict_view._conflicts]
            engine.resolve_all_theirs(paths)
            for path in paths:
                self._conflict_view.mark_resolved(path)
            self._update_conflict_banner()
            self.statusBar().showMessage(
                f"Resolved {len(paths)} conflict(s) using theirs", 3000
            )
        except Exception as exc:
            logger.error("Resolve all theirs failed: {}", exc)
            QMessageBox.warning(self, "Resolve Failed", str(exc))

    @Slot()
    def _on_merge_abort(self):
        """Abort the current merge."""
        if not self._repo_path:
            return
        if not self._confirm_destructive(
            "Abort this merge?\n\nConflict resolutions made so far will be lost."
        ):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = MergeEngine(repo)
            engine.abort()
            self._conflict_view.clear()
            self._update_conflict_banner()
            self._navigate_to_page(0)  # Back to working copy
            self._refresh_status()
            self.statusBar().showMessage("Merge aborted", 3000)
        except Exception as exc:
            logger.error("Merge abort failed: {}", exc)
            QMessageBox.warning(self, "Abort Failed", str(exc))

    @Slot()
    def _on_merge_complete(self):
        """Complete the merge after all conflicts are resolved."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            # Read MERGE_MSG for commit message
            merge_msg_path = os.path.join(repo.path, "MERGE_MSG")
            if os.path.exists(merge_msg_path):
                with open(merge_msg_path, encoding="utf-8", errors="replace") as f:
                    message = f.read().strip()
            else:
                message = "Merge commit"

            def done(_oid: str):
                self._conflict_view.clear()
                self._update_conflict_banner()
                self._navigate_to_page(0)  # Back to working copy
                self._refresh_status()
                self._refresh_history()
                self._refresh_sidebar()
                self.statusBar().showMessage("Merge completed", 5000)

            self._start_commit(
                repo, message, undo_label="Complete merge", undo_mode="mixed",
                title="Merge Failed", done=done,
            )
        except Exception as exc:
            logger.error("Merge complete failed: {}", exc)
            QMessageBox.warning(self, "Merge Failed", str(exc))

    # ── Tag operations ────────────────────────────────────────────────

    @Slot()
    def _on_create_tag(self):
        """Show dialog to create a new tag."""
        if not self._repo_path:
            return
        from gitmgr.views.create_tag_dialog import CreateTagDialog
        dialog = CreateTagDialog(self)
        if not dialog.exec():
            return
        name = dialog.tag_name()
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = TagEngine(repo)
            if dialog.is_annotated():
                engine.create_annotated(name, dialog.tag_message())
            else:
                engine.create_lightweight(name)
            self._refresh_sidebar()
            tag_type = "annotated " if dialog.is_annotated() else ""
            self.statusBar().showMessage(f"Created {tag_type}tag: {name}", 3000)
        except Exception as exc:
            logger.error("Create tag failed: {}", exc)
            QMessageBox.warning(self, "Create Tag Failed", str(exc))

    @Slot(str)
    def _on_delete_tag(self, name: str):
        """Delete a tag after confirmation."""
        if not self._repo_path:
            return
        if not self._confirm_destructive(f"Delete tag '{name}'?"):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            self._record_undo_entry(UndoEngine.record_tag_delete(repo, name))
            engine = TagEngine(repo)
            engine.delete(name)
            self._refresh_sidebar()
            self.statusBar().showMessage(f"Deleted tag: {name}", 3000)
        except Exception as exc:
            logger.error("Delete tag failed: {}", exc)
            QMessageBox.warning(self, "Delete Tag Failed", str(exc))

    # ── Branch comparison ─────────────────────────────────────────────

    @Slot()
    def _on_show_branch_compare(self):
        """Show the branch comparison view."""
        if not self._repo_path:
            return
        repo = pygit2.Repository(self._repo_path)
        branch_names = sorted(repo.branches.local)
        self._branch_compare_view.set_branches(branch_names)
        compare_index = self._center_stack.indexOf(self._branch_compare_view)
        self._navigate_to_page(compare_index)

    @Slot(str)
    def _on_branch_compare_with_current(self, other_branch: str):
        """Compare a branch with the current HEAD branch (from sidebar)."""
        if not self._repo_path:
            return
        repo = pygit2.Repository(self._repo_path)
        if repo.head_is_unborn:
            return
        head_ref = repo.head
        current_branch = None
        for name in repo.branches.local:
            if repo.branches[name].resolve().target == head_ref.target:
                ref_name = repo.branches[name].name
                if head_ref.name == ref_name:
                    current_branch = name
                    break
        if current_branch is None:
            current_branch = repo.branches.local.__iter__().__next__()
        branch_names = sorted(repo.branches.local)
        self._branch_compare_view.set_branches(branch_names)
        self._branch_compare_view.pre_select(current_branch, other_branch)
        compare_index = self._center_stack.indexOf(self._branch_compare_view)
        self._navigate_to_page(compare_index)
        self._on_branch_compare(current_branch, other_branch)

    @Slot(str, str)
    def _on_branch_compare(self, branch_a: str, branch_b: str):
        """Execute branch comparison and display results."""
        if not self._repo_path:
            return
        try:
            from gitmgr.core.log_walker import LogWalker
            repo = pygit2.Repository(self._repo_path)
            walker = LogWalker(repo)
            a_only, b_only = walker.compare_branches(branch_a, branch_b)
            self._branch_compare_view.show_results(
                branch_a, branch_b, a_only, b_only
            )
        except Exception as exc:
            logger.error(f"Branch comparison failed: {exc}")
            QMessageBox.warning(
                self, "Compare Failed", str(exc)
            )

    # ── Git Flow operations ────────────────────────────────────────────

    def _gitflow_engine(self):
        """Create a GitFlowEngine for the current repo."""
        from gitmgr.core.gitflow_ops import GitFlowEngine
        return GitFlowEngine(pygit2.Repository(self._repo_path))

    @Slot()
    def _on_gitflow_init(self):
        """Initialize Git Flow in the current repo."""
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        develop, ok = QInputDialog.getText(
            self, "Initialize Git Flow",
            "Develop branch name:", text="develop",
        )
        if not ok or not develop.strip():
            return
        try:
            engine = self._gitflow_engine()
            repo = pygit2.Repository(self._repo_path)
            # Determine main branch name from HEAD
            main = "main"
            if not repo.head_is_unborn:
                head_name = repo.head.shorthand
                if head_name in ("main", "master"):
                    main = head_name
            engine.initialize(main=main, develop=develop.strip())
            self.statusBar().showMessage("Git Flow initialized", 5000)
            self._refresh_sidebar()
        except Exception as exc:
            QMessageBox.warning(self, "Git Flow Error", str(exc))

    @Slot()
    def _on_gitflow_start_feature(self):
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(
            self, "Start Feature", "Feature name:",
        )
        if not ok or not name.strip():
            return
        try:
            engine = self._gitflow_engine()
            branch = engine.start_feature(name.strip())
            self.statusBar().showMessage(f"Started feature: {branch}", 5000)
            self._refresh_sidebar()
            self._refresh_status()
        except Exception as exc:
            QMessageBox.warning(self, "Git Flow Error", str(exc))

    @Slot()
    def _on_gitflow_finish_feature(self):
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        repo = pygit2.Repository(self._repo_path)
        try:
            engine = self._gitflow_engine()
            prefix = engine._get_prefix("feature")
        except Exception:
            prefix = "feature/"
        # Find current feature branches
        features = [
            n[len(prefix):] for n in repo.branches.local
            if n.startswith(prefix)
        ]
        if not features:
            QMessageBox.information(
                self, "Git Flow", "No feature branches found."
            )
            return
        name, ok = QInputDialog.getItem(
            self, "Finish Feature", "Select feature:", features, 0, False,
        )
        if not ok:
            return
        try:
            engine = self._gitflow_engine()
            engine.finish_feature(name)
            self.statusBar().showMessage(
                f"Finished feature: {prefix}{name}", 5000
            )
            self._refresh_sidebar()
            self._refresh_status()
            self._refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "Git Flow Error", str(exc))

    @Slot()
    def _on_gitflow_start_release(self):
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        version, ok = QInputDialog.getText(
            self, "Start Release", "Release version:",
        )
        if not ok or not version.strip():
            return
        try:
            engine = self._gitflow_engine()
            branch = engine.start_release(version.strip())
            self.statusBar().showMessage(f"Started release: {branch}", 5000)
            self._refresh_sidebar()
            self._refresh_status()
        except Exception as exc:
            QMessageBox.warning(self, "Git Flow Error", str(exc))

    @Slot()
    def _on_gitflow_finish_release(self):
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        repo = pygit2.Repository(self._repo_path)
        try:
            engine = self._gitflow_engine()
            prefix = engine._get_prefix("release")
        except Exception:
            prefix = "release/"
        releases = [
            n[len(prefix):] for n in repo.branches.local
            if n.startswith(prefix)
        ]
        if not releases:
            QMessageBox.information(
                self, "Git Flow", "No release branches found."
            )
            return
        version, ok = QInputDialog.getItem(
            self, "Finish Release", "Select release:", releases, 0, False,
        )
        if not ok:
            return
        try:
            engine = self._gitflow_engine()
            result = engine.finish_release(version)
            self.statusBar().showMessage(
                f"Finished release: tagged {result['tag']}", 5000
            )
            self._refresh_sidebar()
            self._refresh_status()
            self._refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "Git Flow Error", str(exc))

    @Slot()
    def _on_gitflow_start_hotfix(self):
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(
            self, "Start Hotfix", "Hotfix name:",
        )
        if not ok or not name.strip():
            return
        try:
            engine = self._gitflow_engine()
            branch = engine.start_hotfix(name.strip())
            self.statusBar().showMessage(f"Started hotfix: {branch}", 5000)
            self._refresh_sidebar()
            self._refresh_status()
        except Exception as exc:
            QMessageBox.warning(self, "Git Flow Error", str(exc))

    @Slot()
    def _on_gitflow_finish_hotfix(self):
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        repo = pygit2.Repository(self._repo_path)
        try:
            engine = self._gitflow_engine()
            prefix = engine._get_prefix("hotfix")
        except Exception:
            prefix = "hotfix/"
        hotfixes = [
            n[len(prefix):] for n in repo.branches.local
            if n.startswith(prefix)
        ]
        if not hotfixes:
            QMessageBox.information(
                self, "Git Flow", "No hotfix branches found."
            )
            return
        name, ok = QInputDialog.getItem(
            self, "Finish Hotfix", "Select hotfix:", hotfixes, 0, False,
        )
        if not ok:
            return
        try:
            engine = self._gitflow_engine()
            result = engine.finish_hotfix(name)
            self.statusBar().showMessage(
                f"Finished hotfix: tagged {result['tag']}", 5000
            )
            self._refresh_sidebar()
            self._refresh_status()
            self._refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "Git Flow Error", str(exc))

    # ── Stash operations ──────────────────────────────────────────────

    @Slot()
    def _on_stash_save(self):
        """Save current changes to stash."""
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        message, ok = QInputDialog.getText(
            self, "Stash Changes", "Stash message (optional):"
        )
        if not ok:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StashEngine(repo)
            engine.save(message=message or "")
            self._refresh_status()
            self._refresh_sidebar()
            self.statusBar().showMessage("Changes stashed", 3000)
        except Exception as exc:
            logger.error("Stash save failed: {}", exc)
            QMessageBox.warning(self, "Stash Failed", str(exc))

    @Slot(int)
    def _on_stash_apply(self, index: int):
        """Apply a stash entry."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StashEngine(repo)
            engine.apply(index)
            self._refresh_status()
            self.statusBar().showMessage(f"Applied stash@{{{index}}}", 3000)
        except Exception as exc:
            logger.error("Stash apply failed: {}", exc)
            QMessageBox.warning(self, "Stash Apply Failed", str(exc))

    @Slot(int)
    def _on_stash_pop(self, index: int):
        """Pop a stash entry (apply + drop)."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StashEngine(repo)
            engine.pop(index)
            self._refresh_status()
            self._refresh_sidebar()
            self.statusBar().showMessage(f"Popped stash@{{{index}}}", 3000)
        except Exception as exc:
            logger.error("Stash pop failed: {}", exc)
            QMessageBox.warning(self, "Stash Pop Failed", str(exc))

    @Slot(int)
    def _on_stash_drop(self, index: int):
        """Drop a stash entry."""
        if not self._repo_path:
            return
        if not self._confirm_destructive(f"Drop stash@{{{index}}}? This cannot be undone."):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            stashes = self._repo.list_stashes() if self._repo else []
            if index < len(stashes):
                stash = stashes[index]
                self._record_undo_entry(
                    UndoEngine.record_stash_drop(
                        stash.oid, index, stash.message
                    )
                )
            engine = StashEngine(repo)
            engine.drop(index)
            self._refresh_sidebar()
            self.statusBar().showMessage(f"Dropped stash@{{{index}}}", 3000)
        except Exception as exc:
            logger.error("Stash drop failed: {}", exc)
            QMessageBox.warning(self, "Stash Drop Failed", str(exc))

    @Slot(int, str)
    def _on_stash_selected(self, index: int, oid: str):
        """Show stash changes in the commit detail panel."""
        if not self._repo_path or not oid:
            return
        try:
            import datetime
            repo = pygit2.Repository(self._repo_path)
            commit = repo.get(pygit2.Oid(hex=oid))
            if commit is None or not isinstance(commit, pygit2.Commit):
                self.statusBar().showMessage("Stash commit not found", 3000)
                return

            commit_info = CommitInfo(
                oid=oid,
                short_oid=oid[:8],
                message=f"stash@{{{index}}}: {commit.message}",
                summary=commit.message.split("\n")[0],
                author_name=commit.author.name,
                author_email=commit.author.email,
                author_date=datetime.datetime.fromtimestamp(
                    commit.author.time,
                    tz=datetime.timezone(
                        datetime.timedelta(minutes=commit.author.offset)
                    ),
                ),
                committer_name=commit.committer.name,
                committer_email=commit.committer.email,
                committer_date=datetime.datetime.fromtimestamp(
                    commit.committer.time,
                    tz=datetime.timezone(
                        datetime.timedelta(minutes=commit.committer.offset)
                    ),
                ),
                parent_oids=[str(p.id) for p in commit.parents],
            )

            # Same background path as History selection (diff off the UI thread).
            self._on_commit_selected(commit_info)
        except Exception as exc:
            logger.error("Stash preview failed: {}", exc)
            self.statusBar().showMessage(f"Stash preview failed: {exc}", 5000)

    # ── Search ────────────────────────────────────────────────────────

    @Slot()
    def _on_search(self):
        """Show the search dialog."""
        if not self._repo_path:
            return
        from gitmgr.core.log_walker import LogWalker
        from gitmgr.views.search_dialog import SearchDialog

        dialog = SearchDialog(parent=self)

        def do_search(query, field):
            repo = pygit2.Repository(self._repo_path)
            walker = LogWalker(repo)
            if field == "path":
                return walker.file_history(query)
            return walker.search(query, field=field)

        dialog.set_search_callback(do_search)
        dialog.commit_selected.connect(self._on_commit_selected)
        dialog.exec()

    # ── Blame ─────────────────────────────────────────────────────────

    def _show_blame(self, path: str):
        """Show blame view for a file."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = BlameEngine(repo)
            result = engine.blame_file(path)
            if result:
                self._blame_view.display_blame(path, result)
                self._right_stack.setCurrentIndex(2)  # Show blame view
            else:
                self.statusBar().showMessage(
                    f"No blame data for {path}", 3000
                )
        except Exception as exc:
            logger.error("Blame failed: {}", exc)
            self.statusBar().showMessage(f"Blame failed: {exc}", 5000)

    # ── Reflog / Undo ──────────────────────────────────────────────────

    @Slot()
    def _on_show_reflog(self):
        """Show the reflog view."""
        if not self._repo_path:
            return
        from gitmgr.core.reflog_ops import ReflogEngine

        try:
            repo = pygit2.Repository(self._repo_path)
            engine = ReflogEngine(repo)
            entries = engine.list_entries()
            self._reflog_view.set_entries(entries)
            self._navigate_to_page(3)  # Reflog view
        except Exception as exc:
            logger.error("Reflog failed: {}", exc)
            self.statusBar().showMessage(f"Reflog failed: {exc}", 5000)

    @Slot(str, bool)
    def _on_undo_to(self, oid: str, hard: bool):
        """Reset HEAD to a prior state from the reflog."""
        if not self._repo_path:
            return
        action = "Hard reset" if hard else "Reset"
        msg = (f"{action} HEAD to {oid[:8]}?\n"
               + ("This will DISCARD all uncommitted changes!" if hard
                  else "Uncommitted changes will become unstaged."))
        if not self._confirm_destructive(msg):
            return
        try:
            from gitmgr.core.reflog_ops import ReflogEngine

            repo = pygit2.Repository(self._repo_path)
            engine = ReflogEngine(repo)
            engine.undo_to(oid, hard=hard)
            self._refresh_status()
            self._refresh_history()
            self._refresh_sidebar()
            self._update_window_for_repo()
            self.statusBar().showMessage(
                f"Reset to {oid[:8]} ({'hard' if hard else 'mixed'})", 5000
            )
        except Exception as exc:
            logger.error("Undo failed: {}", exc)
            QMessageBox.warning(self, "Reset Failed", str(exc))

    # ── Interactive Rebase ────────────────────────────────────────────

    @Slot()
    def _on_start_rebase(self):
        """Show the interactive rebase view."""
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        from gitmgr.core.rebase_ops import RebaseEngine

        count, ok = QInputDialog.getInt(
            self, "Interactive Rebase",
            "Number of recent commits to include:", 10, 1, 100,
        )
        if not ok:
            return

        try:
            repo = pygit2.Repository(self._repo_path)
            engine = RebaseEngine(repo)
            steps = engine.get_rebase_plan(count=count)
            if not steps:
                self.statusBar().showMessage("No commits to rebase", 3000)
                return
            self._rebase_view.set_steps(steps)
            self._navigate_to_page(4)  # Show rebase view
        except Exception as exc:
            logger.error("Rebase plan failed: {}", exc)
            QMessageBox.warning(self, "Rebase Failed", str(exc))

    @Slot(object)
    def _on_execute_rebase(self, steps: list):
        """Execute the interactive rebase with the given plan."""
        if not self._repo_path:
            return
        from gitmgr.core.rebase_ops import RebaseEngine

        if not self._confirm_destructive(
            "This will rewrite commit history. Continue?"
        ):
            return

        try:
            repo = pygit2.Repository(self._repo_path)
            self._record_undo_head(repo, "Interactive rebase", reset_mode="mixed")
            engine = RebaseEngine(repo)
            new_oid = engine.execute_rebase(steps)
            self._rebase_view.clear()
            self._navigate_to_page(1)  # Back to history
            self._refresh_status()
            self._refresh_history()
            self._refresh_sidebar()
            self.statusBar().showMessage(
                f"Rebase completed: {new_oid[:8]}", 5000
            )
        except Exception as exc:
            logger.error("Rebase failed: {}", exc)
            QMessageBox.warning(self, "Rebase Failed", str(exc))

    @Slot()
    def _on_cancel_rebase(self):
        """Cancel the rebase and return to working copy."""
        self._rebase_view.clear()
        self._navigate_to_page(0)

    # ── Cherry-pick ───────────────────────────────────────────────────

    @Slot(str)
    def _on_cherry_pick(self, oid: str):
        """Cherry-pick a commit onto the current branch."""
        if not self._repo_path:
            return
        if not self._confirm_destructive(
            f"Cherry-pick commit {oid[:8]} onto the current branch?"
        ):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            self._record_undo_head(
                repo, f"Cherry-pick {oid[:8]}", reset_mode="mixed"
            )
            engine = CommitEngine(repo)
            new_oid = engine.cherry_pick(oid)
            self._refresh_status()
            self._refresh_history()
            self.statusBar().showMessage(
                f"Cherry-picked {oid[:8]} -> {new_oid[:8]}", 5000
            )
        except Exception as exc:
            logger.error("Cherry-pick failed: {}", exc)
            QMessageBox.warning(self, "Cherry-pick Failed", str(exc))

    # ── Discard ──────────────────────────────────────────────────────

    @Slot(str)
    def _on_discard_file(self, path: str):
        """Discard unstaged changes in a file."""
        if not self._repo_path:
            return
        if not self._confirm_destructive(f"Discard all changes in '{path}'?\nThis cannot be undone."):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            self._record_undo_snapshot(repo, "discard", path)
            engine = StagingEngine(repo)
            engine.discard_file(path)
            self._refresh_status()
            self.statusBar().showMessage(f"Discarded changes: {path}", 3000)
        except Exception as exc:
            logger.error("Discard failed: {}", exc)
            QMessageBox.warning(self, "Discard Failed", str(exc))

    @Slot(int)
    def _on_discard_hunk(self, hunk_index: int):
        """Discard a single hunk from the working directory."""
        if not self._repo_path:
            return
        file_path = self._diff_viewer.current_file_path
        if not file_path:
            return
        if not self._confirm_destructive(
            f"Discard hunk {hunk_index + 1} of '{file_path}'?\n"
            "This cannot be undone."
        ):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            self._record_undo_snapshot(
                repo, "discard hunk", f"{file_path}#{hunk_index + 1}"
            )
            engine = StagingEngine(repo)
            engine.discard_hunk(file_path, hunk_index)
            self._refresh_status()
            self.statusBar().showMessage(
                f"Discarded hunk {hunk_index + 1} of {file_path}", 3000
            )
        except Exception as exc:
            logger.error("Discard hunk failed: {}", exc)
            QMessageBox.warning(self, "Discard Failed", str(exc))

    @Slot(int, object)
    def _on_discard_lines(self, hunk_index: int, line_indices: set):
        """Discard selected lines from a hunk in the working directory."""
        if not self._repo_path:
            return
        file_path = self._diff_viewer.current_file_path
        if not file_path:
            return
        n = len(line_indices)
        if not self._confirm_destructive(
            f"Discard {n} selected line(s) from '{file_path}'?\n"
            "This cannot be undone."
        ):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            self._record_undo_snapshot(
                repo, "discard lines", f"{file_path}#{hunk_index + 1}"
            )
            engine = StagingEngine(repo)
            engine.discard_lines(file_path, hunk_index, line_indices)
            self._refresh_status()
            self.statusBar().showMessage(
                f"Discarded {n} line(s) from {file_path}", 3000
            )
        except Exception as exc:
            logger.error("Discard lines failed: {}", exc)
            QMessageBox.warning(self, "Discard Failed", str(exc))

    @Slot(str)
    def _on_add_to_gitignore(self, path: str):
        """Append a path to the repo's .gitignore file."""
        if not self._repo_path:
            return
        try:
            gitignore = os.path.join(self._repo_path, ".gitignore")
            # Read existing content to avoid duplicates
            existing = ""
            if os.path.exists(gitignore):
                with open(gitignore, "r") as f:
                    existing = f.read()
            if path in existing.splitlines():
                self.statusBar().showMessage(
                    f"'{path}' is already in .gitignore", 3000
                )
                return
            with open(gitignore, "a") as f:
                if existing and not existing.endswith("\n"):
                    f.write("\n")
                f.write(path + "\n")
            self._refresh_status()
            self.statusBar().showMessage(f"Added '{path}' to .gitignore", 3000)
        except Exception as exc:
            logger.error("Failed to update .gitignore: {}", exc)
            QMessageBox.warning(self, "Error", str(exc))

    # ── File history ─────────────────────────────────────────────────

    @Slot(str)
    def _on_file_history(self, path: str):
        """Show commit history for a specific file."""
        if not self._repo_path:
            return
        from gitmgr.core.log_walker import LogWalker

        try:
            repo = pygit2.Repository(self._repo_path)
            walker = LogWalker(repo)
            commits = walker.file_history(path)
            if commits:
                self._history_view.set_commits(commits, has_more=False)
                self._navigate_to_page(1)  # Switch to history
                self.statusBar().showMessage(
                    f"File history: {path} ({len(commits)} commits)", 5000
                )
            else:
                self.statusBar().showMessage(
                    f"No history for {path}", 3000
                )
        except Exception as exc:
            logger.error("File history failed: {}", exc)
            self.statusBar().showMessage(f"File history failed: {exc}", 5000)

    # ── Remote operations ────────────────────────────────────────────

    @Slot()
    def _on_fetch(self):
        """Fetch from the default remote."""
        self._do_fetch()

    def _do_fetch(self, username=None, password=None):
        """Execute fetch, optionally with explicit credentials."""
        if not self._repo_path:
            return

        from PySide6.QtCore import QThreadPool

        self._progress_widget.start("Fetching...")
        worker = FetchWorker(
            self._repo_path, username=username, password=password,
            preferred_ssh_key=self._resolve_ssh_key(),
        )
        worker.signals.progress.connect(self._progress_widget.update_progress)
        worker.signals.message.connect(self._progress_widget.update_message)
        worker.signals.finished.connect(self._progress_widget.on_finished)
        worker.signals.finished.connect(self._on_fetch_done)
        worker.signals.error.connect(self._progress_widget.on_error)
        worker.signals.error.connect(
            lambda msg, tb: self._on_remote_error(msg, tb, "fetch")
        )
        self._progress_widget.cancelled.connect(worker.cancel)
        QThreadPool.globalInstance().start(worker)

    @Slot(object)
    def _on_fetch_done(self, result: dict):
        """Handle fetch completion."""
        received = result.get("received_objects", 0)
        self.statusBar().showMessage(
            f"Fetched {received} object(s) from {result['remote']}", 5000
        )
        self._refresh_sidebar()
        self._update_sync_indicators()

    @Slot()
    def _auto_fetch(self):
        """Silent background fetch (no progress dialog)."""
        if not self._repo_path:
            return

        from PySide6.QtCore import QThreadPool

        worker = FetchWorker(self._repo_path)
        worker.signals.finished.connect(self._on_auto_fetch_done)
        worker.signals.error.connect(
            lambda msg, tb: logger.debug("Auto-fetch failed: {}", msg)
        )
        QThreadPool.globalInstance().start(worker)

    @Slot(object)
    def _on_auto_fetch_done(self, result: dict):
        """Handle silent auto-fetch completion."""
        self._repo = GitRepository(self._repo_path)
        self._refresh_sidebar()
        self._update_sync_indicators()
        logger.debug(
            "Auto-fetch: {} object(s) from {}",
            result.get("received_objects", 0),
            result.get("remote", "?"),
        )

    def _update_sync_indicators(self):
        """Update the push/pull sync indicator in the status bar."""
        if not self._repo:
            self._push_pull_label.setText("")
            return

        try:
            branches = self._repo.list_branches(include_remote=False)
            head = next((b for b in branches if b.is_head), None)
            if not head or not head.upstream:
                self._push_pull_label.setText("")
                return

            parts = []
            if head.ahead:
                parts.append(f"<span style='color:#28a745;'>↑{head.ahead}</span>")
            if head.behind:
                parts.append(f"<span style='color:#d73a49;'>↓{head.behind}</span>")
            if parts:
                self._push_pull_label.setText(" ".join(parts))
                self._push_pull_label.setTextFormat(
                    Qt.TextFormat.RichText
                )
            else:
                self._push_pull_label.setText(
                    "<span style='color:#6a737d;'>↑0 ↓0</span>"
                )
                self._push_pull_label.setTextFormat(
                    Qt.TextFormat.RichText
                )
        except Exception as exc:
            logger.debug("Sync indicator update failed: {}", exc)
            self._push_pull_label.setText("")

    @Slot()
    def _on_push(self):
        """Push to the default remote."""
        self._do_push()

    def _do_push(self, username=None, password=None):
        """Execute push, optionally with explicit credentials."""
        if not self._repo_path:
            return

        from PySide6.QtCore import QThreadPool

        self._progress_widget.start("Pushing...")
        worker = PushWorker(
            self._repo_path, username=username, password=password,
            preferred_ssh_key=self._resolve_ssh_key(),
        )
        worker.signals.progress.connect(self._progress_widget.update_progress)
        worker.signals.message.connect(self._progress_widget.update_message)
        worker.signals.finished.connect(self._progress_widget.on_finished)
        worker.signals.finished.connect(self._on_push_done)
        worker.signals.error.connect(self._progress_widget.on_error)
        worker.signals.error.connect(
            lambda msg, tb: self._on_remote_error(msg, tb, "push")
        )
        self._progress_widget.cancelled.connect(worker.cancel)
        QThreadPool.globalInstance().start(worker)

    @Slot(object)
    def _on_push_done(self, result: dict):
        """Handle push completion."""
        self.statusBar().showMessage(
            f"Pushed to {result['remote']}", 5000
        )
        self._refresh_sidebar()
        self._update_sync_indicators()

    @Slot()
    def _on_pull(self):
        """Pull (merge) from the default remote."""
        self._do_pull()

    @Slot()
    def _on_pull_rebase(self):
        """Pull (rebase) from the default remote."""
        self._do_pull(rebase=True)

    def _do_pull(self, username=None, password=None, rebase=False):
        """Execute pull, optionally with explicit credentials."""
        if not self._repo_path:
            return

        try:
            repo = pygit2.Repository(self._repo_path)
            op = "Pull (rebase)" if rebase else "Pull"
            self._record_undo_head(repo, op, reset_mode="mixed")
        except UndoError:
            pass

        from PySide6.QtCore import QThreadPool

        label = "Rebasing..." if rebase else "Pulling..."
        self._progress_widget.start(label)
        worker = PullWorker(
            self._repo_path, username=username, password=password,
            rebase=rebase,
            preferred_ssh_key=self._resolve_ssh_key(),
        )
        worker.signals.progress.connect(self._progress_widget.update_progress)
        worker.signals.message.connect(self._progress_widget.update_message)
        worker.signals.finished.connect(self._progress_widget.on_finished)
        worker.signals.finished.connect(self._on_pull_done)
        worker.signals.error.connect(self._progress_widget.on_error)
        worker.signals.error.connect(
            lambda msg, tb: self._on_remote_error(msg, tb, "pull")
        )
        self._progress_widget.cancelled.connect(worker.cancel)
        QThreadPool.globalInstance().start(worker)

    @Slot(object)
    def _on_pull_done(self, result: dict):
        """Handle pull completion."""
        merge_type = result.get("merge", "unknown")
        self.statusBar().showMessage(
            f"Pull complete ({merge_type})", 5000
        )
        self._refresh_status()
        self._refresh_history()
        self._refresh_sidebar()
        self._update_sync_indicators()

    # ── Credential management ────────────────────────────────────────

    @Slot()
    def _on_preferences(self):
        """Show the preferences dialog."""
        from gitmgr.views.preferences_dialog import PreferencesDialog

        dialog = PreferencesDialog(parent=self)
        dialog.settings_changed.connect(self._apply_settings)
        dialog.exec()

    def _apply_settings(self):
        """Apply changed settings immediately."""
        from gitmgr.utils.settings import SettingsManager

        settings = SettingsManager()

        self._configure_auto_fetch_timer()

        # Diff viewer options
        self._diff_viewer.set_split_mode(
            settings.diff_mode == "side_by_side"
        )
        self._diff_viewer.set_word_wrap(settings.diff_word_wrap)

        # Auto-stash toggle sync
        self._auto_stash_action.setChecked(settings.auto_stash_enabled)

        # Refresh commit templates
        self._commit_panel.refresh_templates()

        # Theme menu sync
        self._sync_theme_menu()

    def _resolve_ssh_key(self) -> str | None:
        """Determine the SSH key to use for the current remote."""
        from gitmgr.core.credentials import extract_host, resolve_preferred_ssh_key

        if not self._repo:
            return None
        remotes = self._repo.list_remotes()
        if not remotes:
            return None
        host = extract_host(remotes[0].url)
        return resolve_preferred_ssh_key(host)

    def _get_primary_remote_info(self) -> tuple[str | None, str, bool]:
        """Return remote URL, host, and whether the URL uses SSH."""
        from gitmgr.core.credentials import extract_host, is_ssh_url

        host = "github.com"
        remote_url = None
        is_ssh = False
        if self._repo:
            remotes = self._repo.list_remotes()
            if remotes:
                remote_url = remotes[0].url
                host = extract_host(remote_url)
                is_ssh = is_ssh_url(remote_url)
        return remote_url, host, is_ssh

    @Slot()
    def _on_setup_github_connection(self):
        """Open the GitHub connection assistant."""
        remote_url, host, is_ssh = self._get_primary_remote_info()
        focus = "ssh" if is_ssh else "https"
        if not remote_url:
            focus = "auto"
        from gitmgr.views.connection_assistant_dialog import show_connection_assistant

        verified = show_connection_assistant(
            self,
            host=host,
            remote_url=remote_url,
            focus=focus,
        )
        if verified and self._center_stack.currentWidget() is self._pr_view:
            self._on_show_pull_requests()

    @Slot()
    def _on_setup_github_for_prs(self):
        """Open the connection assistant focused on GitHub CLI auth."""
        remote_url, host, _ = self._get_primary_remote_info()
        from gitmgr.views.connection_assistant_dialog import show_connection_assistant

        verified = show_connection_assistant(
            self,
            host=host,
            remote_url=remote_url,
            focus="gh",
        )
        if verified:
            self._on_show_pull_requests()

    def _on_remote_error(self, message: str, traceback_str: str, operation: str):
        """Handle remote operation errors, prompting for credentials on auth failure."""
        logger.error("{} error: {}", operation.title(), message)
        self.statusBar().showMessage(f"Error: {message}", 5000)

        from gitmgr.core.credentials import (
            is_authentication_error,
            is_ssh_authentication_error,
            is_ssh_url,
        )

        if not is_authentication_error(message):
            retry_map = {
                "fetch": self._do_fetch,
                "push": self._do_push,
                "pull": self._do_pull,
                "sync": self._on_sync,
                "force push": self._on_force_push_with_lease,
            }
            cb = retry_map.get(operation)
            if cb:
                self._show_network_error(operation, message, cb)
            return

        remote_url, host, is_ssh = self._get_primary_remote_info()
        if is_ssh or is_ssh_authentication_error(message):
            focus = "ssh"
        elif remote_url and is_ssh_url(remote_url):
            focus = "ssh"
        else:
            focus = "https"

        from gitmgr.views.connection_assistant_dialog import show_connection_assistant

        verified = show_connection_assistant(
            self,
            host=host,
            remote_url=remote_url,
            focus=focus,
        )
        if not verified:
            return

        if operation == "fetch":
            self._do_fetch()
        elif operation == "push":
            self._do_push()
        elif operation == "pull":
            self._do_pull()
        elif operation == "sync":
            self._on_sync()
        elif operation == "force push":
            self._on_force_push_with_lease()

    # ── Staging operations ───────────────────────────────────────────

    @Slot(str)
    def _on_stage_file(self, path: str):
        """Stage a single file."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            engine.stage_file(path)
            self._refresh_status()
        except Exception as exc:
            logger.error("Stage failed: {}", exc)
            self.statusBar().showMessage(f"Stage failed: {exc}", 5000)

    @Slot(str)
    def _on_unstage_file(self, path: str):
        """Unstage a single file."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            engine.unstage_file(path)
            self._refresh_status()
        except Exception as exc:
            logger.error("Unstage failed: {}", exc)
            self.statusBar().showMessage(f"Unstage failed: {exc}", 5000)

    @Slot(object)
    def _on_stage_files(self, paths: list):
        """Stage multiple files at once."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            for path in paths:
                engine.stage_file(path)
            self._refresh_status()
            self.statusBar().showMessage(
                f"Staged {len(paths)} file(s)", 3000
            )
        except Exception as exc:
            logger.error("Stage files failed: {}", exc)
            self.statusBar().showMessage(f"Stage failed: {exc}", 5000)

    @Slot(object)
    def _on_unstage_files(self, paths: list):
        """Unstage multiple files at once."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            for path in paths:
                engine.unstage_file(path)
            self._refresh_status()
            self.statusBar().showMessage(
                f"Unstaged {len(paths)} file(s)", 3000
            )
        except Exception as exc:
            logger.error("Unstage files failed: {}", exc)
            self.statusBar().showMessage(f"Unstage failed: {exc}", 5000)

    @Slot(int)
    def _on_stage_hunk(self, hunk_index: int):
        """Stage a single hunk."""
        if not self._repo_path:
            return
        file_path = self._diff_viewer.current_file_path
        if not file_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            engine.stage_hunk(file_path, hunk_index)
            self._refresh_status()
            self.statusBar().showMessage(
                f"Staged hunk {hunk_index + 1} of {file_path}", 3000
            )
        except Exception as exc:
            logger.error("Stage hunk failed: {}", exc)
            self.statusBar().showMessage(f"Stage hunk failed: {exc}", 5000)

    @Slot(int)
    def _on_unstage_hunk(self, hunk_index: int):
        """Unstage a single hunk."""
        if not self._repo_path:
            return
        file_path = self._diff_viewer.current_file_path
        if not file_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            engine.unstage_hunk(file_path, hunk_index)
            self._refresh_status()
            self.statusBar().showMessage(
                f"Unstaged hunk {hunk_index + 1} of {file_path}", 3000
            )
        except Exception as exc:
            logger.error("Unstage hunk failed: {}", exc)
            self.statusBar().showMessage(f"Unstage hunk failed: {exc}", 5000)

    @Slot(int, object)
    def _on_stage_lines(self, hunk_index: int, line_indices: set):
        """Stage selected lines from a hunk."""
        if not self._repo_path:
            return
        file_path = self._diff_viewer.current_file_path
        if not file_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            engine.stage_lines(file_path, hunk_index, line_indices)
            self._refresh_status()
            self.statusBar().showMessage(
                f"Staged {len(line_indices)} line(s) from {file_path}", 3000
            )
        except Exception as exc:
            logger.error("Stage lines failed: {}", exc)
            self.statusBar().showMessage(f"Stage lines failed: {exc}", 5000)

    @Slot(int, object)
    def _on_unstage_lines(self, hunk_index: int, line_indices: set):
        """Unstage selected lines from a staged hunk."""
        if not self._repo_path:
            return
        file_path = self._diff_viewer.current_file_path
        if not file_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            engine.unstage_lines(file_path, hunk_index, line_indices)
            self._refresh_status()
            self.statusBar().showMessage(
                f"Unstaged {len(line_indices)} line(s) from {file_path}", 3000
            )
        except Exception as exc:
            logger.error("Unstage lines failed: {}", exc)
            self.statusBar().showMessage(
                f"Unstage lines failed: {exc}", 5000
            )

    @Slot(object)
    def _on_stage_selected_hunks(self, hunk_indices: list):
        """Stage multiple selected hunks (in reverse order to avoid index shift)."""
        if not self._repo_path:
            return
        file_path = self._diff_viewer.current_file_path
        if not file_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            for idx in hunk_indices:  # already reverse-sorted
                engine.stage_hunk(file_path, idx)
            self._refresh_status()
            self.statusBar().showMessage(
                f"Staged {len(hunk_indices)} hunk(s) from {file_path}", 3000
            )
        except Exception as exc:
            logger.error("Stage selected hunks failed: {}", exc)
            self.statusBar().showMessage(f"Stage hunks failed: {exc}", 5000)

    @Slot(object)
    def _on_unstage_selected_hunks(self, hunk_indices: list):
        """Unstage multiple selected hunks."""
        if not self._repo_path:
            return
        file_path = self._diff_viewer.current_file_path
        if not file_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            for idx in hunk_indices:
                engine.unstage_hunk(file_path, idx)
            self._refresh_status()
            self.statusBar().showMessage(
                f"Unstaged {len(hunk_indices)} hunk(s) from {file_path}", 3000
            )
        except Exception as exc:
            logger.error("Unstage selected hunks failed: {}", exc)
            self.statusBar().showMessage(f"Unstage hunks failed: {exc}", 5000)

    @Slot(object)
    def _on_discard_selected_hunks(self, hunk_indices: list):
        """Discard multiple selected hunks."""
        if not self._repo_path:
            return
        file_path = self._diff_viewer.current_file_path
        if not file_path:
            return
        if not self._confirm_destructive(
            f"Discard {len(hunk_indices)} selected hunk(s)? This cannot be undone."
        ):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            self._record_undo_snapshot(
                repo, "discard hunks", file_path or "working tree"
            )
            engine = StagingEngine(repo)
            for idx in hunk_indices:
                engine.discard_hunk(file_path, idx)
            self._refresh_status()
            self.statusBar().showMessage(
                f"Discarded {len(hunk_indices)} hunk(s) from {file_path}", 3000
            )
        except Exception as exc:
            logger.error("Discard selected hunks failed: {}", exc)
            self.statusBar().showMessage(f"Discard hunks failed: {exc}", 5000)

    @Slot()
    def _on_stage_all(self):
        """Stage all changes."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            engine.stage_all()
            self._refresh_status()
        except Exception as exc:
            logger.error("Stage all failed: {}", exc)

    @Slot()
    def _on_unstage_all(self):
        """Unstage all changes."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StagingEngine(repo)
            engine.unstage_all()
            self._refresh_status()
        except Exception as exc:
            logger.error("Unstage all failed: {}", exc)

    # ── Commit ───────────────────────────────────────────────────────

    @Slot(str, bool)
    def _on_commit(self, message: str, is_amend: bool):
        """Create a commit with the given message."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)

            def done(oid: str):
                self._commit_panel.clear_message()
                self._refresh_status()
                self.statusBar().showMessage(
                    f"{'Amended' if is_amend else 'Created'} commit {oid[:8]}",
                    5000,
                )
                logger.info("Commit {}: {}", oid[:8], message.split("\n")[0])

            self._start_commit(
                repo, message, amend=is_amend,
                undo_label="Amend commit" if is_amend else "Commit",
                undo_mode="soft", title="Commit Failed", done=done,
            )
        except Exception as exc:
            logger.error("Commit failed: {}", exc)
            QMessageBox.warning(self, "Commit Failed", str(exc))

    def _start_commit(
        self, repo: pygit2.Repository, message: str, *, undo_label: str,
        undo_mode: str, title: str, done, amend: bool = False,
    ):
        """Commit in the background: hooks and GPG can take a while."""
        if self._commit_running:
            return
        repo_path = self._repo_path
        try:
            undo = UndoEngine.record_head(repo, undo_label, reset_mode=undo_mode)
        except UndoError:
            undo = None

        def finish():
            self._commit_running = False
            self._commit_panel.set_busy(False)

        def succeeded(oid: str):
            finish()
            self._record_undo_for(repo_path, undo)
            if self._repo_path == repo_path:
                done(oid)
                return
            for state in self._tab_states:
                if state.get("repo_path") == repo_path:
                    state["commit_draft"] = ""  # Committed while in another tab

        def failed(error: str, _tb: str):
            finish()
            logger.error("{}: {}", title, error)
            QMessageBox.warning(self, title, error)
            # A hook may have changed files before it failed.
            if self._repo_path == repo_path:
                self._refresh_status()

        self._commit_running = True
        self._commit_panel.set_busy(True)
        self.statusBar().showMessage("Committing...")
        self._run_worker(
            CommitWorker(
                repo_path, message, amend=amend,
                gpg_sign=self._settings_mgr.gpg_sign_commits,
                gpg_key_id=self._settings_mgr.gpg_key_id,
            ),
            succeeded, failed,
        )

    def _run_worker(self, worker, done, failed):
        """Start *worker*, calling done/failed back on the UI thread."""
        from PySide6.QtCore import QThreadPool

        relay = WorkerRelay(done, failed, parent=self)
        worker.signals.finished.connect(relay.on_finished)
        worker.signals.error.connect(relay.on_error)
        QThreadPool.globalInstance().start(worker)

    @Slot(bool)
    def _on_amend_toggled(self, checked: bool):
        """Load HEAD commit message when amend is checked."""
        if not checked or not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            if repo.head_is_unborn:
                return
            head_commit = repo.head.peel(pygit2.Commit)
            self._commit_panel.set_amend_message(head_commit.message.rstrip())
        except Exception as exc:
            logger.debug("Could not load HEAD message for amend: {}", exc)

    # ── Undo last commit (legacy menu alias) ──────────────────────────

    @Slot()
    def _on_undo_last_commit(self):
        """Backward-compatible alias for universal undo."""
        self._on_universal_undo()

    # ── Error handling ───────────────────────────────────────────────

    @Slot(str, str)
    def _on_worker_error(self, message: str, traceback: str):
        """Handle errors from background workers."""
        logger.error("Worker error: {}", message)
        self._error_indicator.add_error(message, traceback)

    # ── Recent repositories ──────────────────────────────────────────

    def _add_recent_repo(self, path: str):
        """Add a path to the recent repositories list."""
        recent = list(self._settings_mgr.recent_repos)
        if path in recent:
            recent.remove(path)
        recent.insert(0, path)
        self._settings_mgr.recent_repos = recent[:20]
        self._update_recent_repos_menu()

    def _update_recent_repos_menu(self):
        """Rebuild the recent repositories submenu."""
        self._recent_menu.clear()
        recent = self._settings_mgr.recent_repos
        if not recent:
            action = QAction("(No recent repositories)", self)
            action.setEnabled(False)
            self._recent_menu.addAction(action)
            return

        for path in recent:
            name = os.path.basename(path)
            action = QAction(f"{name}  ({path})", self)
            action.setData(path)
            action.triggered.connect(
                lambda checked, p=path: self.open_repository(p)
            )
            self._recent_menu.addAction(action)

    def _sync_theme_menu(self):
        """Update theme menu label to match current theme."""
        from gitmgr.utils.theme import current_theme
        if current_theme() == "dark":
            self._theme_action.setText("Switch to &Light Theme")
        else:
            self._theme_action.setText("Switch to &Dark Theme")

    @Slot()
    def _on_toggle_theme(self):
        """Toggle between light and dark themes."""
        from gitmgr.utils.theme import toggle_theme

        new_theme = toggle_theme()
        if new_theme == "dark":
            self._theme_action.setText("Switch to &Light Theme")
        else:
            self._theme_action.setText("Switch to &Dark Theme")
        self.statusBar().showMessage(f"Theme: {new_theme}", 3000)

    # ── Image diff ────────────────────────────────────────────────────

    def _show_image_diff(self, file_path: str, is_staged: bool):
        """Show side-by-side image comparison for a binary image file."""
        try:
            repo = pygit2.Repository(self._repo_path)
            old_data = None
            new_data = None

            # Get the old version from HEAD tree
            if not repo.head_is_unborn:
                head_tree = repo.head.peel(pygit2.Tree)
                try:
                    entry = head_tree[file_path]
                    blob = repo.get(entry.id)
                    if isinstance(blob, pygit2.Blob):
                        old_data = blob.data
                except KeyError:
                    pass  # New file, no old version

            # Get the new version
            if is_staged:
                # New version is in the index
                try:
                    index_entry = repo.index[file_path]
                    blob = repo.get(index_entry.id)
                    if isinstance(blob, pygit2.Blob):
                        new_data = blob.data
                except (KeyError, ValueError):
                    pass
            else:
                # New version is on disk
                import os
                full_path = os.path.join(repo.workdir or "", file_path)
                if os.path.exists(full_path):
                    with open(full_path, "rb") as f:
                        new_data = f.read()

            self._image_diff_view.display_image_diff(
                file_path, old_data, new_data
            )
            self._right_stack.setCurrentIndex(3)  # Image diff view
        except Exception as exc:
            logger.error("Image diff failed: {}", exc)
            self.statusBar().showMessage(f"Image diff failed: {exc}", 5000)

    # ── Submodule operations ────────────────────────────────────────

    @Slot(str)
    def _on_submodule_update(self, name: str):
        """Update a submodule."""
        if not self._repo_path:
            return
        try:
            from gitmgr.core.submodule_ops import SubmoduleEngine
            repo = pygit2.Repository(self._repo_path)
            engine = SubmoduleEngine(repo)
            engine.update_submodule(name)
            self._refresh_sidebar()
            self.statusBar().showMessage(
                f"Updated submodule: {name}", 5000
            )
        except Exception as exc:
            logger.error("Submodule update failed: {}", exc)
            QMessageBox.warning(self, "Submodule Update Failed", str(exc))

    # ── Tower Polish 11 features ─────────────────────────────────────

    @Slot()
    def _on_clone_repository(self):
        """Show clone dialog."""
        from gitmgr.core.credentials import extract_host, is_ssh_authentication_error, is_ssh_url
        from gitmgr.views.clone_dialog import CloneDialog
        from gitmgr.views.connection_assistant_dialog import show_connection_assistant

        dialog = CloneDialog(parent=self)
        dialog.clone_completed.connect(self.open_repository)

        def _on_clone_auth_help(url: str, message: str):
            focus = "ssh" if is_ssh_authentication_error(message) or is_ssh_url(url) else "https"
            host = extract_host(url)
            verified = show_connection_assistant(
                self,
                host=host,
                remote_url=url,
                focus=focus,
            )
            if verified:
                dialog.retry_clone(preferred_ssh_key=self._resolve_ssh_key_for_url(url))

        dialog.connection_help_requested.connect(_on_clone_auth_help)
        dialog.exec()

    def _resolve_ssh_key_for_url(self, url: str) -> str | None:
        from gitmgr.core.credentials import extract_host, resolve_preferred_ssh_key

        return resolve_preferred_ssh_key(extract_host(url))

    @Slot()
    def _on_bookmark_current_repo(self):
        """Bookmark the currently open repository."""
        if not self._repo_path:
            self.statusBar().showMessage("No repository open", 3000)
            return
        from gitmgr.utils.settings import SettingsManager
        settings = SettingsManager()
        bookmarks = settings.bookmarked_repos
        if self._repo_path not in bookmarks:
            bookmarks.append(self._repo_path)
            settings.bookmarked_repos = bookmarks
            self._welcome_view.refresh_recents()
            self.statusBar().showMessage(
                f"Bookmarked: {os.path.basename(self._repo_path)}", 3000
            )
        else:
            self.statusBar().showMessage("Already bookmarked", 3000)

    @Slot(str)
    def _on_export_patch(self, oid: str):
        """Export a commit as a patch file."""
        if not self._repo:
            return
        try:
            from gitmgr.core.patch_ops import PatchEngine
            engine = PatchEngine(self._repo.pygit2_repo)
            patch_text = engine.create_patch(oid)

            default_name = f"{oid[:8]}.patch"
            path, _ = QFileDialog.getSaveFileName(
                self, "Export Patch", default_name,
                "Patch files (*.patch);;All files (*)",
            )
            if path:
                with open(path, "w") as f:
                    f.write(patch_text)
                self.statusBar().showMessage(f"Patch exported to {path}", 5000)
        except Exception as exc:
            logger.error("Patch export failed: {}", exc)
            QMessageBox.warning(self, "Export Failed", str(exc))

    @Slot()
    def _on_apply_patch(self):
        """Apply a patch file to the working directory."""
        if not self._repo:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Apply Patch", "",
            "Patch files (*.patch *.diff);;All files (*)",
        )
        if not path:
            return
        try:
            with open(path, "r") as f:
                patch_text = f.read()
            from gitmgr.core.patch_ops import PatchEngine
            engine = PatchEngine(self._repo.pygit2_repo)
            engine.apply_patch(patch_text)
            self._refresh_status()
            self.statusBar().showMessage("Patch applied", 5000)
        except Exception as exc:
            logger.error("Patch apply failed: {}", exc)
            QMessageBox.warning(self, "Apply Patch Failed", str(exc))

    @Slot(str)
    def _on_browse_commit_files(self, oid: str):
        """Show the revision browser for a commit."""
        if not self._repo:
            return
        self._revision_browser.set_commit(self._repo, oid)
        self._navigate_to_page(8)

    def _pick_external_tool(self, tool_kind: str) -> str:
        """Prompt the user to choose an external diff or merge tool."""
        from gitmgr.views.external_tool_dialog import ExternalToolDialog

        dialog = ExternalToolDialog(tool_kind, parent=self)
        if dialog.exec() != ExternalToolDialog.DialogCode.Accepted:
            return ""
        return dialog.selected_tool

    @Slot()
    def _on_external_diff(self):
        """Open the working-copy (or Compare Commits) diff in an external tool."""
        diff = self._diff_viewer.current_diff
        if self._compare_oids is not None and self._diff_viewer.is_read_only:
            self._open_external_diff(diff, compare=self._compare_oids)
        else:
            self._open_external_diff(diff, staged=self._diff_viewer.is_staged_view)

    @Slot()
    def _on_commit_external_diff(self):
        """Open the History panel's file diff in an external tool."""
        self._open_external_diff(
            self._commit_detail.diff_viewer.current_diff,
            commit_oid=self._commit_detail.current_oid or None,
        )

    def _open_external_diff(self, diff, *, staged: bool = False,
                            commit_oid: str | None = None,
                            compare: tuple[str, str] | None = None):
        """Show the two versions of a diffed file in the external diff tool."""
        from gitmgr.utils.settings import SettingsManager

        if not diff or not self._repo_path:
            self.statusBar().showMessage("Select a file first", 3000)
            return
        tool = SettingsManager().external_diff_tool
        if not tool:
            tool = self._pick_external_tool("diff")
            if not tool:
                return
        try:
            from gitmgr.core.external_tools import file_versions, launch_diff_tool

            versions = file_versions(
                pygit2.Repository(self._repo_path),
                diff.old_path, diff.new_path,
                staged=staged, commit_oid=commit_oid, compare=compare,
            )
            launched = launch_diff_tool(
                tool, versions.old_content, versions.new_content,
                old_label=versions.old_label, new_label=versions.new_label,
                file_name=versions.file_name,
            )
            watch_launch(self, launched, "External Diff Failed")
            self.statusBar().showMessage(f"Opened in {os.path.basename(tool)}", 3000)
        except Exception as exc:
            logger.error("External diff failed: {}", exc)
            QMessageBox.warning(self, "External Diff Failed", str(exc))

    @Slot(str)
    def _on_external_merge(self, file_path: str):
        """Open a conflict file in an external merge tool."""
        from gitmgr.utils.settings import SettingsManager
        tool = SettingsManager().external_merge_tool
        if not tool:
            tool = self._pick_external_tool("merge")
            if not tool:
                return
        if not self._repo_path:
            return
        # Find the conflict data
        conflict = None
        for c in self._conflict_view._conflicts:
            if c["path"] == file_path:
                conflict = c
                break
        if not conflict:
            return
        try:
            from gitmgr.core.exceptions import ExternalToolError
            from gitmgr.core.external_tools import launch_merge_tool
            output_path = os.path.join(self._repo_path, file_path)
            if os.path.realpath(output_path) != os.path.join(
                os.path.realpath(self._repo_path), file_path
            ):
                raise ExternalToolError(
                    f"{file_path} is a symbolic link, so a merge tool can't edit it"
                )
            launched = launch_merge_tool(
                tool,
                base_content=conflict.get("ancestor") or b"",
                ours_content=conflict.get("ours") or b"",
                theirs_content=conflict.get("theirs") or b"",
                output_path=output_path,
            )
            watch_launch(self, launched, "External Merge Failed")
            self.statusBar().showMessage(f"Opened in {tool}", 3000)
        except Exception as exc:
            logger.error("External merge failed: {}", exc)
            QMessageBox.warning(self, "External Merge Failed", str(exc))

    @Slot()
    def _on_force_push_with_lease(self):
        """Force push with lease after confirmation."""
        if not self._repo_path:
            return
        if not self._confirm_destructive(
            "Force push with lease will overwrite the remote branch,\n"
            "but only if no one else has pushed since your last fetch.\n\n"
            "Continue?"
        ):
            return

        from PySide6.QtCore import QThreadPool

        self._progress_widget.start("Force pushing (with lease)...")
        worker = PushWorker(
            self._repo_path, force_with_lease=True,
            preferred_ssh_key=self._resolve_ssh_key(),
        )
        worker.signals.progress.connect(self._progress_widget.update_progress)
        worker.signals.message.connect(self._progress_widget.update_message)
        worker.signals.finished.connect(self._progress_widget.on_finished)
        worker.signals.finished.connect(self._on_push_done)
        worker.signals.error.connect(self._progress_widget.on_error)
        worker.signals.error.connect(
            lambda msg, tb: self._on_remote_error(msg, tb, "force push")
        )
        self._progress_widget.cancelled.connect(worker.cancel)
        QThreadPool.globalInstance().start(worker)

    @Slot()
    def _on_delete_stale_branches(self):
        """Delete stale branches after confirmation."""
        if not self._repo:
            return
        try:
            from gitmgr.core.branch_ops import BranchEngine
            from gitmgr.utils.settings import SettingsManager
            repo = self._repo.pygit2_repo
            engine = BranchEngine(repo)
            days = SettingsManager().stale_branch_threshold_days
            head = self._repo.head_branch_name
            stale = engine.list_stale_branches(days=days, merged_into=head)

            if not stale:
                QMessageBox.information(
                    self, "No Stale Branches",
                    "No stale branches found.",
                )
                return

            names = [sb.branch.name for sb in stale]
            msg = (
                f"Delete {len(names)} stale branch(es)?\n\n"
                + "\n".join(
                    f"  - {sb.branch.name}" + ("" if sb.is_merged else "  (not merged)")
                    for sb in stale
                )
            )
            if not self._confirm_destructive(msg):
                return

            deleted = 0
            for name in names:
                try:
                    self._record_undo_entry(
                        UndoEngine.record_branch_delete(repo, name)
                    )
                    engine.delete_branch(name)
                    deleted += 1
                except Exception as exc:
                    logger.warning("Failed to delete stale branch {}: {}", name, exc)

            self._refresh_sidebar()
            self.statusBar().showMessage(
                f"Deleted {deleted} stale branch(es)", 5000
            )
        except Exception as exc:
            logger.error("Stale branch cleanup failed: {}", exc)
            QMessageBox.warning(self, "Cleanup Failed", str(exc))

    # ── Navigation history ────────────────────────────────────────────

    def _capture_nav_context(self) -> tuple[int, dict]:
        """Capture current view state for navigation."""
        return (self._center_stack.currentIndex(), {})

    def _push_navigation(self):
        """Push current state to back stack before navigating."""
        ctx = self._capture_nav_context()
        self._nav_back.append(ctx)
        self._nav_forward.clear()
        if len(self._nav_back) > 50:
            self._nav_back.pop(0)
        self._update_nav_actions()

    def _navigate_to_page(self, index: int):
        """Navigate to a center stack page, pushing to nav history."""
        current = self._center_stack.currentIndex()
        if current != index:
            self._push_navigation()
        self._center_stack.setCurrentIndex(index)
        self._apply_layout_for_center_page(index)

    @Slot()
    def _nav_go_back(self):
        """Go back in navigation history."""
        if not self._nav_back:
            return
        self._nav_forward.append(self._capture_nav_context())
        page_idx, ctx = self._nav_back.pop()
        self._center_stack.setCurrentIndex(page_idx)
        self._apply_layout_for_center_page(page_idx)
        self._update_nav_actions()

    @Slot()
    def _nav_go_forward(self):
        """Go forward in navigation history."""
        if not self._nav_forward:
            return
        self._nav_back.append(self._capture_nav_context())
        page_idx, ctx = self._nav_forward.pop()
        self._center_stack.setCurrentIndex(page_idx)
        self._apply_layout_for_center_page(page_idx)
        self._update_nav_actions()

    def _update_nav_actions(self):
        """Enable/disable back/forward buttons based on stack state."""
        self._back_action.setEnabled(bool(self._nav_back))
        self._forward_action.setEnabled(bool(self._nav_forward))

    # ── C4/C5/C6/C7: Navigation & history signal handlers ─────────────

    @Slot(str)
    def _on_reveal_in_history(self, path: str):
        """Switch to history view filtered by file."""
        self._navigate_to_page(1)
        self._history_view.set_file_filter(path)
        # Load file-filtered history
        if self._repo_path:
            from PySide6.QtCore import QThreadPool
            worker = LogWorker(self._repo_path, file_filter=path)
            worker.signals.finished.connect(self._on_history_loaded)
            worker.signals.error.connect(self._on_worker_error)
            QThreadPool.globalInstance().start(worker)

    @Slot(str)
    def _on_show_branch_in_history(self, branch_name: str):
        """Switch to history and scroll to tip of branch."""
        self._navigate_to_page(1)
        # Find the branch ref and try to select its commit
        if self._repo:
            try:
                branch = self._repo._repo.branches[branch_name]
                oid = str(branch.target)
                self._history_view.select_commit_by_oid(oid)
            except (KeyError, Exception):
                pass

    @Slot(str)
    def _on_checkout_file_from_commit(self, commit_oid: str):
        """Show dialog to select a file to checkout from a commit."""
        if not self._repo:
            return
        from PySide6.QtWidgets import QInputDialog
        # Get list of files in the commit
        try:
            import pygit2 as _pygit2
            commit = self._repo._repo.get(commit_oid)
            if not commit:
                return
            tree = commit.peel(_pygit2.Tree)
            files = []

            def walk(t, prefix=""):
                for entry in t:
                    path = f"{prefix}/{entry.name}" if prefix else entry.name
                    obj = self._repo._repo.get(entry.id)
                    if obj.type == _pygit2.GIT_OBJECT_TREE:
                        walk(obj, path)
                    else:
                        files.append(path)
            walk(tree)
            if not files:
                return
            file_path, ok = QInputDialog.getItem(
                self, "Checkout File",
                "Select file to checkout:",
                sorted(files), 0, False,
            )
            if ok and file_path:
                staging = StagingEngine(self._repo._repo)
                staging.checkout_file_at_commit(file_path, commit_oid)
                self._refresh_status()
                self.statusBar().showMessage(
                    f"Checked out {file_path} from {commit_oid[:8]}", 5000,
                )
        except Exception as e:
            QMessageBox.warning(self, "Error", str(e))

    @Slot(str)
    def _on_export_zip(self, commit_oid: str):
        """Export a commit as ZIP archive."""
        if not self._repo:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export as ZIP", "", "ZIP Archives (*.zip)",
        )
        if path:
            try:
                self._repo.export_archive(commit_oid, path)
                self.statusBar().showMessage(
                    f"Exported archive to {path}", 5000,
                )
            except Exception as e:
                QMessageBox.warning(self, "Export Error", str(e))

    @Slot(str)
    def _on_tag_export_zip(self, tag_name: str):
        """Export a tag as ZIP archive."""
        if not self._repo:
            return
        try:
            ref = self._repo._repo.references.get(f"refs/tags/{tag_name}")
            if ref:
                target = ref.peel(pygit2.Commit)
                self._on_export_zip(str(target.id))
        except Exception as e:
            QMessageBox.warning(self, "Export Error", str(e))

    # ── Sync (pull + push) ─────────────────────────────────────────────

    @Slot()
    def _on_sync(self):
        """Pull then push in one operation."""
        if not self._repo_path:
            return

        from PySide6.QtCore import QThreadPool
        from gitmgr.workers.sync_worker import SyncWorker

        self._progress_widget.start("Syncing...")
        worker = SyncWorker(
            self._repo_path,
            "origin",
            preferred_ssh_key=self._resolve_ssh_key(),
        )
        worker.signals.progress.connect(self._progress_widget.update_progress)
        worker.signals.message.connect(self._progress_widget.update_message)
        worker.signals.finished.connect(self._progress_widget.on_finished)
        worker.signals.finished.connect(self._on_sync_complete)
        worker.signals.error.connect(self._progress_widget.on_error)
        worker.signals.error.connect(
            lambda msg, tb: self._on_remote_error(msg, tb, "sync")
        )
        self._progress_widget.cancelled.connect(worker.cancel)
        QThreadPool.globalInstance().start(worker)

    @Slot(object)
    def _on_sync_complete(self, result: dict):
        """Handle sync worker completion."""
        if result.get("phase") == "complete":
            pull = result.get("pull", {})
            merge = pull.get("merge", "ok")
            self.statusBar().showMessage(f"Sync complete ({merge})", 5000)
        elif result.get("phase") == "pull":
            merge_result = result.get("result", {}).get("merge", "unknown")
            if merge_result == "conflicts":
                self._open_conflict_wizard(True)
                self.statusBar().showMessage(
                    "Sync stopped: resolve pull conflicts to continue", 5000
                )
            else:
                self.statusBar().showMessage(
                    f"Sync stopped during pull: {merge_result}", 5000
                )
        self._refresh_status()
        self._refresh_history()
        self._refresh_sidebar()
        self._update_sync_indicators()

    # ── Branch rename ────────────────────────────────────────────────

    @Slot(str)
    def _on_rename_branch(self, old_name: str):
        """Show dialog to rename a branch."""
        from PySide6.QtWidgets import QInputDialog

        new_name, ok = QInputDialog.getText(
            self, "Rename Branch",
            f"New name for '{old_name}':",
            text=old_name,
        )
        if ok and new_name and new_name != old_name:
            try:
                from gitmgr.core.branch_ops import BranchEngine
                repo = pygit2.Repository(self._repo_path)
                engine = BranchEngine(repo)
                engine.rename_branch(old_name, new_name)
                self._refresh_sidebar()
                self.statusBar().showMessage(
                    f"Renamed '{old_name}' to '{new_name}'", 5000
                )
            except Exception as e:
                QMessageBox.warning(self, "Rename Failed", str(e))

    # ── Drag-and-drop branch merge ───────────────────────────────────

    @Slot(str, str)
    def _on_merge_branch_drag(self, source: str, target: str):
        """Handle drag-and-drop merge request from sidebar."""
        reply = QMessageBox.question(
            self,
            "Merge Branch",
            f"Merge '{source}' into '{target}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            # Checkout target first, then merge source
            try:
                self._on_checkout_branch(target)
                self._on_merge_branch(source)
            except Exception as e:
                QMessageBox.warning(self, "Merge Failed", str(e))

    # ── TP14: Revert & Reset ─────────────────────────────────────────

    @Slot(str)
    def _on_revert_commit(self, oid: str):
        """Revert a commit."""
        if not self._repo_path:
            return
        if not self._confirm_destructive(
            f"Revert commit {oid[:8]}? This will create a new revert commit."
        ):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            self._record_undo_head(
                repo, f"Revert {oid[:8]}", reset_mode="mixed"
            )
            engine = CommitEngine(repo)
            new_oid = engine.revert_commit(oid)
            self._refresh_status()
            self._refresh_history()
            self.statusBar().showMessage(
                f"Reverted {oid[:8]} -> {new_oid[:8]}", 3000
            )
        except Exception as exc:
            logger.error("Revert failed: {}", exc)
            QMessageBox.warning(self, "Revert Failed", str(exc))

    @Slot(str, str)
    def _on_reset_to_commit(self, oid: str, mode: str):
        """Reset HEAD to a commit."""
        if not self._repo_path:
            return
        if mode == "hard":
            if not self._confirm_destructive(
                f"Hard reset will discard ALL uncommitted changes.\n\n"
                f"Reset to {oid[:8]}?"
            ):
                return
        elif not self._confirm_destructive(
            f"Reset ({mode}) to {oid[:8]}?"
        ):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            self._record_undo_head(
                repo, f"Reset ({mode}) to {oid[:8]}", reset_mode=mode
            )
            engine = CommitEngine(repo)
            engine.reset_to_commit(oid, mode)
            self._refresh_status()
            self._refresh_history()
            self._refresh_sidebar()
            self.statusBar().showMessage(
                f"Reset ({mode}) to {oid[:8]}", 3000
            )
        except Exception as exc:
            logger.error("Reset failed: {}", exc)
            QMessageBox.warning(self, "Reset Failed", str(exc))

    @Slot(str)
    def _on_create_branch_at_commit(self, oid: str):
        """Create a new branch at the given commit from history view."""
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(
            self, "Create Branch", "Branch name:", text=""
        )
        if not ok or not name.strip():
            return
        try:
            from gitmgr.core.branch_ops import BranchEngine
            repo = pygit2.Repository(self._repo_path)
            engine = BranchEngine(repo)
            engine.create_branch(name.strip(), target_oid=oid)
            self._refresh_sidebar()
            self.statusBar().showMessage(
                f"Created branch '{name.strip()}' at {oid[:8]}", 5000
            )
        except Exception as exc:
            logger.error("Create branch at commit failed: {}", exc)
            QMessageBox.warning(self, "Create Branch Failed", str(exc))

    @Slot(str)
    def _on_create_tag_at_commit(self, oid: str):
        """Create a new tag at the given commit from history view."""
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(
            self, "Create Tag", "Tag name:", text=""
        )
        if not ok or not name.strip():
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = TagEngine(repo)
            engine.create_lightweight(name.strip(), target_oid=oid)
            self._refresh_sidebar()
            self._refresh_history()
            self.statusBar().showMessage(
                f"Created tag '{name.strip()}' at {oid[:8]}", 5000
            )
        except Exception as exc:
            logger.error("Create tag at commit failed: {}", exc)
            QMessageBox.warning(self, "Create Tag Failed", str(exc))

    # ── TP14: Remote Management ───────────────────────────────────────

    @Slot(str, str)
    def _on_add_remote(self, name: str, url: str):
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = RemoteEngine(repo)
            engine.add_remote(name, url)
            self._refresh_sidebar()
            self.statusBar().showMessage(f"Added remote: {name}", 3000)
        except Exception as exc:
            logger.error("Add remote failed: {}", exc)
            QMessageBox.warning(self, "Add Remote Failed", str(exc))

    @Slot(str, str)
    def _on_edit_remote(self, name: str, new_url: str):
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = RemoteEngine(repo)
            engine.edit_remote_url(name, new_url)
            self._refresh_sidebar()
            self.statusBar().showMessage(f"Updated remote: {name}", 3000)
        except Exception as exc:
            logger.error("Edit remote failed: {}", exc)
            QMessageBox.warning(self, "Edit Remote Failed", str(exc))

    @Slot(str)
    def _on_remove_remote(self, name: str):
        if not self._repo_path:
            return
        if not self._confirm_destructive(f"Remove remote '{name}'?"):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = RemoteEngine(repo)
            engine.remove_remote(name)
            self._refresh_sidebar()
            self.statusBar().showMessage(f"Removed remote: {name}", 3000)
        except Exception as exc:
            logger.error("Remove remote failed: {}", exc)
            QMessageBox.warning(self, "Remove Remote Failed", str(exc))

    @Slot(str, str)
    def _on_delete_remote_branch(self, remote_name: str, branch_name: str):
        if not self._repo_path:
            return
        if not self._confirm_destructive(
            f"Delete '{branch_name}' from '{remote_name}'?"
        ):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = RemoteEngine(repo)
            engine.delete_remote_branch(remote_name, branch_name)
            self._refresh_sidebar()
            self.statusBar().showMessage(
                f"Deleted {remote_name}/{branch_name}", 3000
            )
        except Exception as exc:
            logger.error("Delete remote branch failed: {}", exc)
            QMessageBox.warning(self, "Delete Remote Branch Failed", str(exc))

    @Slot(str)
    def _on_prune_remote(self, remote_name: str):
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = RemoteEngine(repo)
            engine.prune_remote(remote_name)
            self._refresh_sidebar()
            self.statusBar().showMessage(
                f"Pruned remote: {remote_name}", 3000
            )
        except Exception as exc:
            logger.error("Prune remote failed: {}", exc)
            QMessageBox.warning(self, "Prune Failed", str(exc))

    # ── TP14: Compare Commits ─────────────────────────────────────────

    @Slot(str, str)
    def _on_compare_commits(self, oid_a: str, oid_b: str):
        """Show diff between two commits."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            from gitmgr.core.diff_engine import DiffEngine
            engine = DiffEngine(repo)
            diffs = engine.diff_between_commits(oid_a, oid_b)
            if diffs:
                self._diff_viewer.set_read_only(True)
                self._compare_oids = (oid_a, oid_b)
                self._diff_viewer.display_diff(diffs[0], is_staged=False)
            self.statusBar().showMessage(
                f"Comparing {oid_a[:8]}..{oid_b[:8]} ({len(diffs)} files)", 3000
            )
        except Exception as exc:
            logger.error("Compare commits failed: {}", exc)
            QMessageBox.warning(self, "Compare Failed", str(exc))

    # ── TP14: Blame Navigate ──────────────────────────────────────────

    @Slot(str)
    def _on_blame_reveal_commit(self, oid: str):
        """Switch to history view and reveal a commit from blame."""
        self._navigate_to_page(1)  # History page
        self._history_view.select_commit_by_oid(oid)

    # ── TP14: Search (Grep + Pickaxe) ────────────────────────────────

    @Slot()
    def _on_show_grep_panel(self):
        """Show the grep search panel."""
        self._navigate_to_page(9)
        self._grep_panel._search_input.setFocus()

    @Slot(str, bool)
    def _on_grep_search(self, pattern: str, case_sensitive: bool):
        """Run git grep and display results."""
        if not self._repo_path:
            return
        try:
            from gitmgr.core.search_ops import SearchEngine
            engine = SearchEngine(self._repo_path)
            results = engine.grep(pattern, case_sensitive=case_sensitive)
            self._grep_panel.display_results(results)
        except Exception as exc:
            logger.error("Grep failed: {}", exc)
            QMessageBox.warning(self, "Search Failed", str(exc))

    @Slot(str, int)
    def _on_grep_result_selected(self, path: str, line_number: int):
        """Handle click on a grep result."""
        self.statusBar().showMessage(f"{path}:{line_number}", 3000)

    @Slot(str)
    def _on_pickaxe_search(self, text: str):
        """Run pickaxe search and show results in history."""
        if not self._repo_path:
            return
        try:
            from gitmgr.core.search_ops import SearchEngine
            engine = SearchEngine(self._repo_path)
            results = engine.pickaxe(text)
            self.statusBar().showMessage(
                f"Pickaxe: {len(results)} commits found for '{text}'", 5000
            )
        except Exception as exc:
            logger.error("Pickaxe search failed: {}", exc)
            QMessageBox.warning(self, "Search Failed", str(exc))

    # ── TP14: Terminal ────────────────────────────────────────────────

    @Slot()
    def _on_open_terminal(self):
        """Open a terminal at the repo root."""
        if not self._repo_path:
            return
        try:
            from gitmgr.core.terminal_ops import open_terminal
            watch_launch(self, open_terminal(self._repo_path), "Terminal Error")
            self.statusBar().showMessage("Opened terminal", 2000)
        except Exception as exc:
            logger.error("Open terminal failed: {}", exc)
            QMessageBox.warning(self, "Terminal Error", str(exc))

    @Slot()
    def _on_show_git_config(self):
        """Show the user's effective Git configuration."""
        try:
            from gitmgr.core.git_config_ops import collect_git_config_info
            from gitmgr.views.git_config_dialog import GitConfigDialog

            info = collect_git_config_info(self._repo_path)
            dialog = GitConfigDialog(info, parent=self)
            dialog.exec()
        except Exception as exc:
            logger.error("Git config lookup failed: {}", exc)
            QMessageBox.warning(self, "Git Config Error", str(exc))

    @Slot()
    def _on_check_for_updates(self):
        """Help ▸ Check for Updates: ask GitHub for the latest release."""
        from gitmgr.views.update_manager import get_update_manager

        get_update_manager().check(self, manual=True)

    @Slot()
    def _on_about(self):
        """Show about dialog."""
        QMessageBox.about(
            self,
            f"About {APP_NAME}",
            f"{APP_NAME} {APP_VERSION}\n\n"
            "A cross-platform Git repository manager\n"
            "inspired by Git Tower.\n\n"
            "Built with PySide6 and pygit2.",
        )

    # ── TP15: Diff Viewer Options ────────────────────────────────────

    @Slot(bool)
    def _on_diff_whitespace_toggled(self, ignore: bool):
        """Handle whitespace toggle in diff viewer."""
        self._diff_ignore_ws = ignore
        self._settings_mgr.diff_ignore_whitespace = ignore
        self._refresh_current_diff()

    @Slot(int)
    def _on_diff_context_changed(self, lines: int):
        """Handle context lines change in diff viewer."""
        self._diff_context_lines = lines
        self._settings_mgr.diff_context_lines = lines
        self._refresh_current_diff()

    @Slot(bool)
    def _on_diff_word_wrap_toggled(self, wrap: bool):
        """Handle word wrap toggle in diff viewer."""
        self._settings_mgr.diff_word_wrap = wrap

    @Slot(bool)
    def _on_diff_split_mode_changed(self, split: bool):
        """Handle unified/split mode toggle in diff viewer."""
        self._settings_mgr.diff_mode = (
            "side_by_side" if split else "unified"
        )

    def _refresh_current_diff(self):
        """Re-run the current diff with updated options."""
        if not self._repo_path or not self._current_diff_file:
            return
        if self._current_diff_source in ("unstaged", "staged"):
            from PySide6.QtCore import QThreadPool
            worker = DiffWorker(
                self._repo_path, self._current_diff_file,
                is_staged=(self._current_diff_source == "staged"),
                ignore_whitespace=self._diff_ignore_ws,
                context_lines=self._diff_context_lines,
            )
            worker.signals.finished.connect(self._on_diff_loaded)
            worker.signals.error.connect(self._on_worker_error)
            QThreadPool.globalInstance().start(worker)

    # ── TP15: Set Branch Upstream ────────────────────────────────────

    @Slot(str, str)
    def _on_set_branch_upstream(self, branch_name: str, upstream_ref: str):
        """Set or clear upstream for a branch."""
        if not self._repo_path:
            return
        try:
            from gitmgr.core.branch_ops import BranchEngine
            repo = pygit2.Repository(self._repo_path)
            engine = BranchEngine(repo)
            engine.set_upstream(branch_name, upstream_ref)
            self._refresh_sidebar()
            if upstream_ref:
                self.statusBar().showMessage(
                    f"Set upstream for '{branch_name}' to '{upstream_ref}'", 5000
                )
            else:
                self.statusBar().showMessage(
                    f"Cleared upstream for '{branch_name}'", 5000
                )
        except Exception as exc:
            logger.error("Set upstream failed: {}", exc)
            QMessageBox.warning(self, "Set Upstream Failed", str(exc))

    # ── TP15: Push Tag to Remote ─────────────────────────────────────

    @Slot(str, str)
    def _on_push_tag(self, tag_name: str, remote_name: str):
        """Push a tag to a remote."""
        if not self._repo_path:
            return
        try:
            import subprocess
            subprocess_env.run(
                ["git", "push", "--", remote_name, f"refs/tags/{tag_name}"],
                cwd=self._repo_path,
                capture_output=True, text=True, check=True,
            )
            self.statusBar().showMessage(
                f"Pushed tag '{tag_name}' to '{remote_name}'", 5000
            )
        except subprocess.CalledProcessError as exc:
            logger.error("Push tag failed: {}", exc.stderr)
            QMessageBox.warning(
                self, "Push Tag Failed", exc.stderr.strip() or str(exc)
            )

    # ── TP15: Checkout Remote Branch ─────────────────────────────────

    @Slot(str)
    def _on_checkout_remote_branch(self, remote_ref: str):
        """Checkout a remote branch as a new local branch."""
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        # Default local name: strip remote prefix (e.g. "origin/feature" -> "feature")
        parts = remote_ref.split("/", 1)
        default_name = parts[1] if len(parts) > 1 else remote_ref
        local_name, ok = QInputDialog.getText(
            self, "Checkout Remote Branch",
            f"Local branch name for '{remote_ref}':",
            text=default_name,
        )
        if not ok or not local_name.strip():
            return
        try:
            from gitmgr.core.branch_ops import BranchEngine
            repo = pygit2.Repository(self._repo_path)
            engine = BranchEngine(repo)
            engine.checkout_remote_branch(remote_ref, local_name.strip())
            self._repo = GitRepository(self._repo_path)
            self._refresh_sidebar()
            self._refresh_status()
            self._refresh_history()
            self._update_window_for_repo()
            self.statusBar().showMessage(
                f"Checked out '{remote_ref}' as '{local_name.strip()}'", 5000
            )
        except Exception as exc:
            logger.error("Checkout remote branch failed: {}", exc)
            QMessageBox.warning(self, "Checkout Failed", str(exc))

    # ── TP15: Branch from Stash ──────────────────────────────────────

    @Slot(int, str)
    def _on_stash_branch(self, stash_index: int, branch_name: str):
        """Create a branch from a stash entry."""
        if not self._repo_path:
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            engine = StashEngine(repo)
            engine.branch_from_stash(stash_index, branch_name)
            self._repo = GitRepository(self._repo_path)
            self._refresh_sidebar()
            self._refresh_status()
            self._refresh_history()
            self._update_window_for_repo()
            self.statusBar().showMessage(
                f"Created branch '{branch_name}' from stash@{{{stash_index}}}", 5000
            )
        except Exception as exc:
            logger.error("Branch from stash failed: {}", exc)
            QMessageBox.warning(self, "Branch from Stash Failed", str(exc))

    # ── TP15: History Filter Cleared ─────────────────────────────────

    @Slot()
    def _on_history_filter_cleared(self):
        """Reload full history when file filter is cleared."""
        self._refresh_history()

    # ── TP15: Repository Statistics ──────────────────────────────────

    @Slot()
    def _on_show_statistics(self):
        """Show repository statistics dialog."""
        if not self._repo_path:
            return
        try:
            from gitmgr.core.stats_ops import StatsEngine
            from gitmgr.views.repo_stats_dialog import RepoStatsDialog
            repo = pygit2.Repository(self._repo_path)
            engine = StatsEngine(repo)
            stats = engine.compute_stats()
            dialog = RepoStatsDialog(stats, parent=self)
            dialog.exec()
        except Exception as exc:
            logger.error("Statistics failed: {}", exc)
            QMessageBox.warning(self, "Statistics Error", str(exc))

    # ── TP15: Discard All Changes ────────────────────────────────────

    @Slot()
    def _on_discard_all_changes(self):
        """Discard all uncommitted changes after confirmation."""
        if not self._repo_path:
            return
        if not self._confirm_destructive(
            "This will discard ALL uncommitted changes in working copy.\n\n"
            "This cannot be undone. Continue?"
        ):
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            self._record_undo_snapshot(repo, "discard all", "working copy")
            repo.checkout_head(
                strategy=pygit2.GIT_CHECKOUT_FORCE
            )
            self._refresh_status()
            self.statusBar().showMessage("Discarded all changes", 3000)
        except Exception as exc:
            logger.error("Discard all failed: {}", exc)
            QMessageBox.warning(self, "Discard Failed", str(exc))

    # ── TP15: Open in External Editor ────────────────────────────────

    @Slot()
    def _on_open_in_editor(self):
        """Open the currently selected file in an external editor."""
        if not self._repo_path:
            return
        selected = self._working_copy.get_selected_file()
        if not selected:
            self.statusBar().showMessage("No file selected", 2000)
            return
        try:
            from gitmgr.core.editor_ops import open_in_editor
            full_path = os.path.join(self._repo_path, selected)
            editor = self._settings_mgr.external_editor or None
            watch_launch(
                self, open_in_editor(full_path, editor=editor), "Editor Error"
            )
            self.statusBar().showMessage(f"Opened {selected} in editor", 2000)
        except RuntimeError as exc:
            QMessageBox.warning(self, "Editor Error", str(exc))

    # ── TP16: Confirm Destructive Operations ─────────────────────────

    def _configure_auto_fetch_timer(self):
        """Apply auto-fetch interval from settings and start/stop the timer."""
        interval = self._settings_mgr.auto_fetch_interval_seconds
        if interval > 0 and self._repo_path:
            self._auto_fetch_timer.setInterval(interval * 1000)
            self._auto_fetch_timer.start()
        else:
            self._auto_fetch_timer.stop()

    # ── Universal undo ────────────────────────────────────────────────

    def _undo_stack(self) -> UndoStack:
        """Return the undo stack for the active repository tab."""
        if (
            self._current_tab_index < 0
            or self._current_tab_index >= len(self._tab_states)
        ):
            return self._empty_undo_stack
        state = self._tab_states[self._current_tab_index]
        if "undo_stack" not in state:
            state["undo_stack"] = UndoStack()
        return state["undo_stack"]

    def _record_undo_entry(self, entry) -> None:
        if self._undo_guard or not self._repo_path:
            return
        self._undo_stack().record(entry)
        self._update_undo_action()

    def _record_undo_for(self, repo_path: str, entry) -> None:
        """Record *entry* for a repository that may no longer be the active tab."""
        if entry is None:
            return
        if self._repo_path == repo_path:
            self._record_undo_entry(entry)
            return
        for state in self._tab_states:
            if state.get("repo_path") == repo_path:
                state.setdefault("undo_stack", UndoStack()).record(entry)
                return

    def _record_undo_head(
        self, repo: pygit2.Repository, description: str, *, reset_mode: str = "mixed"
    ) -> None:
        try:
            self._record_undo_entry(
                UndoEngine.record_head(repo, description, reset_mode=reset_mode)
            )
        except UndoError:
            pass

    def _record_undo_snapshot(
        self, repo: pygit2.Repository, operation: str, message: str = ""
    ) -> None:
        try:
            self._record_undo_entry(
                UndoEngine.record_snapshot(repo, operation, message)
            )
        except UndoError as exc:
            logger.debug("Could not record undo snapshot: {}", exc)

    def _update_undo_action(self) -> None:
        stack = self._undo_stack()
        enabled = bool(self._repo_path) and stack.can_undo()
        self._undo_commit_action.setEnabled(enabled)
        if enabled and stack.peek() is not None:
            desc = stack.peek().description
            self._undo_commit_action.setText(f"&Undo {desc}")
            self._undo_commit_action.setToolTip(f"Undo: {desc}")
        else:
            self._undo_commit_action.setText("&Undo")
            self._undo_commit_action.setToolTip("Undo last Git operation")

    @Slot()
    def _on_universal_undo(self) -> None:
        """Undo the most recent recorded Git operation (Ctrl+Z)."""
        if not self._repo_path or not self._undo_stack().can_undo():
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            self._undo_guard = True
            message = UndoEngine.apply_undo(repo, self._undo_stack())
            self._refresh_status()
            self._refresh_history()
            self._refresh_sidebar()
            self._update_window_for_repo()
            self.statusBar().showMessage(message, 5000)
        except UndoError as exc:
            logger.error("Undo failed: {}", exc)
            QMessageBox.warning(self, "Undo Failed", str(exc))
        finally:
            self._undo_guard = False
            self._update_undo_action()

    def _confirm_destructive(self, message: str) -> bool:
        """Show a confirmation dialog for destructive operations.

        Returns True if the user confirms, False otherwise.
        Skips the dialog if the setting is disabled.
        """
        if not self._settings_mgr.confirm_destructive_ops:
            return True
        reply = QMessageBox.warning(
            self,
            "Confirm Destructive Operation",
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return reply == QMessageBox.StandardButton.Yes

    # ── TP16: Network Error Retry ────────────────────────────────────

    def _show_network_error(
        self, operation: str, error: str, retry_callback
    ):
        """Show a dialog for network errors with a Retry button."""
        msg_box = QMessageBox(self)
        msg_box.setIcon(QMessageBox.Icon.Warning)
        msg_box.setWindowTitle(f"{operation.title()} Failed")
        msg_box.setText(f"The {operation} operation failed.")
        msg_box.setInformativeText(error)
        retry_btn = msg_box.addButton("Retry", QMessageBox.ButtonRole.AcceptRole)
        msg_box.addButton(QMessageBox.StandardButton.Cancel)
        msg_box.exec()
        if msg_box.clickedButton() == retry_btn:
            retry_callback()

    # ── TP17-A1: Repository State Badge ─────────────────────────────

    def _update_repo_state_badge(self):
        """Show or hide the repository state badge (merge, rebase, etc.)."""
        if not hasattr(self, "_repo_state_label"):
            return
        if not self._repo:
            self._repo_state_label.hide()
            return
        from gitmgr.core.datatypes import RepositoryState
        state = self._repo.state
        if state == RepositoryState.NORMAL:
            self._repo_state_label.hide()
            return

        state_styles = {
            RepositoryState.MERGE: ("#e67e22", "MERGING"),
            RepositoryState.REBASE: ("#8e44ad", "REBASING"),
            RepositoryState.REBASE_INTERACTIVE: ("#8e44ad", "REBASING"),
            RepositoryState.REBASE_MERGE: ("#8e44ad", "REBASING"),
            RepositoryState.CHERRYPICK: ("#2980b9", "CHERRY-PICKING"),
            RepositoryState.REVERT: ("#c0392b", "REVERTING"),
            RepositoryState.BISECT: ("#c0392b", "BISECTING"),
        }
        color, text = state_styles.get(state, ("#e67e22", state.name))
        self._repo_state_label.setText(f"  {text}  ")
        self._repo_state_label.setStyleSheet(
            f"background-color: {color}; color: white; padding: 2px 8px; "
            "border-radius: 3px; font-weight: bold; font-size: 11px;"
        )
        if state == RepositoryState.MERGE:
            self._repo_state_label.setCursor(Qt.CursorShape.PointingHandCursor)
            self._repo_state_label.setToolTip("Click to open the conflict wizard")
        else:
            self._repo_state_label.setCursor(Qt.CursorShape.ArrowCursor)
            self._repo_state_label.setToolTip("")
        self._repo_state_label.show()

    def eventFilter(self, obj, event):
        """Handle clicks on the repository state badge."""
        if (
            obj is self._repo_state_label
            and event.type() == QEvent.Type.MouseButtonRelease
            and self._repo
        ):
            from gitmgr.core.datatypes import RepositoryState

            if self._repo.state == RepositoryState.MERGE:
                self._open_conflict_wizard(True)
                return True
        return super().eventFilter(obj, event)

    # ── TP16: Detached HEAD Banner ───────────────────────────────────

    def _check_detached_head(self):
        """Show or hide the detached HEAD banner."""
        if not hasattr(self, "_detached_banner"):
            return
        if not self._repo:
            self._detached_banner.hide()
            return
        try:
            repo = pygit2.Repository(self._repo_path)
            if repo.head_is_detached:
                short_sha = str(repo.head.target)[:8]
                self._detached_banner_label.setText(
                    f"HEAD is detached at {short_sha}. "
                    "Commits won't belong to any branch."
                )
                self._detached_banner.show()
            else:
                self._detached_banner.hide()
        except Exception:
            self._detached_banner.hide()

    @Slot()
    def _on_detached_create_branch(self):
        """Create a branch from the detached HEAD."""
        if not self._repo_path:
            return
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(
            self, "Create Branch",
            "Branch name for detached HEAD:",
        )
        if not ok or not name.strip():
            return
        try:
            from gitmgr.core.branch_ops import BranchEngine
            repo = pygit2.Repository(self._repo_path)
            engine = BranchEngine(repo)
            engine.create_branch(name.strip(), str(repo.head.target))
            engine.checkout_branch(name.strip())
            self._repo = GitRepository(self._repo_path)
            self._refresh_sidebar()
            self._refresh_status()
            self._update_window_for_repo()
            self._check_detached_head()
            self.statusBar().showMessage(
                f"Created and checked out branch '{name.strip()}'", 5000
            )
        except Exception as exc:
            logger.error("Create branch from detached HEAD failed: {}", exc)
            QMessageBox.warning(self, "Create Branch Failed", str(exc))

    # ── TP16: Worktree Sidebar Handlers ──────────────────────────────

    @Slot(str)
    def _on_worktree_open(self, worktree_path: str):
        """Open a worktree in a new window."""
        if self._app and hasattr(self._app, "open_new_window"):
            self._app.open_new_window(worktree_path)
        else:
            new_win = MainWindow(app=self._app)
            new_win.open_repository(worktree_path)
            new_win.show()

    @Slot(str)
    def _on_worktree_remove(self, worktree_path: str):
        """Remove a worktree after confirmation."""
        if not self._confirm_destructive(
            f"Remove worktree at '{worktree_path}'?\n\n"
            "Any uncommitted changes in the worktree will be lost."
        ):
            return
        try:
            from gitmgr.core.worktree_ops import WorktreeEngine
            repo = pygit2.Repository(self._repo_path)
            engine = WorktreeEngine(repo)
            engine.remove_worktree(worktree_path)
            self._refresh_sidebar()
            self.statusBar().showMessage(
                f"Removed worktree: {worktree_path}", 5000
            )
        except Exception as exc:
            logger.error("Remove worktree failed: {}", exc)
            QMessageBox.warning(self, "Remove Worktree Failed", str(exc))

    # ── TP16: Submodule Deinit / Recursive Update ────────────────────

    @Slot(str)
    def _on_submodule_deinit(self, name: str):
        """Deinit a submodule."""
        if not self._confirm_destructive(
            f"Deinit submodule '{name}'?\n\n"
            "The submodule working directory will be removed."
        ):
            return
        try:
            from gitmgr.core.submodule_ops import SubmoduleEngine
            repo = pygit2.Repository(self._repo_path)
            engine = SubmoduleEngine(repo)
            engine.deinit_submodule(name)
            self._refresh_sidebar()
            self.statusBar().showMessage(
                f"Deinited submodule: {name}", 5000
            )
        except Exception as exc:
            logger.error("Submodule deinit failed: {}", exc)
            QMessageBox.warning(self, "Deinit Failed", str(exc))

    @Slot(str)
    def _on_submodule_recursive_update(self, name: str):
        """Recursively update a submodule."""
        try:
            from gitmgr.core.submodule_ops import SubmoduleEngine
            repo = pygit2.Repository(self._repo_path)
            engine = SubmoduleEngine(repo)
            engine.update_submodule(name, recursive=True)
            self._refresh_sidebar()
            self.statusBar().showMessage(
                f"Recursively updated submodule: {name}", 5000
            )
        except Exception as exc:
            logger.error("Submodule recursive update failed: {}", exc)
            QMessageBox.warning(self, "Update Failed", str(exc))

    # ── TP16: Open on GitHub/GitLab ──────────────────────────────────

    def _get_web_repo_info(self):
        """Parse remote URL for web link generation."""
        if not self._repo:
            return None
        try:
            from gitmgr.core.remote_url_parser import parse_remote_url
            remotes = self._repo.list_remotes()
            if remotes:
                return parse_remote_url(remotes[0].url)
        except Exception:
            pass
        return None
