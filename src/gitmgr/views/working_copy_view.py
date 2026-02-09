"""Working copy view showing unstaged and staged file lists."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListView,
    QMenu,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import FileEntry
from gitmgr.models.file_status_model import FileStatusModel, FileStatusRole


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

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        splitter = QSplitter(Qt.Orientation.Vertical)

        # Unstaged section
        unstaged_widget = QWidget()
        unstaged_layout = QVBoxLayout(unstaged_widget)
        unstaged_layout.setContentsMargins(0, 0, 0, 0)

        unstaged_header = QHBoxLayout()
        self._unstaged_label = QLabel("Unstaged Changes (0)")
        self._unstaged_label.setStyleSheet("font-weight: bold;")
        unstaged_header.addWidget(self._unstaged_label)
        unstaged_header.addStretch()

        stage_all_btn = QPushButton("Stage All")
        stage_all_btn.setFixedWidth(110)
        stage_all_btn.clicked.connect(self.stage_all_requested)
        unstaged_header.addWidget(stage_all_btn)

        unstaged_layout.addLayout(unstaged_header)

        self._unstaged_model = FileStatusModel(self)
        self._unstaged_list = QListView()
        self._unstaged_list.setModel(self._unstaged_model)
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
        unstaged_layout.addWidget(self._unstaged_list)

        splitter.addWidget(unstaged_widget)

        # Staged section
        staged_widget = QWidget()
        staged_layout = QVBoxLayout(staged_widget)
        staged_layout.setContentsMargins(0, 0, 0, 0)

        staged_header = QHBoxLayout()
        self._staged_label = QLabel("Staged Changes (0)")
        self._staged_label.setStyleSheet("font-weight: bold;")
        staged_header.addWidget(self._staged_label)
        staged_header.addStretch()

        unstage_all_btn = QPushButton("Unstage All")
        unstage_all_btn.setFixedWidth(110)
        unstage_all_btn.clicked.connect(self.unstage_all_requested)
        staged_header.addWidget(unstage_all_btn)

        staged_layout.addLayout(staged_header)

        self._staged_model = FileStatusModel(self)
        self._staged_list = QListView()
        self._staged_list.setModel(self._staged_model)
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
        staged_layout.addWidget(self._staged_list)

        splitter.addWidget(staged_widget)

        layout.addWidget(splitter)

    def refresh(self, unstaged: list[FileEntry], staged: list[FileEntry]):
        """Update both file lists."""
        self._unstaged_model.refresh(unstaged)
        self._staged_model.refresh(staged)
        self._unstaged_label.setText(f"Unstaged Changes ({len(unstaged)})")
        self._staged_label.setText(f"Staged Changes ({len(staged)})")

    def _get_selected_paths(self, list_view: QListView, model: FileStatusModel) -> list[str]:
        """Get paths from all selected items in a list view."""
        paths = []
        for index in list_view.selectionModel().selectedIndexes():
            entry = model.entry_at(index.row())
            if entry:
                paths.append(entry.path)
        return paths

    @Slot()
    def _on_unstaged_clicked(self, index):
        entry = self._unstaged_model.entry_at(index.row())
        if entry:
            self.file_selected.emit(entry)

    @Slot()
    def _on_staged_clicked(self, index):
        entry = self._staged_model.entry_at(index.row())
        if entry:
            self.file_selected.emit(entry)

    @Slot()
    def _on_unstaged_double_clicked(self, index):
        entry = self._unstaged_model.entry_at(index.row())
        if entry:
            self.stage_file_requested.emit(entry.path)

    @Slot()
    def _on_staged_double_clicked(self, index):
        entry = self._staged_model.entry_at(index.row())
        if entry:
            self.unstage_file_requested.emit(entry.path)

    @Slot()
    def _on_unstaged_context_menu(self, pos):
        index = self._unstaged_list.indexAt(pos)
        if not index.isValid():
            return

        selected = self._get_selected_paths(
            self._unstaged_list, self._unstaged_model
        )
        menu = QMenu(self)

        if len(selected) > 1:
            # Multi-file actions
            stage_action = menu.addAction(f"Stage {len(selected)} Selected")
            stage_action.triggered.connect(
                lambda: self.stage_files_requested.emit(selected)
            )
            discard_action = menu.addAction(
                f"Discard {len(selected)} Selected"
            )
            discard_action.triggered.connect(
                lambda: [
                    self.discard_file_requested.emit(p) for p in selected
                ]
            )
        else:
            entry = self._unstaged_model.entry_at(index.row())
            if not entry:
                return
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

        menu.exec(self._unstaged_list.mapToGlobal(pos))

    @Slot()
    def _on_staged_context_menu(self, pos):
        index = self._staged_list.indexAt(pos)
        if not index.isValid():
            return

        selected = self._get_selected_paths(
            self._staged_list, self._staged_model
        )
        menu = QMenu(self)

        if len(selected) > 1:
            unstage_action = menu.addAction(
                f"Unstage {len(selected)} Selected"
            )
            unstage_action.triggered.connect(
                lambda: self.unstage_files_requested.emit(selected)
            )
        else:
            entry = self._staged_model.entry_at(index.row())
            if not entry:
                return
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

        menu.exec(self._staged_list.mapToGlobal(pos))

    @property
    def unstaged_count(self) -> int:
        return self._unstaged_model.rowCount()

    @property
    def staged_count(self) -> int:
        return self._staged_model.rowCount()
