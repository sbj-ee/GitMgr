"""Tests for multi-mode command palette."""

from __future__ import annotations

import pytest

from gitmgr.views.command_palette import (
    CommandPalette,
    PaletteCommand,
    MODE_BRANCH,
    MODE_COMMAND,
    MODE_COMMIT,
    MODE_FILE,
)


def test_default_mode_is_command(qtbot):
    """Palette starts in command mode by default."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    assert palette._mode == MODE_COMMAND


def test_at_prefix_switches_to_branch_mode(qtbot):
    """Typing '@' switches palette to branch search mode."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_branches(["main", "feature/test", "develop"])
    palette._input.setText("@feat")
    assert palette._mode == MODE_BRANCH
    assert palette._list.count() == 1  # Only "feature/test"
    assert palette._list.item(0).text() == "feature/test"


def test_hash_prefix_switches_to_commit_mode(qtbot):
    """Typing '#' switches palette to commit search mode."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_commits([("abc12345", "Fix bug"), ("def67890", "Add feature")])
    palette._input.setText("#fix")
    assert palette._mode == MODE_COMMIT
    assert palette._list.count() == 1  # Only "Fix bug"


def test_colon_prefix_switches_to_file_mode(qtbot):
    """Typing ':' switches palette to file search mode."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_files(["src/main.py", "src/utils.py", "README.md"])
    palette._input.setText(":main")
    assert palette._mode == MODE_FILE
    assert palette._list.count() == 1  # Only "src/main.py"
    assert palette._list.item(0).text() == "src/main.py"


def test_gt_prefix_stays_command_mode(qtbot):
    """Typing '>' keeps palette in command mode."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    cmd = PaletteCommand(
        name="Test Command", description="test", callback=lambda: None
    )
    palette.register(cmd)
    palette.set_has_repo(True)
    palette._input.setText(">test")
    assert palette._mode == MODE_COMMAND
    assert palette._list.count() >= 1


def test_branch_selection_emits_signal(qtbot):
    """Selecting a branch emits branch_selected signal."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_branches(["main", "develop"])
    palette._input.setText("@main")

    emitted = []
    palette.branch_selected.connect(lambda name: emitted.append(name))

    assert palette._list.count() > 0
    palette._list.setCurrentRow(0)
    item = palette._list.currentItem()
    palette._on_item_activated(item)

    assert len(emitted) == 1
    assert emitted[0] == "main"


def test_commit_selection_emits_signal(qtbot):
    """Selecting a commit emits commit_selected signal."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_commits([("abc12345def67890", "Fix critical bug")])
    palette._input.setText("#critical")

    emitted = []
    palette.commit_selected.connect(lambda oid: emitted.append(oid))

    assert palette._list.count() > 0
    palette._list.setCurrentRow(0)
    item = palette._list.currentItem()
    palette._on_item_activated(item)

    assert len(emitted) == 1
    assert emitted[0] == "abc12345def67890"


def test_file_selection_emits_signal(qtbot):
    """Selecting a file emits file_selected signal."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_files(["src/main.py", "README.md"])
    palette._input.setText(":README")

    emitted = []
    palette.file_selected.connect(lambda path: emitted.append(path))

    assert palette._list.count() > 0
    palette._list.setCurrentRow(0)
    item = palette._list.currentItem()
    palette._on_item_activated(item)

    assert len(emitted) == 1
    assert emitted[0] == "README.md"


def test_mode_label_shown_for_branch_mode(qtbot):
    """Mode label is visible and correct in branch mode."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_branches(["main"])
    palette._input.setText("@")
    # Use isHidden() to check the widget's own flag (isVisible() requires
    # the parent to be shown, which is not the case in headless tests).
    assert not palette._mode_label.isHidden()
    assert palette._mode_label.text() == "Branches & Tags"


def test_mode_label_shown_for_commit_mode(qtbot):
    """Mode label is visible and correct in commit mode."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_commits([("abc123", "msg")])
    palette._input.setText("#")
    assert not palette._mode_label.isHidden()
    assert palette._mode_label.text() == "Commits"


def test_mode_label_shown_for_file_mode(qtbot):
    """Mode label is visible and correct in file mode."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_files(["foo.py"])
    palette._input.setText(":")
    assert not palette._mode_label.isHidden()
    assert palette._mode_label.text() == "Files"


def test_mode_label_hidden_for_command_mode(qtbot):
    """Mode label is hidden in default command mode."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette._input.setText("something")
    assert palette._mode_label.isHidden()


def test_empty_branch_query_shows_all(qtbot):
    """Typing just '@' shows all branches."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_branches(["main", "develop", "feature/x"])
    palette._input.setText("@")
    assert palette._list.count() == 3


def test_empty_commit_query_shows_all(qtbot):
    """Typing just '#' shows all commits (up to 200)."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    commits = [(f"oid{i:04d}", f"Commit message {i}") for i in range(5)]
    palette.set_commits(commits)
    palette._input.setText("#")
    assert palette._list.count() == 5


def test_empty_file_query_shows_all(qtbot):
    """Typing just ':' shows all files."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_files(["a.py", "b.py", "c.py"])
    palette._input.setText(":")
    assert palette._list.count() == 3


def test_commit_list_limited_to_200(qtbot):
    """Commit mode limits results to 200 entries."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    commits = [(f"oid{i:04d}", f"msg {i}") for i in range(300)]
    palette.set_commits(commits)
    palette._input.setText("#")
    assert palette._list.count() == 200


def test_commit_search_by_oid(qtbot):
    """Commit mode can match by OID prefix."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_commits([("abc12345", "Some message"), ("def67890", "Other")])
    palette._input.setText("#abc")
    assert palette._list.count() == 1


def test_commit_display_format(qtbot):
    """Commit items show abbreviated OID and truncated message."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_commits([("abc12345deadbeef", "Fix the widget rendering")])
    palette._input.setText("#")
    assert palette._list.count() == 1
    label = palette._list.item(0).text()
    assert label.startswith("abc12345")
    assert "Fix the widget rendering" in label


def test_show_palette_resets_mode(qtbot):
    """show_palette resets to command mode."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_branches(["main"])
    palette._input.setText("@main")
    assert palette._mode == MODE_BRANCH

    palette.show_palette()
    assert palette._mode == MODE_COMMAND
    assert not palette._mode_label.isVisible()


def test_branch_data_stored_correctly(qtbot):
    """Branch items store ('branch', name) tuple in UserRole."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_branches(["develop"])
    palette._input.setText("@")
    item = palette._list.item(0)
    data = item.data(palette._list.model().roleNames().get(0x0100, 0x0100))
    # Access via Qt.ItemDataRole.UserRole
    from PySide6.QtCore import Qt

    data = item.data(Qt.ItemDataRole.UserRole)
    assert data == ("branch", "develop")


def test_file_data_stored_correctly(qtbot):
    """File items store ('file', path) tuple in UserRole."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    palette.set_files(["src/app.py"])
    palette._input.setText(":")
    from PySide6.QtCore import Qt

    item = palette._list.item(0)
    data = item.data(Qt.ItemDataRole.UserRole)
    assert data == ("file", "src/app.py")


def test_command_mode_still_works(qtbot):
    """Command mode (no prefix) still uses fuzzy matching."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    cmd1 = PaletteCommand(
        name="Open File", description="Open a file", callback=lambda: None
    )
    cmd2 = PaletteCommand(
        name="Close File", description="Close a file", callback=lambda: None
    )
    palette.register(cmd1)
    palette.register(cmd2)
    palette.set_has_repo(True)
    palette._input.setText("open")
    assert palette._mode == MODE_COMMAND
    assert palette._list.count() >= 1
    # "Open File" should be first match
    first_item = palette._list.item(0)
    assert "Open" in first_item.text()


def test_command_activated_still_works(qtbot):
    """Command activation still calls callback and emits signal."""
    palette = CommandPalette()
    qtbot.addWidget(palette)
    called = []
    cmd = PaletteCommand(
        name="Do Thing",
        description="Does a thing",
        callback=lambda: called.append(True),
    )
    palette.register(cmd)
    palette.set_has_repo(True)
    palette._input.setText("do")

    emitted = []
    palette.command_executed.connect(lambda name: emitted.append(name))

    assert palette._list.count() >= 1
    palette._list.setCurrentRow(0)
    item = palette._list.currentItem()
    palette._on_item_activated(item)

    assert len(called) == 1
    assert len(emitted) == 1
    assert emitted[0] == "Do Thing"
