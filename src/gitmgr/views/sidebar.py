"""Sidebar with branches, tags, stashes, and remotes tree."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QInputDialog,
    QLineEdit,
    QMenu,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import (
    BranchInfo, RemoteInfo, StaleBranchInfo, StashEntry, SubmoduleInfo, TagInfo,
)
from gitmgr.core.remote_url_parser import WebRepoInfo, branch_url, hosting_label
from gitmgr.delegates.sidebar_delegate import (
    AHEAD_ROLE,
    BEHIND_ROLE,
    SidebarBranchDelegate,
)
from gitmgr.utils.icons import ui_icon


class _BranchDropTree(QTreeWidget):
    """QTreeWidget that intercepts branch-on-branch drops for merge."""

    merge_requested = Signal(str, str)  # source_branch, target_branch

    def dropEvent(self, event):
        source_item = self.currentItem()
        target_item = self.itemAt(event.position().toPoint())
        if source_item and target_item:
            src_data = source_item.data(0, Qt.ItemDataRole.UserRole)
            tgt_data = target_item.data(0, Qt.ItemDataRole.UserRole)
            if (
                src_data
                and tgt_data
                and src_data.startswith("branch:")
                and tgt_data.startswith("branch:")
            ):
                src_branch = src_data[len("branch:"):]
                tgt_branch = tgt_data[len("branch:"):]
                if src_branch != tgt_branch:
                    self.merge_requested.emit(src_branch, tgt_branch)
                    event.ignore()
                    return
        event.ignore()  # Never actually rearrange tree items


class Sidebar(QWidget):
    """Left sidebar showing repo structure: workspace, branches, tags, etc.

    Signals:
        working_copy_clicked(): Switch to working copy view.
        history_clicked(): Switch to history view.
        branch_checkout_requested(str): Checkout a branch by name.
        branch_create_requested(): Show create branch dialog.
        branch_delete_requested(str): Delete a branch by name.
        branch_merge_requested(str): Merge a branch by name.
        tag_selected(str): A tag was selected.
        tag_create_requested(): Show create tag dialog.
        tag_delete_requested(str): Delete a tag by name.
        stash_apply_requested(int): Apply a stash by index.
        stash_pop_requested(int): Pop a stash by index.
        stash_drop_requested(int): Drop a stash by index.
    """

    working_copy_clicked = Signal()
    history_clicked = Signal()
    branch_checkout_requested = Signal(str)
    branch_create_requested = Signal()
    branch_delete_requested = Signal(str)
    branch_merge_requested = Signal(str)
    tag_selected = Signal(str)
    tag_create_requested = Signal()
    tag_delete_requested = Signal(str)
    stash_apply_requested = Signal(int)
    stash_pop_requested = Signal(int)
    stash_drop_requested = Signal(int)
    stash_selected = Signal(int, str)  # (index, oid)
    submodule_update_requested = Signal(str)
    submodule_deinit_requested = Signal(str)
    submodule_recursive_update_requested = Signal(str)
    worktree_open_requested = Signal(str)
    worktree_remove_requested = Signal(str)
    branch_compare_requested = Signal(str)
    pull_requests_clicked = Signal()
    delete_stale_branches_requested = Signal()
    show_branch_in_history = Signal(str)  # branch name
    tag_export_zip_requested = Signal(str)  # tag name
    branch_rename_requested = Signal(str)  # branch name
    branch_merge_drag_requested = Signal(str, str)  # source, target
    branch_set_upstream_requested = Signal(str, str)  # branch_name, upstream_ref
    tag_push_requested = Signal(str, str)  # tag_name, remote_name
    remote_branch_checkout_requested = Signal(str)  # full remote ref
    stash_branch_requested = Signal(int, str)  # stash_index, branch_name
    remote_add_requested = Signal(str, str)  # name, url
    remote_edit_requested = Signal(str, str)  # name, new_url
    remote_remove_requested = Signal(str)  # name
    remote_branch_delete_requested = Signal(str, str)  # remote_name, branch_name
    remote_prune_requested = Signal(str)  # remote_name

    def __init__(self, parent=None):
        super().__init__(parent)
        self._remote_names: list[str] = []
        self._remote_branch_refs: list[str] = []  # e.g. ["origin/main", ...]
        self._web_repo_info: WebRepoInfo | None = None
        self._setup_ui()

    def set_web_repo_info(self, info: WebRepoInfo | None):
        """Set web repo info for 'Open on GitHub' context menu items."""
        self._web_repo_info = info

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Branch filter
        self._branch_filter = QLineEdit()
        self._branch_filter.setPlaceholderText("Filter branches...")
        self._branch_filter.setClearButtonEnabled(True)
        self._branch_filter.textChanged.connect(self._on_branch_filter_changed)
        self._branch_filter.hide()
        layout.addWidget(self._branch_filter)

        self._tree = _BranchDropTree()
        self._tree.setHeaderHidden(True)
        self._tree.setIndentation(16)
        self._tree.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self._tree.setDragEnabled(True)
        self._tree.setAcceptDrops(True)
        self._tree.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove
        )
        self._tree.setDefaultDropAction(Qt.DropAction.MoveAction)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._on_context_menu)
        self._tree.itemClicked.connect(self._on_item_clicked)
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._tree.merge_requested.connect(self.branch_merge_drag_requested)

        self._tree.setItemDelegate(SidebarBranchDelegate(self._tree))
        layout.addWidget(self._tree)

        # Create top-level sections (icons follow the theme palette)
        self._workspace_item = QTreeWidgetItem(self._tree, ["WORKSPACE"])
        self._workspace_item.setIcon(0, ui_icon("workspace"))
        self._workspace_item.setFlags(
            self._workspace_item.flags() & ~Qt.ItemFlag.ItemIsSelectable
        )
        font = self._workspace_item.font(0)
        font.setBold(True)
        font.setPointSize(font.pointSize() - 1)
        self._workspace_item.setFont(0, font)

        self._wc_item = QTreeWidgetItem(self._workspace_item, ["Working Copy"])
        self._wc_item.setData(0, Qt.ItemDataRole.UserRole, "working_copy")

        self._history_item = QTreeWidgetItem(self._workspace_item, ["History"])
        self._history_item.setData(0, Qt.ItemDataRole.UserRole, "history")

        self._pr_item = QTreeWidgetItem(self._workspace_item, ["Pull Requests"])
        self._pr_item.setData(0, Qt.ItemDataRole.UserRole, "pull_requests")

        self._branches_item = QTreeWidgetItem(self._tree, ["BRANCHES"])
        self._branches_item.setIcon(0, ui_icon("branch"))
        self._branches_item.setFlags(
            self._branches_item.flags() & ~Qt.ItemFlag.ItemIsSelectable
        )
        self._branches_item.setFont(0, font)

        self._local_item = QTreeWidgetItem(self._branches_item, ["Local"])
        self._remote_branches_item = QTreeWidgetItem(self._branches_item, ["Remote"])

        self._tags_item = QTreeWidgetItem(self._tree, ["TAGS"])
        self._tags_item.setIcon(0, ui_icon("tag"))
        self._tags_item.setFlags(
            self._tags_item.flags() & ~Qt.ItemFlag.ItemIsSelectable
        )
        self._tags_item.setFont(0, font)

        self._stashes_item = QTreeWidgetItem(self._tree, ["STASHES"])
        self._stashes_item.setIcon(0, ui_icon("stash"))
        self._stashes_item.setFlags(
            self._stashes_item.flags() & ~Qt.ItemFlag.ItemIsSelectable
        )
        self._stashes_item.setFont(0, font)

        self._worktrees_item = QTreeWidgetItem(self._tree, ["WORKTREES"])
        self._worktrees_item.setIcon(0, ui_icon("worktree"))
        self._worktrees_item.setFlags(
            self._worktrees_item.flags() & ~Qt.ItemFlag.ItemIsSelectable
        )
        self._worktrees_item.setFont(0, font)

        self._remotes_item = QTreeWidgetItem(self._tree, ["REMOTES"])
        self._remotes_item.setIcon(0, ui_icon("remote"))
        self._remotes_item.setFlags(
            self._remotes_item.flags() & ~Qt.ItemFlag.ItemIsSelectable
        )
        self._remotes_item.setFont(0, font)

        self._submodules_item = QTreeWidgetItem(self._tree, ["SUBMODULES"])
        self._submodules_item.setIcon(0, ui_icon("submodule"))
        self._submodules_item.setFlags(
            self._submodules_item.flags() & ~Qt.ItemFlag.ItemIsSelectable
        )
        self._submodules_item.setFont(0, font)

        # Expand workspace and branches by default
        self._workspace_item.setExpanded(True)
        self._branches_item.setExpanded(True)
        self._local_item.setExpanded(True)

    def refresh(
        self,
        branches: list[BranchInfo],
        tags: list[TagInfo],
        stashes: list[StashEntry],
        remotes: list[RemoteInfo],
        head_branch: str | None = None,
        submodules: list[SubmoduleInfo] | None = None,
        stale_branches: list[StaleBranchInfo] | None = None,
    ):
        """Update all sidebar sections."""
        self._refresh_branches(branches, head_branch, stale_branches or [])
        self._refresh_tags(tags)
        self._refresh_stashes(stashes)
        self._refresh_worktrees()
        self._refresh_remotes(remotes)
        self._refresh_submodules(submodules or [])

    def _refresh_branches(
        self,
        branches: list[BranchInfo],
        head: str | None,
        stale_branches: list[StaleBranchInfo] | None = None,
    ):
        """Update branch listings."""
        while self._local_item.childCount():
            self._local_item.removeChild(self._local_item.child(0))
        while self._remote_branches_item.childCount():
            self._remote_branches_item.removeChild(
                self._remote_branches_item.child(0)
            )

        # Build stale lookup
        stale_map: dict[str, StaleBranchInfo] = {}
        if stale_branches:
            for sb in stale_branches:
                stale_map[sb.branch.name] = sb

        remote_groups: dict[str, list[BranchInfo]] = {}
        self._remote_branch_refs = []

        for branch in branches:
            if branch.is_remote:
                parts = branch.name.split("/", 1)
                remote_name = parts[0] if len(parts) > 1 else "origin"
                remote_groups.setdefault(remote_name, []).append(branch)
                self._remote_branch_refs.append(branch.name)
            else:
                item = QTreeWidgetItem(self._local_item, [branch.name])
                item.setData(0, Qt.ItemDataRole.UserRole, f"branch:{branch.name}")
                if branch.name == head:
                    font = item.font(0)
                    font.setBold(True)
                    item.setFont(0, font)

                # Build tooltip
                tip_parts = []
                if branch.last_commit_message:
                    tip_parts.append(branch.last_commit_message)
                if branch.last_commit_date:
                    tip_parts.append(branch.last_commit_date)
                if branch.ahead or branch.behind:
                    sync = []
                    if branch.ahead:
                        sync.append(f"\u2191{branch.ahead}")
                        item.setData(0, AHEAD_ROLE, branch.ahead)
                    if branch.behind:
                        sync.append(f"\u2193{branch.behind}")
                        item.setData(0, BEHIND_ROLE, branch.behind)
                    tip_parts.append(" ".join(sync))
                if branch.upstream:
                    tip_parts.append(f"Upstream: {branch.upstream}")
                if tip_parts:
                    item.setToolTip(0, "\n".join(tip_parts))

                # Stale branch indicator
                stale_info = stale_map.get(branch.name)
                if stale_info:
                    item.setForeground(0, QColor("#8b949e"))
                    stale_parts = []
                    stale_parts.append(f"Stale: {stale_info.days_stale} days old")
                    if stale_info.is_merged:
                        stale_parts.append("(merged)")
                    existing_tip = item.toolTip(0)
                    if existing_tip:
                        stale_parts.insert(0, existing_tip)
                    item.setToolTip(0, "\n".join(stale_parts))

        for remote_name, rbranches in remote_groups.items():
            group = QTreeWidgetItem(self._remote_branches_item, [remote_name])
            for rb in rbranches:
                short_name = rb.name.split("/", 1)[-1] if "/" in rb.name else rb.name
                item = QTreeWidgetItem(group, [short_name])
                item.setData(
                    0, Qt.ItemDataRole.UserRole, f"remote_branch:{rb.name}"
                )

    def _refresh_tags(self, tags: list[TagInfo]):
        while self._tags_item.childCount():
            self._tags_item.removeChild(self._tags_item.child(0))
        for tag in tags:
            item = QTreeWidgetItem(self._tags_item, [tag.name])
            item.setData(0, Qt.ItemDataRole.UserRole, f"tag:{tag.name}")
            # Tooltip
            tip_parts = [f"Tag: {tag.name}"]
            if tag.is_annotated and tag.message:
                tip_parts.append(tag.message.strip())
            if tag.tagger_name:
                tip_parts.append(f"Tagger: {tag.tagger_name}")
            if tag.tagger_date:
                tip_parts.append(tag.tagger_date.strftime("%Y-%m-%d %H:%M"))
            item.setToolTip(0, "\n".join(tip_parts))

    def _refresh_stashes(self, stashes: list[StashEntry]):
        while self._stashes_item.childCount():
            self._stashes_item.removeChild(self._stashes_item.child(0))
        for stash in stashes:
            item = QTreeWidgetItem(self._stashes_item, [stash.message])
            item.setData(
                0, Qt.ItemDataRole.UserRole,
                f"stash:{stash.index}:{stash.oid}",
            )
            item.setToolTip(0, f"stash@{{{stash.index}}}: {stash.message}")

    def _refresh_worktrees(self):
        """Refresh the worktrees section using WorktreeEngine."""
        while self._worktrees_item.childCount():
            self._worktrees_item.removeChild(self._worktrees_item.child(0))
        try:
            from gitmgr.core.worktree_ops import WorktreeEngine
            # Get repo path from parent window if available
            main_win = self.window()
            repo_path = getattr(main_win, '_repo_path', None)
            if repo_path is None:
                return
            engine = WorktreeEngine(repo_path)
            worktrees = engine.list_worktrees()
            for wt in worktrees:
                label = wt.branch if wt.branch else "(detached)"
                if wt.is_locked:
                    label += " [locked]"
                item = QTreeWidgetItem(self._worktrees_item, [label])
                item.setData(
                    0, Qt.ItemDataRole.UserRole, f"worktree:{wt.path}"
                )
                item.setToolTip(0, wt.path)
        except Exception:
            pass  # Worktree listing may fail; silently ignore

    def _refresh_remotes(self, remotes: list[RemoteInfo]):
        while self._remotes_item.childCount():
            self._remotes_item.removeChild(self._remotes_item.child(0))
        self._remote_names = []
        for remote in remotes:
            self._remote_names.append(remote.name)
            label = f"{remote.name} ({remote.url})"
            item = QTreeWidgetItem(self._remotes_item, [label])
            item.setData(0, Qt.ItemDataRole.UserRole, f"remote:{remote.name}")
            item.setToolTip(0, f"URL: {remote.url}")

    def _refresh_submodules(self, submodules: list[SubmoduleInfo]):
        while self._submodules_item.childCount():
            self._submodules_item.removeChild(self._submodules_item.child(0))
        for sub in submodules:
            status = "initialized" if sub.is_initialized else "not initialized"
            label = f"{sub.path} ({status})"
            item = QTreeWidgetItem(self._submodules_item, [label])
            item.setData(
                0, Qt.ItemDataRole.UserRole, f"submodule:{sub.name}"
            )
            item.setToolTip(0, f"URL: {sub.url}")

    @Slot(QTreeWidgetItem, int)
    def _on_item_clicked(self, item: QTreeWidgetItem, column: int):
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data == "working_copy":
            self.working_copy_clicked.emit()
        elif data == "history":
            self.history_clicked.emit()
        elif data == "pull_requests":
            self.pull_requests_clicked.emit()
        elif data and data.startswith("tag:"):
            tag_name = data[len("tag:"):]
            self.tag_selected.emit(tag_name)
        elif data and data.startswith("stash:"):
            parts = data.split(":", 2)
            if len(parts) == 3:
                stash_index = int(parts[1])
                stash_oid = parts[2]
                self.stash_selected.emit(stash_index, stash_oid)

    @Slot(QTreeWidgetItem, int)
    def _on_item_double_clicked(self, item: QTreeWidgetItem, column: int):
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data and data.startswith("branch:"):
            branch_name = data[len("branch:"):]
            self.branch_checkout_requested.emit(branch_name)
        elif data and data.startswith("stash:"):
            parts = data.split(":", 2)
            if len(parts) == 3:
                stash_index = int(parts[1])
                self.stash_pop_requested.emit(stash_index)

    @Slot()
    def _on_context_menu(self, pos):
        item = self._tree.itemAt(pos)
        if not item:
            return

        # REMOTES section header — offer "Add Remote..."
        if item is self._remotes_item:
            menu = QMenu(self)
            add_action = menu.addAction("Add Remote...")
            add_action.triggered.connect(self._on_add_remote)
            menu.exec(self._tree.mapToGlobal(pos))
            return

        # BRANCHES section header — offer "New Branch..." and stale cleanup
        if item is self._branches_item or item is self._local_item:
            menu = QMenu(self)
            new_branch_action = menu.addAction("New Branch...")
            new_branch_action.triggered.connect(
                self.branch_create_requested.emit
            )
            menu.addSeparator()
            delete_stale_action = menu.addAction("Delete Stale Branches...")
            delete_stale_action.triggered.connect(
                self.delete_stale_branches_requested.emit
            )
            menu.exec(self._tree.mapToGlobal(pos))
            return

        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return

        menu = QMenu(self)

        if data.startswith("branch:"):
            branch_name = data[len("branch:"):]
            checkout_action = menu.addAction(f"Checkout '{branch_name}'")
            checkout_action.triggered.connect(
                lambda: self.branch_checkout_requested.emit(branch_name)
            )
            merge_action = menu.addAction(f"Merge '{branch_name}' into current")
            merge_action.triggered.connect(
                lambda: self.branch_merge_requested.emit(branch_name)
            )
            compare_action = menu.addAction(f"Compare '{branch_name}' with current")
            compare_action.triggered.connect(
                lambda: self.branch_compare_requested.emit(branch_name)
            )
            show_history_action = menu.addAction(f"Show in History")
            show_history_action.triggered.connect(
                lambda: self.show_branch_in_history.emit(branch_name)
            )
            menu.addSeparator()
            # Set Upstream submenu with remote branches
            upstream_menu = menu.addMenu("Set Upstream")
            for ref in self._remote_branch_refs:
                action = upstream_menu.addAction(ref)
                action.triggered.connect(
                    lambda checked, b=branch_name, r=ref:
                    self.branch_set_upstream_requested.emit(b, r)
                )
            upstream_menu.addSeparator()
            clear_action = upstream_menu.addAction("(None)")
            clear_action.triggered.connect(
                lambda checked, b=branch_name:
                self.branch_set_upstream_requested.emit(b, "")
            )
            rename_action = menu.addAction(f"Rename '{branch_name}'...")
            rename_action.triggered.connect(
                lambda: self.branch_rename_requested.emit(branch_name)
            )
            copy_action = menu.addAction("Copy Name")
            copy_action.triggered.connect(
                lambda: QApplication.clipboard().setText(branch_name)
            )
            # Open on GitHub/GitLab/Bitbucket
            if self._web_repo_info:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices

                lbl = hosting_label(self._web_repo_info.host)
                web_action = menu.addAction(f"Open on {lbl}")
                url = branch_url(self._web_repo_info.base_url, branch_name)
                web_action.triggered.connect(
                    lambda: QDesktopServices.openUrl(QUrl(url))
                )
            menu.addSeparator()
            delete_action = menu.addAction(f"Delete '{branch_name}'")
            delete_action.triggered.connect(
                lambda: self.branch_delete_requested.emit(branch_name)
            )

        elif data.startswith("tag:"):
            tag_name = data[len("tag:"):]
            copy_tag_action = menu.addAction("Copy Name")
            copy_tag_action.triggered.connect(
                lambda: QApplication.clipboard().setText(tag_name)
            )
            delete_action = menu.addAction(f"Delete Tag '{tag_name}'")
            delete_action.triggered.connect(
                lambda: self.tag_delete_requested.emit(tag_name)
            )
            menu.addSeparator()
            # Push to Remote submenu
            if self._remote_names:
                push_menu = menu.addMenu("Push to Remote")
                for rname in self._remote_names:
                    action = push_menu.addAction(rname)
                    action.triggered.connect(
                        lambda checked, t=tag_name, r=rname:
                        self.tag_push_requested.emit(t, r)
                    )
                menu.addSeparator()
            export_zip_action = menu.addAction("Export as ZIP...")
            export_zip_action.triggered.connect(
                lambda: self.tag_export_zip_requested.emit(tag_name)
            )

        elif data.startswith("stash:"):
            parts = data.split(":", 2)
            stash_index = int(parts[1])
            stash_oid = parts[2] if len(parts) == 3 else ""
            show_action = menu.addAction("Show Changes")
            show_action.triggered.connect(
                lambda: self.stash_selected.emit(stash_index, stash_oid)
            )
            menu.addSeparator()
            apply_action = menu.addAction("Apply Stash")
            apply_action.triggered.connect(
                lambda: self.stash_apply_requested.emit(stash_index)
            )
            pop_action = menu.addAction("Pop Stash (Apply & Drop)")
            pop_action.triggered.connect(
                lambda: self.stash_pop_requested.emit(stash_index)
            )
            menu.addSeparator()
            drop_action = menu.addAction("Drop Stash")
            drop_action.triggered.connect(
                lambda: self.stash_drop_requested.emit(stash_index)
            )
            menu.addSeparator()
            branch_action = menu.addAction("Create Branch from Stash...")
            branch_action.triggered.connect(
                lambda checked, idx=stash_index: self._on_stash_branch_clicked(idx)
            )

        elif data.startswith("remote_branch:"):
            full_name = data[len("remote_branch:"):]
            # Parse "origin/branch_name" -> remote_name, branch_name
            parts = full_name.split("/", 1)
            if len(parts) == 2:
                remote_name, branch_name = parts
                checkout_action = menu.addAction("Checkout as New Local Branch...")
                checkout_action.triggered.connect(
                    lambda: self.remote_branch_checkout_requested.emit(full_name)
                )
                menu.addSeparator()
                delete_rb_action = menu.addAction(f"Delete '{branch_name}' from '{remote_name}'")
                delete_rb_action.triggered.connect(
                    lambda: self.remote_branch_delete_requested.emit(remote_name, branch_name)
                )

        elif data.startswith("remote:"):
            remote_name = data[len("remote:"):]
            edit_action = menu.addAction("Edit URL...")
            edit_action.triggered.connect(
                lambda: self._on_edit_remote(remote_name)
            )
            prune_action = menu.addAction("Prune Stale Branches")
            prune_action.triggered.connect(
                lambda: self.remote_prune_requested.emit(remote_name)
            )
            menu.addSeparator()
            remove_action = menu.addAction(f"Remove '{remote_name}'")
            remove_action.triggered.connect(
                lambda: self.remote_remove_requested.emit(remote_name)
            )

        elif data.startswith("worktree:"):
            wt_path = data[len("worktree:"):]
            open_action = menu.addAction("Open in New Window")
            open_action.triggered.connect(
                lambda: self.worktree_open_requested.emit(wt_path)
            )
            menu.addSeparator()
            remove_action = menu.addAction("Remove Worktree")
            remove_action.triggered.connect(
                lambda: self.worktree_remove_requested.emit(wt_path)
            )

        elif data.startswith("submodule:"):
            sub_name = data[len("submodule:"):]
            update_action = menu.addAction(f"Update '{sub_name}'")
            update_action.triggered.connect(
                lambda: self.submodule_update_requested.emit(sub_name)
            )
            recursive_action = menu.addAction(f"Update (Recursive) '{sub_name}'")
            recursive_action.triggered.connect(
                lambda: self.submodule_recursive_update_requested.emit(sub_name)
            )
            menu.addSeparator()
            deinit_action = menu.addAction(f"Deinit '{sub_name}'")
            deinit_action.triggered.connect(
                lambda: self.submodule_deinit_requested.emit(sub_name)
            )

        if menu.actions():
            menu.exec(self._tree.mapToGlobal(pos))

    def toggle_branch_filter(self):
        """Toggle visibility of the branch filter box."""
        visible = not self._branch_filter.isVisible()
        self._branch_filter.setVisible(visible)
        if visible:
            self._branch_filter.setFocus()
        else:
            self._branch_filter.clear()

    def _on_add_remote(self):
        """Show add remote dialog."""
        from gitmgr.views.remote_dialog import RemoteDialog
        dialog = RemoteDialog(self, mode="add")
        if dialog.exec():
            self.remote_add_requested.emit(dialog.remote_name(), dialog.remote_url())

    def _on_edit_remote(self, name: str):
        """Show edit remote dialog."""
        from gitmgr.views.remote_dialog import RemoteDialog
        dialog = RemoteDialog(self, mode="edit", name=name)
        if dialog.exec():
            self.remote_edit_requested.emit(name, dialog.remote_url())

    def _on_stash_branch_clicked(self, stash_idx: int):
        """Prompt for branch name and emit stash_branch_requested."""
        name, ok = QInputDialog.getText(
            self,
            "Branch from Stash",
            f"Branch name for stash@{{{stash_idx}}}:",
        )
        if ok and name:
            self.stash_branch_requested.emit(stash_idx, name)

    @Slot(str)
    def _on_branch_filter_changed(self, text: str):
        """Filter visible branches by substring match."""
        text_lower = text.lower()
        for i in range(self._local_item.childCount()):
            item = self._local_item.child(i)
            if not text_lower:
                item.setHidden(False)
            else:
                item.setHidden(text_lower not in item.text(0).lower())
