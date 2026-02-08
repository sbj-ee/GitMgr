"""Centralized keyboard shortcut management.

Defines all application keyboard shortcuts in one place.
Shortcuts are referenced by action ID and can be customized
via QSettings.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSettings
from PySide6.QtGui import QKeySequence


@dataclass
class ShortcutDef:
    """Definition of a keyboard shortcut."""

    action_id: str
    description: str
    default_key: str
    category: str = "General"


# All shortcut definitions
SHORTCUT_DEFS: list[ShortcutDef] = [
    # File
    ShortcutDef("file.open", "Open Repository", "Ctrl+O", "File"),
    ShortcutDef("file.quit", "Quit", "Ctrl+Q", "File"),
    # View
    ShortcutDef("view.working_copy", "Show Working Copy", "Ctrl+1", "View"),
    ShortcutDef("view.history", "Show History", "Ctrl+2", "View"),
    ShortcutDef("view.reflog", "Show Reflog", "Ctrl+3", "View"),
    ShortcutDef("view.command_palette", "Command Palette", "Ctrl+Shift+P", "View"),
    # Repository
    ShortcutDef("repo.refresh", "Refresh", "F5", "Repository"),
    ShortcutDef("repo.search", "Search Commits", "Ctrl+Shift+F", "Repository"),
    ShortcutDef("repo.commit", "Focus Commit Panel", "Ctrl+Return", "Repository"),
    # Staging
    ShortcutDef("staging.stage_all", "Stage All", "Ctrl+Shift+S", "Staging"),
    ShortcutDef("staging.unstage_all", "Unstage All", "Ctrl+Shift+U", "Staging"),
    # Remote
    ShortcutDef("remote.fetch", "Fetch", "Ctrl+Shift+F5", "Remote"),
    ShortcutDef("remote.pull", "Pull", "Ctrl+Shift+Down", "Remote"),
    ShortcutDef("remote.push", "Push", "Ctrl+Shift+Up", "Remote"),
]


class ShortcutManager:
    """Manages keyboard shortcuts with persistence.

    Shortcuts can be customized and are persisted in QSettings.
    """

    SETTINGS_PREFIX = "shortcuts/"

    def __init__(self):
        self._settings = QSettings()
        self._defaults = {d.action_id: d for d in SHORTCUT_DEFS}

    def get_key(self, action_id: str) -> str:
        """Get the current key binding for an action.

        Returns the custom binding if set, otherwise the default.
        """
        custom = self._settings.value(
            f"{self.SETTINGS_PREFIX}{action_id}"
        )
        if custom:
            return custom
        defn = self._defaults.get(action_id)
        return defn.default_key if defn else ""

    def get_sequence(self, action_id: str) -> QKeySequence:
        """Get the QKeySequence for an action."""
        return QKeySequence(self.get_key(action_id))

    def set_key(self, action_id: str, key: str) -> None:
        """Set a custom key binding for an action."""
        self._settings.setValue(f"{self.SETTINGS_PREFIX}{action_id}", key)

    def reset_key(self, action_id: str) -> None:
        """Reset an action to its default key binding."""
        self._settings.remove(f"{self.SETTINGS_PREFIX}{action_id}")

    def reset_all(self) -> None:
        """Reset all shortcuts to defaults."""
        for action_id in self._defaults:
            self._settings.remove(f"{self.SETTINGS_PREFIX}{action_id}")

    def all_shortcuts(self) -> list[tuple[ShortcutDef, str]]:
        """Get all shortcut definitions with current bindings.

        Returns:
            List of (ShortcutDef, current_key) tuples.
        """
        result = []
        for defn in SHORTCUT_DEFS:
            current = self.get_key(defn.action_id)
            result.append((defn, current))
        return result
