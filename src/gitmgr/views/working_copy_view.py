"""Working copy view showing unstaged and staged file lists."""

from __future__ import annotations

from PySide6.QtCore import (
    QMimeData,
    QSettings,
    QSortFilterProxyModel,
    Qt,
    Signal,
    Slot,
)
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QSizePolicy,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import FileEntry
from gitmgr.models.file_status_model import (
    FileStatusModel,
    FileStatusRole,
    _get_status_icon,
)
from gitmgr.utils.constants import apply_compact_layout

_MIME_TYPE = "application/x-gitmgr-files"
_MIME_SOURCE = "application/x-gitmgr-source"


# ── Draggable subclasses ─────────────────────────────────────────────


class DraggableFileListView(QListView):
    """QListView with drag-and-drop support for file staging."""

    files_dropped = Signal(object)  # list[str]

    def __init__(self, source_tag: str, parent=None):
        super().__init__(parent)
        self._source_tag = source_tag
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QListView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def startDrag(self, supportedActions):
        indexes = self.selectedIndexes()
        if not indexes:
            return
        paths = []
        for idx in indexes:
            path = idx.data(FileStatusRole.FilePathRole)
            if path:
                paths.append(path)
        if not paths:
            return
        mime = QMimeData()
        mime.setData(_MIME_TYPE, "\n".join(paths).encode("utf-8"))
        mime.setData(_MIME_SOURCE, self._source_tag.encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(_MIME_TYPE):
            source = bytes(event.mimeData().data(_MIME_SOURCE)).decode()
            if source != self._source_tag:
                event.acceptProposedAction()
                self.setStyleSheet("border: 2px solid #4078c0;")
                return
        event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(_MIME_TYPE):
            source = bytes(event.mimeData().data(_MIME_SOURCE)).decode()
            if source != self._source_tag:
                event.acceptProposedAction()
                return
        event.ignore()

    def dragLeaveEvent(self, event):
        self.setStyleSheet("")
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.setStyleSheet("")
        if event.mimeData().hasFormat(_MIME_TYPE):
            source = bytes(event.mimeData().data(_MIME_SOURCE)).decode()
            if source != self._source_tag:
                data = event.mimeData().data(_MIME_TYPE)
                paths = bytes(data).decode("utf-8").split("\n")
                self.files_dropped.emit(paths)
                event.acceptProposedAction()
                return
        event.ignore()


class DraggableFileTreeWidget(QTreeWidget):
    """QTreeWidget with drag-and-drop support for file staging."""

    files_dropped = Signal(object)  # list[str]

    def __init__(self, source_tag: str, parent=None):
        super().__init__(parent)
        self._source_tag = source_tag
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QTreeWidget.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def startDrag(self, supportedActions):
        paths = []
        for item in self.selectedItems():
            entry = item.data(0, Qt.ItemDataRole.UserRole)
            if entry and isinstance(entry, FileEntry):
                paths.append(entry.path)
        if not paths:
            return
        mime = QMimeData()
        mime.setData(_MIME_TYPE, "\n".join(paths).encode("utf-8"))
        mime.setData(_MIME_SOURCE, self._source_tag.encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(_MIME_TYPE):
            source = bytes(event.mimeData().data(_MIME_SOURCE)).decode()
            if source != self._source_tag:
                event.acceptProposedAction()
                self.setStyleSheet("border: 2px solid #4078c0;")
                return
        event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(_MIME_TYPE):
            source = bytes(event.mimeData().data(_MIME_SOURCE)).decode()
            if source != self._source_tag:
                event.acceptProposedAction()
                return
        event.ignore()

    def dragLeaveEvent(self, event):
        self.setStyleSheet("")
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.setStyleSheet("")
        if event.mimeData().hasFormat(_MIME_TYPE):
            source = bytes(event.mimeData().data(_MIME_SOURCE)).decode()
            if source != self._source_tag:
                data = event.mimeData().data(_MIME_TYPE)
                paths = bytes(data).decode("utf-8").split("\n")
                self.files_dropped.emit(paths)
                event.acceptProposedAction()
                return
        event.ignore()


# ── Main view ────────────────────────────────────────────────────────


class WorkingCopyView(QWidget):
    """Widget showing unstaged and staged file lists with staging controls.

    Signals:
        file_selected(FileEntry): Emitted when a file is clicked.
        stage_file_requested(str): Emitted when user wants to stage a file.
        unstage_file_requested(str): Emitted when user wants to unstage a file.
        stage_files_requested(object): Emitted with list of paths to stage.
        unstage_files_requested(object): Emitted with list of paths to unstage.
        stage_all_requested(): Stage all changes.
        unstage_all_requested(): Unstage all changes.
        discard_file_requested(str): Discard changes for a file.
    """

    file_selected = Signal(object)  # FileEntry
    stage_file_requested = Signal(str)
    unstage_file_requested = Signal(str)
    stage_files_requested = Signal(object)  # list[str]
    unstage_files_requested = Signal(object)  # list[str]
    stage_all_requested = Signal()
    unstage_all_requested = Signal()
    discard_file_requested = Signal(str)
    gitignore_requested = Signal(str)
    blame_requested = Signal(str)
    file_history_requested = Signal(str)
    reveal_in_history_requested = Signal(str)  # file path
    stash_files_requested = Signal(object, str)  # list[str] paths, message

    def __init__(self, parent=None):
        super().__init__(parent)
        self._unstaged_entries: list[FileEntry] = []
        self._staged_entries: list[FileEntry] = []
        self._tree_mode = QSettings().value(
            "working_copy/tree_mode", False, type=bool
        )
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        apply_compact_layout(layout)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(3)

        # ── Unstaged section ──
        unstaged_widget = QWidget()
        unstaged_widget.setObjectName("unstagedPanel")
        unstaged_layout = QVBoxLayout(unstaged_widget)
        unstaged_layout.setContentsMargins(4, 0, 0, 0)

        unstaged_header = QHBoxLayout()
        self._unstaged_label = QLabel("Unstaged Changes (0)")
        self._unstaged_label.setObjectName("unstagedSectionHeader")
        unstaged_header.addWidget(self._unstaged_label)
        unstaged_header.addStretch()

        self._unstaged_toggle = QToolButton()
        self._unstaged_toggle.setText("Tree" if not self._tree_mode else "Flat")
        self._unstaged_toggle.setFixedWidth(40)
        self._unstaged_toggle.clicked.connect(self._toggle_view_mode)
        unstaged_header.addWidget(self._unstaged_toggle)

        stage_all_btn = QPushButton("Stage All")
        stage_all_btn.setFixedWidth(110)
        stage_all_btn.clicked.connect(self.stage_all_requested)
        unstaged_header.addWidget(stage_all_btn)

        unstaged_layout.addLayout(unstaged_header)

        # Filter
        self._unstaged_filter = QLineEdit()
        self._unstaged_filter.setPlaceholderText("Filter files...")
        self._unstaged_filter.setClearButtonEnabled(True)
        self._unstaged_filter.textChanged.connect(self._on_unstaged_filter_changed)
        unstaged_layout.addWidget(self._unstaged_filter)

        # Flat list view with proxy model
        self._unstaged_model = FileStatusModel(self)
        self._unstaged_proxy = QSortFilterProxyModel(self)
        self._unstaged_proxy.setSourceModel(self._unstaged_model)
        self._unstaged_proxy.setFilterCaseSensitivity(
            Qt.CaseSensitivity.CaseInsensitive
        )

        self._unstaged_list = DraggableFileListView("unstaged")
        self._unstaged_list.setModel(self._unstaged_proxy)
        self._unstaged_list.setSelectionMode(
            QListView.SelectionMode.ExtendedSelection
        )
        self._unstaged_list.clicked.connect(self._on_unstaged_clicked)
        self._unstaged_list.doubleClicked.connect(self._on_unstaged_double_clicked)
        self._unstaged_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self._unstaged_list.customContextMenuRequested.connect(
            self._on_unstaged_context_menu
        )
        self._unstaged_list.files_dropped.connect(
            lambda paths: self.unstage_files_requested.emit(paths)
        )

        # Tree view
        self._unstaged_tree = DraggableFileTreeWidget("unstaged")
        self._unstaged_tree.setHeaderHidden(True)
        self._unstaged_tree.setSelectionMode(
            QTreeWidget.SelectionMode.ExtendedSelection
        )
        self._unstaged_tree.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self._unstaged_tree.itemClicked.connect(self._on_unstaged_tree_clicked)
        self._unstaged_tree.itemDoubleClicked.connect(
            self._on_unstaged_tree_double_clicked
        )
        self._unstaged_tree.customContextMenuRequested.connect(
            self._on_unstaged_context_menu
        )
        self._unstaged_tree.files_dropped.connect(
            lambda paths: self.unstage_files_requested.emit(paths)
        )

        # Stack for flat/tree toggle
        self._unstaged_stack = QStackedWidget()
        self._unstaged_stack.addWidget(self._unstaged_list)   # page 0 = flat
        self._unstaged_stack.addWidget(self._unstaged_tree)   # page 1 = tree
        self._unstaged_stack.setCurrentIndex(1 if self._tree_mode else 0)
        unstaged_layout.addWidget(self._unstaged_stack)

        splitter.addWidget(unstaged_widget)

        # ── Staged section ──
        staged_widget = QWidget()
        staged_widget.setObjectName("stagedPanel")
        staged_layout = QVBoxLayout(staged_widget)
        staged_layout.setContentsMargins(4, 0, 0, 0)

        staged_header = QHBoxLayout()
        self._staged_label = QLabel("Staged Changes (0)")
        self._staged_label.setObjectName("stagedSectionHeader")
        staged_header.addWidget(self._staged_label)
        staged_header.addStretch()

        self._staged_toggle = QToolButton()
        self._staged_toggle.setText("Tree" if not self._tree_mode else "Flat")
        self._staged_toggle.setFixedWidth(40)
        self._staged_toggle.clicked.connect(self._toggle_view_mode)
        staged_header.addWidget(self._staged_toggle)

        unstage_all_btn = QPushButton("Unstage All")
        unstage_all_btn.setFixedWidth(110)
        unstage_all_btn.clicked.connect(self.unstage_all_requested)
        staged_header.addWidget(unstage_all_btn)

        staged_layout.addLayout(staged_header)

        # Filter
        self._staged_filter = QLineEdit()
        self._staged_filter.setPlaceholderText("Filter files...")
        self._staged_filter.setClearButtonEnabled(True)
        self._staged_filter.textChanged.connect(self._on_staged_filter_changed)
        staged_layout.addWidget(self._staged_filter)

        # Flat list view with proxy model
        self._staged_model = FileStatusModel(self)
        self._staged_proxy = QSortFilterProxyModel(self)
        self._staged_proxy.setSourceModel(self._staged_model)
        self._staged_proxy.setFilterCaseSensitivity(
            Qt.CaseSensitivity.CaseInsensitive
        )

        self._staged_list = DraggableFileListView("staged")
        self._staged_list.setModel(self._staged_proxy)
        self._staged_list.setSelectionMode(
            QListView.SelectionMode.ExtendedSelection
        )
        self._staged_list.clicked.connect(self._on_staged_clicked)
        self._staged_list.doubleClicked.connect(self._on_staged_double_clicked)
        self._staged_list.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self._staged_list.customContextMenuRequested.connect(
            self._on_staged_context_menu
        )
        self._staged_list.files_dropped.connect(
            lambda paths: self.stage_files_requested.emit(paths)
        )

        # Tree view
        self._staged_tree = DraggableFileTreeWidget("staged")
        self._staged_tree.setHeaderHidden(True)
        self._staged_tree.setSelectionMode(
            QTreeWidget.SelectionMode.ExtendedSelection
        )
        self._staged_tree.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self._staged_tree.itemClicked.connect(self._on_staged_tree_clicked)
        self._staged_tree.itemDoubleClicked.connect(
            self._on_staged_tree_double_clicked
        )
        self._staged_tree.customContextMenuRequested.connect(
            self._on_staged_context_menu
        )
        self._staged_tree.files_dropped.connect(
            lambda paths: self.stage_files_requested.emit(paths)
        )

        # Stack for flat/tree toggle
        self._staged_stack = QStackedWidget()
        self._staged_stack.addWidget(self._staged_list)   # page 0 = flat
        self._staged_stack.addWidget(self._staged_tree)   # page 1 = tree
        self._staged_stack.setCurrentIndex(1 if self._tree_mode else 0)
        staged_layout.addWidget(self._staged_stack)

        splitter.addWidget(staged_widget)

        # Empty state overlay
        self._empty_label = QLabel("No local changes")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet(
            "color: #888; font-size: 12px; font-style: italic;"
        )

        self._content_stack = QStackedWidget()
        self._content_stack.addWidget(splitter)       # page 0 = content
        self._content_stack.addWidget(self._empty_label)  # page 1 = empty
        layout.addWidget(self._content_stack, stretch=1)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([380, 220])
        self._update_filter_visibility()

    # Filter boxes appear only when a list is long enough to need one (or
    # while a filter is active), leaving short lists their full height.
    FILTER_MIN_FILES = 8

    def _update_filter_visibility(self):
        for flt, entries in (
            (self._unstaged_filter, self._unstaged_entries),
            (self._staged_filter, self._staged_entries),
        ):
            flt.setVisible(len(entries) > self.FILTER_MIN_FILES or bool(flt.text()))

    def attach_commit_panel(self, panel: QWidget):
        """Place the commit panel below the file lists (working copy only).

        The two share a vertical splitter: the panel starts at the height it
        needs (no cap that crushes the message box), the user can drag the
        divider, and extra window height goes to the file lists.
        """
        layout = self.layout()
        if layout is None:
            return
        index = layout.indexOf(self._content_stack)
        layout.removeWidget(self._content_stack)
        self._panel_splitter = QSplitter(Qt.Orientation.Vertical)
        self._panel_splitter.setChildrenCollapsible(False)
        self._panel_splitter.addWidget(self._content_stack)
        self._panel_splitter.addWidget(panel)
        self._panel_splitter.setStretchFactor(0, 1)
        self._panel_splitter.setStretchFactor(1, 0)
        layout.insertWidget(max(index, 0), self._panel_splitter, stretch=1)
        self._commit_panel = panel
        self._panel_sized = False

    def showEvent(self, event):
        super().showEvent(event)
        self._size_commit_panel()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._size_commit_panel()

    def _size_commit_panel(self):
        """Give the commit panel its natural height once, when first laid out."""
        splitter = getattr(self, "_panel_splitter", None)
        if splitter is None or self._panel_sized:
            return
        total = sum(splitter.sizes())
        if total <= 0:
            return
        panel = self._commit_panel
        wanted = (panel.preferred_height() if hasattr(panel, "preferred_height")
                  else panel.sizeHint().height())
        panel_h = min(wanted, total // 2)
        splitter.setSizes([total - panel_h, panel_h])
        self._panel_sized = True

    # ── Refresh / Data ───────────────────────────────────────────────

    def refresh(self, unstaged: list[FileEntry], staged: list[FileEntry]):
        """Update both file lists."""
        self._unstaged_entries = unstaged
        self._staged_entries = staged
        self._unstaged_model.refresh(unstaged)
        self._staged_model.refresh(staged)
        self._unstaged_label.setText(f"Unstaged Changes ({len(unstaged)})")
        self._staged_label.setText(f"Staged Changes ({len(staged)})")
        self._update_filter_visibility()
        if self._tree_mode:
            self._rebuild_tree(
                self._unstaged_tree, unstaged,
                self._unstaged_filter.text(),
            )
            self._rebuild_tree(
                self._staged_tree, staged,
                self._staged_filter.text(),
            )

        # Toggle empty state overlay
        if not unstaged and not staged:
            self._content_stack.setCurrentIndex(1)
        else:
            self._content_stack.setCurrentIndex(0)

    # ── View mode toggle ─────────────────────────────────────────────

    def _toggle_view_mode(self):
        self._tree_mode = not self._tree_mode
        QSettings().setValue("working_copy/tree_mode", self._tree_mode)
        btn_text = "Flat" if self._tree_mode else "Tree"
        self._unstaged_toggle.setText(btn_text)
        self._staged_toggle.setText(btn_text)
        page = 1 if self._tree_mode else 0
        self._unstaged_stack.setCurrentIndex(page)
        self._staged_stack.setCurrentIndex(page)
        if self._tree_mode:
            self._rebuild_tree(
                self._unstaged_tree, self._unstaged_entries,
                self._unstaged_filter.text(),
            )
            self._rebuild_tree(
                self._staged_tree, self._staged_entries,
                self._staged_filter.text(),
            )

    # ── Tree building ────────────────────────────────────────────────

    def _rebuild_tree(
        self, tree: QTreeWidget, entries: list[FileEntry],
        filter_text: str = "",
    ):
        """Build directory tree from flat file entries."""
        tree.clear()
        dir_nodes: dict[str, QTreeWidgetItem] = {}

        for entry in entries:
            if filter_text and filter_text.lower() not in entry.path.lower():
                continue

            parts = entry.path.split("/")
            if len(parts) == 1:
                item = QTreeWidgetItem(tree, [parts[0]])
                item.setData(0, Qt.ItemDataRole.UserRole, entry)
                icon = _get_status_icon(entry.status)
                if icon:
                    item.setIcon(0, icon)
            else:
                parent = tree.invisibleRootItem()
                for i, part in enumerate(parts[:-1]):
                    dir_path = "/".join(parts[: i + 1])
                    if dir_path not in dir_nodes:
                        dir_item = QTreeWidgetItem(parent, [part + "/"])
                        dir_item.setFlags(
                            dir_item.flags()
                            & ~Qt.ItemFlag.ItemIsSelectable
                        )
                        dir_nodes[dir_path] = dir_item
                    parent = dir_nodes[dir_path]

                item = QTreeWidgetItem(parent, [parts[-1]])
                item.setData(0, Qt.ItemDataRole.UserRole, entry)
                icon = _get_status_icon(entry.status)
                if icon:
                    item.setIcon(0, icon)

        tree.expandAll()

    # ── Filter handlers ──────────────────────────────────────────────

    @Slot(str)
    def _on_unstaged_filter_changed(self, text: str):
        if self._tree_mode:
            self._rebuild_tree(
                self._unstaged_tree, self._unstaged_entries, text
            )
        else:
            self._unstaged_proxy.setFilterFixedString(text)

    @Slot(str)
    def _on_staged_filter_changed(self, text: str):
        if self._tree_mode:
            self._rebuild_tree(
                self._staged_tree, self._staged_entries, text
            )
        else:
            self._staged_proxy.setFilterFixedString(text)

    # ── Selection helpers ────────────────────────────────────────────

    def _entry_from_proxy(self, proxy_index, model, proxy):
        """Map a proxy index to a FileEntry."""
        source_index = proxy.mapToSource(proxy_index)
        return model.entry_at(source_index.row())

    def _get_selected_paths(
        self, list_view: QListView, model: FileStatusModel,
        proxy: QSortFilterProxyModel,
    ) -> list[str]:
        """Get paths from all selected items in a flat list view."""
        paths = []
        for proxy_index in list_view.selectionModel().selectedIndexes():
            source_index = proxy.mapToSource(proxy_index)
            entry = model.entry_at(source_index.row())
            if entry:
                paths.append(entry.path)
        return paths

    def _get_selected_paths_from_tree(
        self, tree: QTreeWidget,
    ) -> list[str]:
        """Get paths from all selected items in a tree widget."""
        paths = []
        for item in tree.selectedItems():
            entry = item.data(0, Qt.ItemDataRole.UserRole)
            if entry and isinstance(entry, FileEntry):
                paths.append(entry.path)
        return paths

    def _get_unstaged_selected(self) -> list[str]:
        """Get selected paths from whichever unstaged view is active."""
        if self._tree_mode:
            return self._get_selected_paths_from_tree(self._unstaged_tree)
        return self._get_selected_paths(
            self._unstaged_list, self._unstaged_model, self._unstaged_proxy,
        )

    def _get_staged_selected(self) -> list[str]:
        """Get selected paths from whichever staged view is active."""
        if self._tree_mode:
            return self._get_selected_paths_from_tree(self._staged_tree)
        return self._get_selected_paths(
            self._staged_list, self._staged_model, self._staged_proxy,
        )

    # ── Flat list click handlers ─────────────────────────────────────

    @Slot()
    def _on_unstaged_clicked(self, index):
        entry = self._entry_from_proxy(
            index, self._unstaged_model, self._unstaged_proxy
        )
        if entry:
            self.file_selected.emit(entry)

    @Slot()
    def _on_staged_clicked(self, index):
        entry = self._entry_from_proxy(
            index, self._staged_model, self._staged_proxy
        )
        if entry:
            self.file_selected.emit(entry)

    @Slot()
    def _on_unstaged_double_clicked(self, index):
        entry = self._entry_from_proxy(
            index, self._unstaged_model, self._unstaged_proxy
        )
        if entry:
            self.stage_file_requested.emit(entry.path)

    @Slot()
    def _on_staged_double_clicked(self, index):
        entry = self._entry_from_proxy(
            index, self._staged_model, self._staged_proxy
        )
        if entry:
            self.unstage_file_requested.emit(entry.path)

    # ── Tree click handlers ──────────────────────────────────────────

    @Slot(QTreeWidgetItem, int)
    def _on_unstaged_tree_clicked(self, item, column):
        entry = item.data(0, Qt.ItemDataRole.UserRole)
        if entry and isinstance(entry, FileEntry):
            self.file_selected.emit(entry)

    @Slot(QTreeWidgetItem, int)
    def _on_staged_tree_clicked(self, item, column):
        entry = item.data(0, Qt.ItemDataRole.UserRole)
        if entry and isinstance(entry, FileEntry):
            self.file_selected.emit(entry)

    @Slot(QTreeWidgetItem, int)
    def _on_unstaged_tree_double_clicked(self, item, column):
        entry = item.data(0, Qt.ItemDataRole.UserRole)
        if entry and isinstance(entry, FileEntry):
            self.stage_file_requested.emit(entry.path)

    @Slot(QTreeWidgetItem, int)
    def _on_staged_tree_double_clicked(self, item, column):
        entry = item.data(0, Qt.ItemDataRole.UserRole)
        if entry and isinstance(entry, FileEntry):
            self.unstage_file_requested.emit(entry.path)

    # ── Context menus ────────────────────────────────────────────────

    @Slot()
    def _on_unstaged_context_menu(self, pos):
        # Determine which view is active and get selected paths
        if self._tree_mode:
            widget = self._unstaged_tree
            item = widget.itemAt(pos)
            if not item:
                return
            entry_data = item.data(0, Qt.ItemDataRole.UserRole)
            if not entry_data or not isinstance(entry_data, FileEntry):
                return
            selected = self._get_selected_paths_from_tree(widget)
            single_entry = entry_data
        else:
            widget = self._unstaged_list
            index = widget.indexAt(pos)
            if not index.isValid():
                return
            selected = self._get_unstaged_selected()
            single_entry = self._entry_from_proxy(
                index, self._unstaged_model, self._unstaged_proxy
            )
            if not single_entry:
                return

        menu = QMenu(self)

        if len(selected) > 1:
            stage_action = menu.addAction(f"Stage {len(selected)} Selected")
            stage_action.triggered.connect(
                lambda: self.stage_files_requested.emit(selected)
            )
            discard_action = menu.addAction(
                f"Discard {len(selected)} Selected"
            )
            discard_action.triggered.connect(
                lambda: self._confirm_batch_discard(selected)
            )
            menu.addSeparator()
            stash_action = menu.addAction(
                f"Stash {len(selected)} Selected Files..."
            )
            stash_action.triggered.connect(
                lambda: self._on_stash_selected(selected)
            )
        else:
            entry = single_entry
            stage_action = menu.addAction(f"Stage '{entry.path}'")
            stage_action.triggered.connect(
                lambda: self.stage_file_requested.emit(entry.path)
            )
            discard_action = menu.addAction(
                f"Discard Changes '{entry.path}'"
            )
            discard_action.triggered.connect(
                lambda: self.discard_file_requested.emit(entry.path)
            )
            gitignore_action = menu.addAction(
                f"Add '{entry.path}' to .gitignore"
            )
            gitignore_action.triggered.connect(
                lambda: self.gitignore_requested.emit(entry.path)
            )
            menu.addSeparator()
            blame_action = menu.addAction(f"Blame '{entry.path}'")
            blame_action.triggered.connect(
                lambda: self.blame_requested.emit(entry.path)
            )
            history_action = menu.addAction(
                f"File History '{entry.path}'"
            )
            history_action.triggered.connect(
                lambda: self.file_history_requested.emit(entry.path)
            )
            menu.addSeparator()
            reveal_action = menu.addAction("Reveal in History")
            reveal_action.triggered.connect(
                lambda: self.reveal_in_history_requested.emit(entry.path)
            )
            menu.addSeparator()
            copy_path_action = menu.addAction("Copy File Path")
            copy_path_action.triggered.connect(
                lambda: QApplication.clipboard().setText(entry.path)
            )

        menu.exec(widget.mapToGlobal(pos))

    @Slot()
    def _on_staged_context_menu(self, pos):
        if self._tree_mode:
            widget = self._staged_tree
            item = widget.itemAt(pos)
            if not item:
                return
            entry_data = item.data(0, Qt.ItemDataRole.UserRole)
            if not entry_data or not isinstance(entry_data, FileEntry):
                return
            selected = self._get_selected_paths_from_tree(widget)
            single_entry = entry_data
        else:
            widget = self._staged_list
            index = widget.indexAt(pos)
            if not index.isValid():
                return
            selected = self._get_staged_selected()
            single_entry = self._entry_from_proxy(
                index, self._staged_model, self._staged_proxy
            )
            if not single_entry:
                return

        menu = QMenu(self)

        if len(selected) > 1:
            unstage_action = menu.addAction(
                f"Unstage {len(selected)} Selected"
            )
            unstage_action.triggered.connect(
                lambda: self.unstage_files_requested.emit(selected)
            )
        else:
            entry = single_entry
            unstage_action = menu.addAction(f"Unstage '{entry.path}'")
            unstage_action.triggered.connect(
                lambda: self.unstage_file_requested.emit(entry.path)
            )
            menu.addSeparator()
            blame_action = menu.addAction(f"Blame '{entry.path}'")
            blame_action.triggered.connect(
                lambda: self.blame_requested.emit(entry.path)
            )
            history_action = menu.addAction(
                f"File History '{entry.path}'"
            )
            history_action.triggered.connect(
                lambda: self.file_history_requested.emit(entry.path)
            )
            menu.addSeparator()
            reveal_action = menu.addAction("Reveal in History")
            reveal_action.triggered.connect(
                lambda: self.reveal_in_history_requested.emit(entry.path)
            )
            menu.addSeparator()
            copy_path_action = menu.addAction("Copy File Path")
            copy_path_action.triggered.connect(
                lambda: QApplication.clipboard().setText(entry.path)
            )

        menu.exec(widget.mapToGlobal(pos))

    # ── Public API ────────────────────────────────────────────────────

    def get_selected_file(self) -> str | None:
        """Return the path of the currently selected file, or None."""
        if self._tree_mode:
            for tree in (self._unstaged_tree, self._staged_tree):
                items = tree.selectedItems()
                if items:
                    entry = items[0].data(0, Qt.ItemDataRole.UserRole)
                    if isinstance(entry, FileEntry):
                        return entry.path
        else:
            for view, model, proxy in (
                (self._unstaged_list, self._unstaged_model, self._unstaged_proxy),
                (self._staged_list, self._staged_model, self._staged_proxy),
            ):
                indexes = view.selectionModel().selectedRows()
                if indexes:
                    entry = self._entry_from_proxy(indexes[0], model, proxy)
                    if entry:
                        return entry.path
        return None

    # ── Properties ───────────────────────────────────────────────────

    def _on_stash_selected(self, paths: list[str]):
        """Show input dialog for stash message, then emit stash signal."""
        from PySide6.QtWidgets import QInputDialog

        message, ok = QInputDialog.getText(
            self, "Stash Selected Files",
            f"Stash message for {len(paths)} file(s):",
        )
        if ok:
            self.stash_files_requested.emit(paths, message)

    def _confirm_batch_discard(self, paths: list[str]):
        """Show confirmation before discarding multiple files."""
        file_list = "\n".join(f"  - {p}" for p in paths[:20])
        if len(paths) > 20:
            file_list += f"\n  ... and {len(paths) - 20} more"
        reply = QMessageBox.question(
            self,
            "Discard Changes",
            f"Discard changes in {len(paths)} files?\n\n{file_list}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply == QMessageBox.StandardButton.Yes:
            for p in paths:
                self.discard_file_requested.emit(p)

    @property
    def unstaged_count(self) -> int:
        return self._unstaged_model.rowCount()

    @property
    def staged_count(self) -> int:
        return self._staged_model.rowCount()
