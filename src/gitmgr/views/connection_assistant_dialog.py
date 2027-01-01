"""Guided GitHub connection assistant for git remotes and the gh CLI."""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from gitmgr.core import subprocess_env
from gitmgr.core.credentials import (
    credential_host,
    get_credential_for_url,
    extract_host,
    get_gh_auth_status,
    get_stored_credential,
    git_credential_approve,
    is_https_url,
    is_ssh_url,
    launch_gh_auth_login,
    list_ssh_keys,
    resolve_preferred_ssh_key,
    check_ssh_connection,
    check_git_remote_access,
    verify_credential,
)
from gitmgr.utils.settings import SettingsManager


class ConnectionAssistantDialog(QDialog):
    """Help users connect GitMgr to GitHub for private repos and PR features."""

    def __init__(
        self,
        parent=None,
        *,
        host: str = "github.com",
        remote_url: str | None = None,
        focus: str = "auto",
    ):
        super().__init__(parent)
        self.setWindowTitle("GitHub Connection Assistant")
        self.setMinimumWidth(560)
        self._host = host or "github.com"
        self._remote_url = remote_url
        # git stores HTTPS logins per host *and port*; SSH keys go by host.
        self._https_host = self._host
        if remote_url and is_https_url(remote_url):
            self._https_host = credential_host(remote_url)
        self._focus = focus
        self._settings = SettingsManager()
        self._verified = False
        self._setup_ui()
        self._refresh_status()

    @property
    def connection_verified(self) -> bool:
        return self._verified

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        intro = QLabel(
            "Set up access for private repositories and GitHub pull requests. "
            "Choose the method that matches your remote URL."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self._summary_label = QLabel()
        self._summary_label.setWordWrap(True)
        self._summary_label.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self._summary_label)

        self._git_group = QGroupBox("Git Remote Access")
        git_layout = QVBoxLayout(self._git_group)

        self._transport_label = QLabel()
        self._transport_label.setWordWrap(True)
        git_layout.addWidget(self._transport_label)

        self._ssh_section = QGroupBox("SSH Authentication")
        ssh_layout = QVBoxLayout(self._ssh_section)

        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("SSH key:"))
        self._ssh_key_combo = QComboBox()
        self._ssh_key_combo.setMinimumWidth(280)
        key_row.addWidget(self._ssh_key_combo, stretch=1)
        ssh_layout.addLayout(key_row)

        ssh_btn_row = QHBoxLayout()
        self._test_ssh_btn = QPushButton("Test SSH")
        self._test_ssh_btn.clicked.connect(self._on_test_ssh)
        ssh_btn_row.addWidget(self._test_ssh_btn)

        self._use_ssh_btn = QPushButton("Use for Host")
        self._use_ssh_btn.clicked.connect(self._on_use_ssh_for_host)
        ssh_btn_row.addWidget(self._use_ssh_btn)

        copy_key_btn = QPushButton("Copy Public Key")
        copy_key_btn.clicked.connect(self._on_copy_public_key)
        ssh_btn_row.addWidget(copy_key_btn)

        add_key_btn = QPushButton("Add Key on GitHub")
        add_key_btn.clicked.connect(self._on_open_github_ssh_settings)
        ssh_btn_row.addWidget(add_key_btn)
        ssh_btn_row.addStretch()
        ssh_layout.addLayout(ssh_btn_row)

        self._ssh_status = QLabel("")
        self._ssh_status.setWordWrap(True)
        ssh_layout.addWidget(self._ssh_status)
        git_layout.addWidget(self._ssh_section)

        self._https_section = QGroupBox("HTTPS Authentication")
        https_layout = QFormLayout(self._https_section)

        self._username_edit = QLineEdit()
        self._username_edit.setPlaceholderText("GitHub username")
        https_layout.addRow("Username:", self._username_edit)

        self._token_edit = QLineEdit()
        self._token_edit.setPlaceholderText("Personal Access Token (repo scope)")
        self._token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        https_layout.addRow("Token:", self._token_edit)

        https_btn_row = QHBoxLayout()
        self._test_https_btn = QPushButton("Test Token")
        self._test_https_btn.clicked.connect(self._on_test_https)
        https_btn_row.addWidget(self._test_https_btn)

        self._save_https_btn = QPushButton("Save Credentials")
        self._save_https_btn.clicked.connect(self._on_save_https)
        https_btn_row.addWidget(self._save_https_btn)
        https_btn_row.addStretch()
        https_layout.addRow(https_btn_row)

        self._https_status = QLabel("")
        self._https_status.setWordWrap(True)
        https_layout.addRow(self._https_status)
        git_layout.addWidget(self._https_section)

        layout.addWidget(self._git_group)

        gh_group = QGroupBox("GitHub CLI (Pull Requests)")
        gh_layout = QVBoxLayout(gh_group)
        self._gh_status = QLabel("")
        self._gh_status.setWordWrap(True)
        gh_layout.addWidget(self._gh_status)

        gh_btn_row = QHBoxLayout()
        self._gh_login_btn = QPushButton("Authenticate with GitHub CLI")
        self._gh_login_btn.clicked.connect(self._on_gh_login)
        gh_btn_row.addWidget(self._gh_login_btn)

        refresh_btn = QPushButton("Refresh Status")
        refresh_btn.clicked.connect(self._refresh_status)
        gh_btn_row.addWidget(refresh_btn)
        gh_btn_row.addStretch()
        gh_layout.addLayout(gh_btn_row)
        layout.addWidget(gh_group)

        verify_row = QHBoxLayout()
        self._verify_btn = QPushButton("Verify Remote Access")
        self._verify_btn.clicked.connect(self._on_verify_remote)
        self._verify_btn.setEnabled(bool(self._remote_url))
        verify_row.addWidget(self._verify_btn)

        self._verify_status = QLabel("")
        self._verify_status.setWordWrap(True)
        verify_row.addWidget(self._verify_status, stretch=1)
        layout.addLayout(verify_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.reject)
        btn_row.addWidget(close_btn)
        done_btn = QPushButton("Done")
        done_btn.clicked.connect(self.accept)
        btn_row.addWidget(done_btn)
        layout.addLayout(btn_row)

        self._populate_ssh_keys()
        self._apply_focus()

    def _apply_focus(self):
        use_ssh = self._should_show_ssh()
        use_https = self._should_show_https()
        self._ssh_section.setVisible(use_ssh)
        self._https_section.setVisible(use_https)

        if self._remote_url:
            if is_ssh_url(self._remote_url):
                self._transport_label.setText(
                    f"Remote URL uses <b>SSH</b>: {self._remote_url}"
                )
            elif is_https_url(self._remote_url):
                self._transport_label.setText(
                    f"Remote URL uses <b>HTTPS</b>: {self._remote_url}"
                )
            else:
                self._transport_label.setText(f"Remote URL: {self._remote_url}")
        else:
            self._transport_label.setText(
                f"Configure access to <b>{self._host}</b> for fetch, push, and pull."
            )

    def _should_show_ssh(self) -> bool:
        if self._focus == "gh":
            return True
        if self._focus == "ssh":
            return True
        if self._focus == "https":
            return False
        if self._remote_url:
            return is_ssh_url(self._remote_url)
        return True

    def _should_show_https(self) -> bool:
        if self._focus == "gh":
            return True
        if self._focus == "https":
            return True
        if self._focus == "ssh":
            return False
        if self._remote_url:
            return is_https_url(self._remote_url)
        return True

    def _populate_ssh_keys(self):
        self._ssh_key_combo.clear()
        keys = list_ssh_keys()
        preferred = resolve_preferred_ssh_key(self._host)
        select_index = 0

        if not keys:
            self._ssh_key_combo.addItem("(No SSH keys found in ~/.ssh)", "")
            self._test_ssh_btn.setEnabled(False)
            self._use_ssh_btn.setEnabled(False)
            return

        for i, key in enumerate(keys):
            label = f"{key.name} ({key.key_type})"
            if key.fingerprint:
                label += f" — {key.fingerprint[:16]}"
            self._ssh_key_combo.addItem(label, key.private_path)
            if preferred and key.private_path == preferred:
                select_index = i

        self._ssh_key_combo.setCurrentIndex(select_index)

        cred = get_stored_credential(self._https_host)
        if cred:
            username, _ = cred
            self._username_edit.setText(username)

    def _selected_ssh_key(self) -> str | None:
        path = self._ssh_key_combo.currentData()
        return path if path else None

    def _refresh_status(self):
        lines = [f"<b>Host:</b> {self._host}"]
        preferred = resolve_preferred_ssh_key(self._host)
        if preferred:
            lines.append(f"<b>SSH key for host:</b> {preferred}")
        else:
            lines.append("<b>SSH key for host:</b> auto-detect")

        cred = get_stored_credential(self._https_host)
        if cred:
            lines.append(
                f"<span style='color:#22863a;'>HTTPS credentials stored "
                f"for {html.escape(cred[0])}@{html.escape(self._https_host)}</span>"
            )
        else:
            lines.append(
                "<span style='color:#57606a;'>No HTTPS credentials stored</span>"
            )

        gh = get_gh_auth_status()
        if not gh["available"]:
            lines.append(
                "<span style='color:#d29922;'>GitHub CLI not installed</span>"
            )
        elif gh["authenticated"]:
            lines.append(
                "<span style='color:#22863a;'>GitHub CLI authenticated</span>"
            )
        else:
            lines.append(
                "<span style='color:#d29922;'>GitHub CLI not authenticated</span>"
            )

        self._summary_label.setText("<br>".join(lines))
        self._gh_status.setText(str(gh.get("detail", "")))
        self._gh_login_btn.setEnabled(bool(gh["available"]))

    @Slot()
    def _on_test_ssh(self):
        key = self._selected_ssh_key()
        self._test_ssh_btn.setEnabled(False)
        self._test_ssh_btn.setText("Testing...")
        QApplication.processEvents()

        ok, message = check_ssh_connection(self._host, key)
        self._test_ssh_btn.setEnabled(True)
        self._test_ssh_btn.setText("Test SSH")

        color = "#22863a" if ok else "#d73a49"
        self._ssh_status.setText(
            f"<span style='color:{color};'>{html.escape(message)}</span>"
        )
        if ok:
            self._verified = True

    @Slot()
    def _on_use_ssh_for_host(self):
        key = self._selected_ssh_key()
        if not key:
            QMessageBox.warning(self, "No Key", "Select an SSH key first.")
            return
        self._settings.set_ssh_host_key(self._host, key)
        self._settings.default_ssh_key = key
        self._ssh_status.setText(
            f"<span style='color:#22863a;'>Using {key} for {self._host}</span>"
        )
        self._refresh_status()

    @Slot()
    def _on_copy_public_key(self):
        key = self._selected_ssh_key()
        if not key:
            return
        pub_path = key + ".pub"
        try:
            content = open(pub_path).read().strip()
        except OSError as exc:
            QMessageBox.warning(self, "Copy Failed", str(exc))
            return
        QApplication.clipboard().setText(content)
        self._ssh_status.setText(
            "<span style='color:#22863a;'>Public key copied to clipboard.</span>"
        )

    @Slot()
    def _on_open_github_ssh_settings(self):
        if self._host == "github.com":
            url = "https://github.com/settings/ssh/new"
        else:
            url = f"https://{self._host}/settings/keys"
        subprocess_env.open_url(url)

    @Slot()
    def _on_test_https(self):
        username = self._username_edit.text().strip()
        token = self._token_edit.text().strip()
        if not username or not token:
            QMessageBox.warning(
                self, "Missing Fields",
                "Enter both username and token.",
            )
            return

        self._test_https_btn.setEnabled(False)
        self._test_https_btn.setText("Testing...")
        QApplication.processEvents()

        ok = verify_credential(self._https_host, username, token)
        self._test_https_btn.setEnabled(True)
        self._test_https_btn.setText("Test Token")

        if ok:
            self._https_status.setText(
                "<span style='color:#22863a;'>Token verified with GitHub API.</span>"
            )
            self._verified = True
        else:
            self._https_status.setText(
                "<span style='color:#d73a49;'>Token verification failed. "
                "Ensure the token has the <b>repo</b> scope for private repos.</span>"
            )

    @Slot()
    def _on_save_https(self):
        username = self._username_edit.text().strip()
        token = self._token_edit.text().strip()
        if not username or not token:
            QMessageBox.warning(
                self, "Missing Fields",
                "Enter both username and token.",
            )
            return

        if git_credential_approve(self._https_host, username, token):
            self._https_status.setText(
                "<span style='color:#22863a;'>Credentials saved to git credential store.</span>"
            )
            self._token_edit.clear()
            self._refresh_status()
            self._verified = True
        else:
            QMessageBox.warning(
                self, "Save Failed",
                "Could not save credentials. Check your git credential helper:\n"
                "  git config --global credential.helper",
            )

    @Slot()
    def _on_gh_login(self):
        self._gh_login_btn.setEnabled(False)
        self._gh_login_btn.setText("Waiting for browser...")
        QApplication.processEvents()

        ok, message = launch_gh_auth_login()
        self._gh_login_btn.setEnabled(True)
        self._gh_login_btn.setText("Authenticate with GitHub CLI")

        color = "#22863a" if ok else "#d73a49"
        self._gh_status.setText(f"<span style='color:{color};'>{message}</span>")
        self._refresh_status()
        if ok:
            self._verified = True

    @Slot()
    def _on_verify_remote(self):
        if not self._remote_url:
            return

        self._verify_btn.setEnabled(False)
        self._verify_btn.setText("Verifying...")
        QApplication.processEvents()

        username = self._username_edit.text().strip() or None
        token = self._token_edit.text().strip() or None
        if not token and is_https_url(self._remote_url):
            cred = get_credential_for_url(self._remote_url)
            if cred:
                username, token = cred

        ok, message = check_git_remote_access(
            self._remote_url,
            username=username,
            password=token,
            preferred_ssh_key=self._selected_ssh_key()
            or resolve_preferred_ssh_key(self._host),
        )

        self._verify_btn.setEnabled(True)
        self._verify_btn.setText("Verify Remote Access")
        color = "#22863a" if ok else "#d73a49"
        self._verify_status.setText(
            f"<span style='color:{color};'>{html.escape(message)}</span>"
        )
        if ok:
            self._verified = True


def show_connection_assistant(
    parent=None,
    *,
    host: str = "github.com",
    remote_url: str | None = None,
    focus: str = "auto",
) -> bool:
    """Open the connection assistant and return True if access was verified."""
    if remote_url and not host:
        host = extract_host(remote_url)
    dialog = ConnectionAssistantDialog(
        parent,
        host=host,
        remote_url=remote_url,
        focus=focus,
    )
    dialog.exec()
    return dialog.connection_verified
