"""Preferences dialog with General, Accounts, and SSH Keys tabs."""

from __future__ import annotations

import os
import subprocess
from gitmgr.core import subprocess_env

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.credentials import list_ssh_keys
from gitmgr.core.external_tools import detect_diff_tools, detect_merge_tools
from gitmgr.core.datatypes import SSHKeyInfo
from gitmgr.utils.settings import SettingsManager
from gitmgr.utils.theme import apply_theme, available_themes, current_theme
from gitmgr.views.credentials_dialog import CredentialsWidget


class PreferencesDialog(QDialog):
    """Application preferences with tabbed sections.

    Tabs:
    - General: Theme, font size, auto-fetch interval, auto-stash
    - Accounts: HTTPS credential management
    - SSH Keys: Key discovery, default key, per-host overrides, generate/copy
    """

    settings_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setMinimumSize(600, 500)
        self._settings = SettingsManager()
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        tabs = QTabWidget()

        self._general_tab = _GeneralTab(self._settings, self)
        self._general_tab.setting_changed.connect(self.settings_changed.emit)
        # Scrolls when the window is shorter than the settings, instead of
        # squeezing rows on top of each other.
        general_scroll = QScrollArea()
        general_scroll.setWidget(self._general_tab)
        general_scroll.setWidgetResizable(True)
        general_scroll.setFrameShape(QFrame.Shape.NoFrame)
        general_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        tabs.addTab(general_scroll, "General")

        self._accounts_tab = CredentialsWidget(self)
        tabs.addTab(self._accounts_tab, "Accounts")

        self._ssh_tab = _SSHKeysTab(self._settings, self)
        self._ssh_tab.setting_changed.connect(self.settings_changed.emit)
        tabs.addTab(self._ssh_tab, "SSH Keys")

        self._templates_tab = _TemplatesTab(self._settings, self)
        self._templates_tab.setting_changed.connect(self.settings_changed.emit)
        tabs.addTab(self._templates_tab, "Templates")

        self._profiles_tab = _ProfilesTab(self._settings, self)
        self._profiles_tab.setting_changed.connect(self.settings_changed.emit)
        tabs.addTab(self._profiles_tab, "Profiles")

        layout.addWidget(tabs)

        # Close button
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(close_btn)
        layout.addLayout(btn_layout)
        self._fit_to_screen()

    def _fit_to_screen(self):
        """Open tall enough to show every General setting, if the screen
        allows; otherwise the tab scrolls."""
        chrome = self.sizeHint().height() - self._general_tab.sizeHint().height()
        wanted = self._general_tab.sizeHint().height() + max(chrome, 0) + 8
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            wanted = min(wanted, int(screen.availableGeometry().height() * 0.9))
        self.resize(max(self.minimumWidth(), 640), max(wanted, self.minimumHeight()))


def _fit_buttons_to_text(buttons: list[QPushButton]) -> None:
    """Give buttons one width that fits the widest label in the current
    font, instead of fixed pixel widths that clip on larger fonts."""
    if not buttons:
        return
    width = max(b.sizeHint().width() for b in buttons)
    for b in buttons:
        b.setFixedWidth(width)


def _align_form_labels(forms: list[QFormLayout]) -> None:
    """Make every form's label column the same width so fields line up
    across sections."""
    labels = []
    for form in forms:
        for row in range(form.rowCount()):
            item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
            if item is not None and item.widget() is not None:
                labels.append(item.widget())
    if not labels:
        return
    width = max(lbl.sizeHint().width() for lbl in labels)
    for lbl in labels:
        lbl.setMinimumWidth(width)


class _GeneralTab(QWidget):
    """General preferences: theme, font size, auto-fetch, diff mode, auto-stash."""

    setting_changed = Signal()

    def __init__(self, settings: SettingsManager, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Every section is a group with its own form; their label columns
        # are made the same width afterwards so all fields line up.
        general_group = QGroupBox("Appearance && Behavior")
        form = QFormLayout(general_group)

        # Theme
        self._theme_combo = QComboBox()
        themes = available_themes()
        self._theme_combo.addItems(themes)
        cur = current_theme()
        if cur in themes:
            self._theme_combo.setCurrentText(cur)
        self._theme_combo.currentTextChanged.connect(self._on_theme_changed)
        form.addRow("Theme:", self._theme_combo)

        # Font size
        self._font_spin = QSpinBox()
        self._font_spin.setRange(8, 24)
        self._font_spin.setValue(self._settings.font_size)
        self._font_spin.valueChanged.connect(self._on_font_changed)
        form.addRow("Font size:", self._font_spin)

        # Auto-fetch interval
        self._fetch_spin = QSpinBox()
        self._fetch_spin.setRange(0, 3600)
        self._fetch_spin.setSuffix(" seconds")
        self._fetch_spin.setSpecialValueText("Disabled")
        self._fetch_spin.setValue(self._settings.auto_fetch_interval_seconds)
        self._fetch_spin.valueChanged.connect(self._on_fetch_changed)
        form.addRow("Auto-fetch interval:", self._fetch_spin)

        # Diff mode
        self._diff_combo = QComboBox()
        self._diff_combo.addItems(["unified", "side_by_side"])
        self._diff_combo.setCurrentText(self._settings.diff_mode)
        self._diff_combo.currentTextChanged.connect(self._on_diff_changed)
        form.addRow("Diff mode:", self._diff_combo)

        # Auto-stash
        self._stash_check = QCheckBox("Stash dirty changes before checkout")
        self._stash_check.setChecked(self._settings.auto_stash_enabled)
        self._stash_check.toggled.connect(self._on_stash_changed)
        form.addRow("Auto-stash:", self._stash_check)

        layout.addWidget(general_group)

        # External tools section
        tools_group = QGroupBox("External Tools")
        tools_form = QFormLayout(tools_group)
        self._tool_buttons: list[QPushButton] = []

        self._diff_tool_combo = QComboBox()
        self._diff_tool_combo.setEditable(True)
        self._diff_tool_combo.addItem("(None)")
        for tool in detect_diff_tools():
            self._diff_tool_combo.addItem(tool)
        saved_diff = self._settings.external_diff_tool
        if saved_diff:
            idx = self._diff_tool_combo.findText(saved_diff)
            if idx >= 0:
                self._diff_tool_combo.setCurrentIndex(idx)
            else:
                self._diff_tool_combo.setEditText(saved_diff)
        self._diff_tool_combo.currentTextChanged.connect(self._on_diff_tool_changed)
        tools_form.addRow(
            "Diff tool:",
            self._make_tool_row(self._diff_tool_combo),
        )

        self._merge_tool_combo = QComboBox()
        self._merge_tool_combo.setEditable(True)
        self._merge_tool_combo.addItem("(None)")
        for tool in detect_merge_tools():
            self._merge_tool_combo.addItem(tool)
        saved_merge = self._settings.external_merge_tool
        if saved_merge:
            idx = self._merge_tool_combo.findText(saved_merge)
            if idx >= 0:
                self._merge_tool_combo.setCurrentIndex(idx)
            else:
                self._merge_tool_combo.setEditText(saved_merge)
        self._merge_tool_combo.currentTextChanged.connect(self._on_merge_tool_changed)
        tools_form.addRow(
            "Merge tool:",
            self._make_tool_row(self._merge_tool_combo),
        )

        # External editor
        self._editor_edit = QLineEdit()
        self._editor_edit.setPlaceholderText("Auto-detect (code, subl, vim...)")
        self._editor_edit.setText(self._settings.external_editor)
        self._editor_edit.textChanged.connect(self._on_editor_changed)
        detect_btn = QPushButton("Detect")
        detect_btn.clicked.connect(self._on_detect_editor)
        self._tool_buttons.append(detect_btn)
        editor_row = QHBoxLayout()
        editor_row.setContentsMargins(0, 0, 0, 0)
        editor_row.addWidget(self._editor_edit)
        editor_row.addWidget(detect_btn)
        tools_form.addRow("Editor:", editor_row)
        _fit_buttons_to_text(self._tool_buttons)

        layout.addWidget(tools_group)

        # Pull / Diff section
        pull_group = QGroupBox("Pull && Diff")
        pull_form = QFormLayout(pull_group)

        self._pull_combo = QComboBox()
        self._pull_combo.addItems(["merge", "rebase", "ff-only"])
        self._pull_combo.setCurrentText(self._settings.pull_strategy)
        self._pull_combo.currentTextChanged.connect(self._on_pull_strategy_changed)
        pull_form.addRow("Pull strategy:", self._pull_combo)

        self._algo_combo = QComboBox()
        self._algo_combo.addItems(["myers", "patience", "minimal", "histogram"])
        self._algo_combo.setCurrentText(self._settings.diff_algorithm)
        self._algo_combo.currentTextChanged.connect(self._on_diff_algo_changed)
        pull_form.addRow("Diff algorithm:", self._algo_combo)

        self._max_diff_spin = QSpinBox()
        self._max_diff_spin.setRange(64, 10240)
        self._max_diff_spin.setSuffix(" KB")
        self._max_diff_spin.setValue(self._settings.max_diff_file_size_kb)
        self._max_diff_spin.valueChanged.connect(self._on_max_diff_changed)
        pull_form.addRow("Max diff file size:", self._max_diff_spin)

        layout.addWidget(pull_group)

        # Commit section
        commit_group = QGroupBox("Commit")
        commit_form = QFormLayout(commit_group)

        self._gpg_check = QCheckBox("Sign commits with GPG")
        self._gpg_check.setChecked(self._settings.gpg_sign_commits)
        self._gpg_check.toggled.connect(self._on_gpg_toggled)
        commit_form.addRow(QLabel(), self._gpg_check)

        self._gpg_key_edit = QLineEdit()
        self._gpg_key_edit.setPlaceholderText("GPG Key ID")
        self._gpg_key_edit.setText(self._settings.gpg_key_id)
        self._gpg_key_edit.setEnabled(self._settings.gpg_sign_commits)
        self._gpg_key_edit.textChanged.connect(self._on_gpg_key_changed)
        commit_form.addRow("GPG Key ID:", self._gpg_key_edit)

        self._subject_spin = QSpinBox()
        self._subject_spin.setRange(50, 100)
        self._subject_spin.setValue(self._settings.commit_subject_limit)
        self._subject_spin.valueChanged.connect(self._on_subject_limit_changed)
        commit_form.addRow("Subject line limit:", self._subject_spin)

        layout.addWidget(commit_group)

        # Stale branch threshold
        stale_group = QGroupBox("Stale Branches")
        stale_form = QFormLayout(stale_group)
        self._stale_spin = QSpinBox()
        self._stale_spin.setRange(7, 365)
        self._stale_spin.setSuffix(" days")
        self._stale_spin.setValue(self._settings.stale_branch_threshold_days)
        self._stale_spin.valueChanged.connect(self._on_stale_changed)
        stale_form.addRow("Consider stale after:", self._stale_spin)
        layout.addWidget(stale_group)

        # Safety
        safety_group = QGroupBox("Safety")
        safety_form = QFormLayout(safety_group)
        self._confirm_check = QCheckBox("Confirm destructive operations")
        self._confirm_check.setChecked(self._settings.confirm_destructive_ops)
        self._confirm_check.toggled.connect(self._on_confirm_changed)
        safety_form.addRow(QLabel(), self._confirm_check)
        layout.addWidget(safety_group)

        # Updates
        updates_group = QGroupBox("Updates")
        updates_form = QFormLayout(updates_group)
        self._update_check = QCheckBox("Check for updates automatically")
        self._update_check.setToolTip(
            "Once a day at startup, ask GitHub whether a newer GitMgr release "
            "is out. Help ▸ Check for Updates checks right away."
        )
        self._update_check.setChecked(self._settings.check_updates_automatically)
        self._update_check.toggled.connect(self._on_update_check_changed)
        updates_form.addRow(QLabel(), self._update_check)
        layout.addWidget(updates_group)

        layout.addStretch()
        _align_form_labels([form, tools_form, pull_form, commit_form,
                            stale_form, safety_form, updates_form])

    def _make_tool_row(self, combo: QComboBox) -> QWidget:
        browse_btn = QPushButton("Browse\u2026")
        browse_btn.clicked.connect(lambda: self._browse_tool(combo))
        self._tool_buttons.append(browse_btn)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(combo)
        row.addWidget(browse_btn)
        wrapper = QWidget()
        wrapper.setLayout(row)
        return wrapper

    def _browse_tool(self, combo: QComboBox):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Tool Executable",
            "",
            "Executables (*);;All Files (*)",
        )
        if path:
            combo.setEditText(path)

    @Slot(str)
    def _on_theme_changed(self, name: str):
        apply_theme(name)
        self.setting_changed.emit()

    @Slot(int)
    def _on_font_changed(self, size: int):
        self._settings.font_size = size
        self.setting_changed.emit()

    @Slot(int)
    def _on_fetch_changed(self, seconds: int):
        self._settings.auto_fetch_interval_seconds = seconds
        self.setting_changed.emit()

    @Slot(str)
    def _on_diff_changed(self, mode: str):
        self._settings.diff_mode = mode
        self.setting_changed.emit()

    @Slot(bool)
    def _on_stash_changed(self, enabled: bool):
        self._settings.auto_stash_enabled = enabled
        self.setting_changed.emit()

    @Slot(str)
    def _on_diff_tool_changed(self, tool: str):
        val = "" if tool == "(None)" else tool
        self._settings.external_diff_tool = val
        self.setting_changed.emit()

    @Slot(str)
    def _on_merge_tool_changed(self, tool: str):
        val = "" if tool == "(None)" else tool
        self._settings.external_merge_tool = val
        self.setting_changed.emit()

    @Slot(str)
    def _on_editor_changed(self, editor: str):
        self._settings.external_editor = editor
        self.setting_changed.emit()

    @Slot()
    def _on_detect_editor(self):
        from gitmgr.core.editor_ops import detect_editor
        editor = detect_editor()
        if editor:
            self._editor_edit.setText(editor)

    @Slot(str)
    def _on_pull_strategy_changed(self, strategy: str):
        self._settings.pull_strategy = strategy
        self.setting_changed.emit()

    @Slot(str)
    def _on_diff_algo_changed(self, algo: str):
        self._settings.diff_algorithm = algo
        self.setting_changed.emit()

    @Slot(int)
    def _on_max_diff_changed(self, size: int):
        self._settings.max_diff_file_size_kb = size
        self.setting_changed.emit()

    @Slot(bool)
    def _on_gpg_toggled(self, checked: bool):
        self._settings.gpg_sign_commits = checked
        self._gpg_key_edit.setEnabled(checked)
        self.setting_changed.emit()

    @Slot(str)
    def _on_gpg_key_changed(self, key_id: str):
        self._settings.gpg_key_id = key_id
        self.setting_changed.emit()

    @Slot(int)
    def _on_subject_limit_changed(self, limit: int):
        self._settings.commit_subject_limit = limit
        self.setting_changed.emit()

    @Slot(bool)
    def _on_confirm_changed(self, confirm: bool):
        self._settings.confirm_destructive_ops = confirm
        self.setting_changed.emit()

    @Slot(int)
    def _on_stale_changed(self, days: int):
        self._settings.stale_branch_threshold_days = days
        self.setting_changed.emit()

    @Slot(bool)
    def _on_update_check_changed(self, enabled: bool):
        self._settings.check_updates_automatically = enabled
        self.setting_changed.emit()


class _SSHKeysTab(QWidget):
    """SSH key management: discovery, default key, per-host overrides, generate."""

    setting_changed = Signal()

    def __init__(self, settings: SettingsManager, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._keys: list[SSHKeyInfo] = []
        self._setup_ui()
        self._refresh_keys()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Discovered keys section
        keys_group = QGroupBox("Discovered SSH Keys")
        keys_layout = QVBoxLayout(keys_group)

        self._keys_table = QTableWidget()
        self._keys_table.setColumnCount(4)
        self._keys_table.setHorizontalHeaderLabels(
            ["Name", "Type", "Fingerprint", "Path"]
        )
        self._keys_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self._keys_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._keys_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.Stretch
        )
        self._keys_table.verticalHeader().hide()
        keys_layout.addWidget(self._keys_table)

        keys_btn_layout = QHBoxLayout()
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self._refresh_keys)
        keys_btn_layout.addWidget(refresh_btn)

        copy_btn = QPushButton("Copy Public Key")
        copy_btn.clicked.connect(self._copy_public_key)
        keys_btn_layout.addWidget(copy_btn)

        generate_btn = QPushButton("Generate SSH Key...")
        generate_btn.clicked.connect(self._generate_key)
        keys_btn_layout.addWidget(generate_btn)

        keys_btn_layout.addStretch()
        keys_layout.addLayout(keys_btn_layout)
        layout.addWidget(keys_group)

        # Default key selection
        default_group = QGroupBox("Default Key")
        default_layout = QFormLayout(default_group)

        self._default_combo = QComboBox()
        self._default_combo.currentIndexChanged.connect(self._on_default_changed)
        default_layout.addRow("Default SSH key:", self._default_combo)
        layout.addWidget(default_group)

        # Per-host overrides
        host_group = QGroupBox("Per-Host Key Overrides")
        host_layout = QVBoxLayout(host_group)

        self._host_table = QTableWidget()
        self._host_table.setColumnCount(2)
        self._host_table.setHorizontalHeaderLabels(["Host", "Key"])
        self._host_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self._host_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._host_table.horizontalHeader().setStretchLastSection(True)
        self._host_table.verticalHeader().hide()
        host_layout.addWidget(self._host_table)

        host_btn_layout = QHBoxLayout()
        self._host_edit = QLineEdit()
        self._host_edit.setPlaceholderText("hostname (e.g. github.com)")
        host_btn_layout.addWidget(self._host_edit)

        self._host_key_combo = QComboBox()
        host_btn_layout.addWidget(self._host_key_combo)

        add_btn = QPushButton("Add")
        add_btn.clicked.connect(self._add_host_override)
        host_btn_layout.addWidget(add_btn)

        remove_btn = QPushButton("Remove")
        remove_btn.clicked.connect(self._remove_host_override)
        host_btn_layout.addWidget(remove_btn)

        host_layout.addLayout(host_btn_layout)
        layout.addWidget(host_group)

    @Slot()
    def _refresh_keys(self):
        """Re-scan SSH keys and update all UI elements."""
        self._keys = list_ssh_keys()
        self._keys_table.setRowCount(len(self._keys))
        for row, key in enumerate(self._keys):
            self._keys_table.setItem(row, 0, QTableWidgetItem(key.name))
            self._keys_table.setItem(row, 1, QTableWidgetItem(key.key_type))
            self._keys_table.setItem(row, 2, QTableWidgetItem(key.fingerprint))
            self._keys_table.setItem(row, 3, QTableWidgetItem(key.private_path))

        # Update default key combo
        self._default_combo.blockSignals(True)
        self._default_combo.clear()
        self._default_combo.addItem("(Auto-detect)", "")
        for key in self._keys:
            self._default_combo.addItem(key.name, key.private_path)
        # Restore saved selection
        saved = self._settings.default_ssh_key
        for i in range(self._default_combo.count()):
            if self._default_combo.itemData(i) == saved:
                self._default_combo.setCurrentIndex(i)
                break
        self._default_combo.blockSignals(False)

        # Update host key combo
        self._host_key_combo.clear()
        for key in self._keys:
            self._host_key_combo.addItem(key.name, key.private_path)

        # Refresh host overrides table
        self._refresh_host_table()

    def _refresh_host_table(self):
        """Reload per-host overrides from settings."""
        host_keys = self._settings.ssh_host_keys
        self._host_table.setRowCount(len(host_keys))
        for row, (host, key_path) in enumerate(host_keys.items()):
            self._host_table.setItem(row, 0, QTableWidgetItem(host))
            # Show key name if we can match it
            name = os.path.basename(key_path)
            self._host_table.setItem(row, 1, QTableWidgetItem(name))

    @Slot()
    def _copy_public_key(self):
        """Copy the selected key's public key to clipboard."""
        row = self._keys_table.currentRow()
        if row < 0 or row >= len(self._keys):
            QMessageBox.information(self, "No Key Selected", "Select a key first.")
            return
        key = self._keys[row]
        if not key.has_public_key:
            QMessageBox.warning(
                self, "No Public Key",
                f"Key '{key.name}' has no .pub file.",
            )
            return
        try:
            content = open(key.public_path).read().strip()
            clipboard = QApplication.clipboard()
            clipboard.setText(content)
            QMessageBox.information(
                self, "Copied",
                f"Public key for '{key.name}' copied to clipboard.",
            )
        except OSError as exc:
            QMessageBox.warning(self, "Error", str(exc))

    @Slot()
    def _generate_key(self):
        """Generate a new SSH key via ssh-keygen."""
        dialog = _GenerateKeyDialog(self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return

        key_type = dialog.key_type
        comment = dialog.comment
        passphrase = dialog.passphrase

        ssh_dir = os.path.expanduser("~/.ssh")
        os.makedirs(ssh_dir, exist_ok=True)

        # Determine filename
        name = f"id_{key_type}" if key_type in ("ed25519", "rsa") else f"id_{key_type}"
        path = os.path.join(ssh_dir, name)

        # Avoid overwriting existing keys
        if os.path.exists(path):
            counter = 2
            while os.path.exists(f"{path}_{counter}"):
                counter += 1
            path = f"{path}_{counter}"

        cmd = ["ssh-keygen", "-t", key_type, "-f", path, "-N", passphrase]
        if comment:
            cmd.extend(["-C", comment])

        try:
            result = subprocess_env.run(
                cmd, capture_output=True, text=True, timeout=30,
            )
            if result.returncode != 0:
                QMessageBox.warning(
                    self, "Generation Failed",
                    f"ssh-keygen failed:\n{result.stderr}",
                )
                return
            QMessageBox.information(
                self, "Key Generated",
                f"SSH key generated at:\n{path}",
            )
            self._refresh_keys()
        except FileNotFoundError:
            QMessageBox.warning(
                self, "ssh-keygen Not Found",
                "ssh-keygen is not installed or not in PATH.",
            )
        except subprocess.TimeoutExpired:
            QMessageBox.warning(self, "Timeout", "Key generation timed out.")

    @Slot(int)
    def _on_default_changed(self, index: int):
        key_path = self._default_combo.itemData(index) or ""
        self._settings.default_ssh_key = key_path
        self.setting_changed.emit()

    @Slot()
    def _add_host_override(self):
        host = self._host_edit.text().strip()
        if not host:
            return
        key_path = self._host_key_combo.currentData()
        if not key_path:
            return
        self._settings.set_ssh_host_key(host, key_path)
        self._host_edit.clear()
        self._refresh_host_table()
        self.setting_changed.emit()

    @Slot()
    def _remove_host_override(self):
        row = self._host_table.currentRow()
        if row < 0:
            return
        host_item = self._host_table.item(row, 0)
        if host_item:
            self._settings.remove_ssh_host_key(host_item.text())
            self._refresh_host_table()
            self.setting_changed.emit()


class _GenerateKeyDialog(QDialog):
    """Small dialog for SSH key generation parameters."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Generate SSH Key")
        self.setMinimumWidth(400)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self._type_combo = QComboBox()
        self._type_combo.addItems(["ed25519", "rsa"])
        form.addRow("Key type:", self._type_combo)

        self._comment_edit = QLineEdit()
        self._comment_edit.setPlaceholderText("user@host (optional)")
        form.addRow("Comment:", self._comment_edit)

        self._passphrase_edit = QLineEdit()
        self._passphrase_edit.setPlaceholderText("Leave empty for no passphrase")
        self._passphrase_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Passphrase:", self._passphrase_edit)

        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        ok_btn = QPushButton("Generate")
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self.accept)
        btn_layout.addWidget(ok_btn)
        layout.addLayout(btn_layout)

    @property
    def key_type(self) -> str:
        return self._type_combo.currentText()

    @property
    def comment(self) -> str:
        return self._comment_edit.text().strip()

    @property
    def passphrase(self) -> str:
        return self._passphrase_edit.text()


class _TemplatesTab(QWidget):
    """Commit message templates management."""

    setting_changed = Signal()

    def __init__(self, settings: SettingsManager, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._setup_ui()
        self._refresh_list()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Template list
        self._table = QTableWidget()
        self._table.setColumnCount(1)
        self._table.setHorizontalHeaderLabels(["Template Name"])
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.verticalHeader().hide()
        self._table.currentCellChanged.connect(self._on_selection_changed)
        layout.addWidget(self._table, 1)

        # Name + content editor
        form = QFormLayout()
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("Template name")
        form.addRow("Name:", self._name_edit)

        self._content_edit = QPlainTextEdit()
        self._content_edit.setPlaceholderText(
            "Template content...\n"
            "Variables: {branch}, {date}, {author}"
        )
        self._content_edit.setMaximumHeight(100)
        form.addRow("Content:", self._content_edit)
        layout.addLayout(form)

        # Buttons
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("Add")
        add_btn.clicked.connect(self._on_add)
        btn_layout.addWidget(add_btn)

        update_btn = QPushButton("Update")
        update_btn.clicked.connect(self._on_update)
        btn_layout.addWidget(update_btn)

        remove_btn = QPushButton("Remove")
        remove_btn.clicked.connect(self._on_remove)
        btn_layout.addWidget(remove_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

    def _refresh_list(self):
        templates = self._settings.commit_templates
        self._table.setRowCount(len(templates))
        for row, tmpl in enumerate(templates):
            self._table.setItem(row, 0, QTableWidgetItem(tmpl.get("name", "")))

    def _on_selection_changed(self, row, col, prev_row, prev_col):
        if row < 0:
            return
        templates = self._settings.commit_templates
        if row < len(templates):
            tmpl = templates[row]
            self._name_edit.setText(tmpl.get("name", ""))
            self._content_edit.setPlainText(tmpl.get("content", ""))

    @Slot()
    def _on_add(self):
        name = self._name_edit.text().strip()
        content = self._content_edit.toPlainText()
        if not name:
            return
        templates = self._settings.commit_templates
        templates.append({"name": name, "content": content})
        self._settings.commit_templates = templates
        self._refresh_list()
        self._name_edit.clear()
        self._content_edit.clear()
        self.setting_changed.emit()

    @Slot()
    def _on_update(self):
        row = self._table.currentRow()
        if row < 0:
            return
        templates = self._settings.commit_templates
        if row < len(templates):
            templates[row] = {
                "name": self._name_edit.text().strip(),
                "content": self._content_edit.toPlainText(),
            }
            self._settings.commit_templates = templates
            self._refresh_list()
            self.setting_changed.emit()

    @Slot()
    def _on_remove(self):
        row = self._table.currentRow()
        if row < 0:
            return
        templates = self._settings.commit_templates
        if row < len(templates):
            templates.pop(row)
            self._settings.commit_templates = templates
            self._refresh_list()
            self._name_edit.clear()
            self._content_edit.clear()
            self.setting_changed.emit()


class _ProfilesTab(QWidget):
    """User profiles (committer identity) management."""

    setting_changed = Signal()

    def __init__(self, settings: SettingsManager, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._setup_ui()
        self._refresh_list()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Profile table
        self._table = QTableWidget()
        self._table.setColumnCount(3)
        self._table.setHorizontalHeaderLabels(["Name", "Display Name", "Email"])
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.verticalHeader().hide()
        self._table.currentCellChanged.connect(self._on_selection_changed)
        layout.addWidget(self._table)

        # Editor fields
        form = QFormLayout()
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("Profile identifier")
        form.addRow("Profile name:", self._name_edit)

        self._display_edit = QLineEdit()
        self._display_edit.setPlaceholderText("Git user.name")
        form.addRow("Display name:", self._display_edit)

        self._email_edit = QLineEdit()
        self._email_edit.setPlaceholderText("Git user.email")
        form.addRow("Email:", self._email_edit)

        self._default_check = QCheckBox("Default profile")
        form.addRow("", self._default_check)
        layout.addLayout(form)

        # Buttons
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("Add")
        add_btn.clicked.connect(self._on_add)
        btn_layout.addWidget(add_btn)

        update_btn = QPushButton("Update")
        update_btn.clicked.connect(self._on_update)
        btn_layout.addWidget(update_btn)

        remove_btn = QPushButton("Remove")
        remove_btn.clicked.connect(self._on_remove)
        btn_layout.addWidget(remove_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

    def _refresh_list(self):
        profiles = self._settings.user_profiles
        self._table.setRowCount(len(profiles))
        for row, profile in enumerate(profiles):
            name = profile.get("name", "")
            if profile.get("is_default"):
                name += " (default)"
            self._table.setItem(row, 0, QTableWidgetItem(name))
            self._table.setItem(
                row, 1, QTableWidgetItem(profile.get("display_name", ""))
            )
            self._table.setItem(
                row, 2, QTableWidgetItem(profile.get("email", ""))
            )

    def _on_selection_changed(self, row, col, prev_row, prev_col):
        if row < 0:
            return
        profiles = self._settings.user_profiles
        if row < len(profiles):
            p = profiles[row]
            self._name_edit.setText(p.get("name", ""))
            self._display_edit.setText(p.get("display_name", ""))
            self._email_edit.setText(p.get("email", ""))
            self._default_check.setChecked(p.get("is_default", False))

    @Slot()
    def _on_add(self):
        name = self._name_edit.text().strip()
        display = self._display_edit.text().strip()
        email = self._email_edit.text().strip()
        if not name or not display:
            return
        profiles = self._settings.user_profiles
        is_default = self._default_check.isChecked()
        if is_default:
            for p in profiles:
                p["is_default"] = False
        profiles.append({
            "name": name, "display_name": display,
            "email": email, "is_default": is_default,
        })
        self._settings.user_profiles = profiles
        self._refresh_list()
        self.setting_changed.emit()

    @Slot()
    def _on_update(self):
        row = self._table.currentRow()
        if row < 0:
            return
        profiles = self._settings.user_profiles
        if row < len(profiles):
            is_default = self._default_check.isChecked()
            if is_default:
                for p in profiles:
                    p["is_default"] = False
            profiles[row] = {
                "name": self._name_edit.text().strip(),
                "display_name": self._display_edit.text().strip(),
                "email": self._email_edit.text().strip(),
                "is_default": is_default,
            }
            self._settings.user_profiles = profiles
            self._refresh_list()
            self.setting_changed.emit()

    @Slot()
    def _on_remove(self):
        row = self._table.currentRow()
        if row < 0:
            return
        profiles = self._settings.user_profiles
        if row < len(profiles):
            profiles.pop(row)
            self._settings.user_profiles = profiles
            self._refresh_list()
            self.setting_changed.emit()
