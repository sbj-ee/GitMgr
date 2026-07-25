"""Tests for Git configuration dialog."""

from __future__ import annotations

from gitmgr.core.datatypes import GitConfigEntry, GitConfigInfo
from gitmgr.views.git_config_dialog import GitConfigDialog


def test_dialog_creation(qtbot):
    info = GitConfigInfo(
        git_version="git version 2.43.0",
        global_config_path="/home/user/.gitconfig",
        local_config_path=None,
        repo_path=None,
        summary_entries=(
            GitConfigEntry("user.name", "Alice", "/home/user/.gitconfig"),
            GitConfigEntry("user.email", "alice@example.com", "/home/user/.gitconfig"),
        ),
        all_entries=(
            GitConfigEntry("user.name", "Alice", "/home/user/.gitconfig"),
            GitConfigEntry("user.email", "alice@example.com", "/home/user/.gitconfig"),
            GitConfigEntry("core.editor", "vim", "/home/user/.gitconfig"),
        ),
    )
    dialog = GitConfigDialog(info)
    qtbot.addWidget(dialog)

    assert dialog.windowTitle() == "Git Configuration"
    assert dialog._table.rowCount() == 2


def test_dialog_show_all_settings(qtbot):
    info = GitConfigInfo(
        git_version="git version 2.43.0",
        global_config_path="/home/user/.gitconfig",
        local_config_path="/repo/.git/config",
        repo_path="/repo",
        summary_entries=(GitConfigEntry("user.name", "Alice", "/home/user/.gitconfig"),),
        all_entries=(
            GitConfigEntry("user.name", "Alice", "/home/user/.gitconfig"),
            GitConfigEntry("core.editor", "vim", "/home/user/.gitconfig"),
        ),
    )
    dialog = GitConfigDialog(info)
    qtbot.addWidget(dialog)

    dialog._show_all.setChecked(True)
    assert dialog._table.rowCount() == 2
