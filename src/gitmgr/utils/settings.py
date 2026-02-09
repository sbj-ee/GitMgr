"""Application settings wrapper with typed accessors."""

from PySide6.QtCore import QSettings

from gitmgr.constants import APP_NAME, ORG_NAME


class SettingsManager:
    """Typed wrapper around QSettings."""

    def __init__(self):
        self._settings = QSettings(ORG_NAME, APP_NAME)

    @property
    def recent_repos(self) -> list[str]:
        value = self._settings.value("recent_repos", [])
        return value if isinstance(value, list) else []

    @recent_repos.setter
    def recent_repos(self, repos: list[str]):
        self._settings.setValue("recent_repos", repos)

    @property
    def theme(self) -> str:
        return self._settings.value("appearance/theme", "system")

    @theme.setter
    def theme(self, name: str):
        self._settings.setValue("appearance/theme", name)

    @property
    def diff_mode(self) -> str:
        """'unified' or 'side_by_side'"""
        return self._settings.value("diff/mode", "unified")

    @diff_mode.setter
    def diff_mode(self, mode: str):
        self._settings.setValue("diff/mode", mode)

    @property
    def font_size(self) -> int:
        return int(self._settings.value("appearance/font_size", 13))

    @font_size.setter
    def font_size(self, size: int):
        self._settings.setValue("appearance/font_size", size)

    @property
    def auto_fetch_interval_seconds(self) -> int:
        return int(self._settings.value("remote/auto_fetch_interval", 300))

    @auto_fetch_interval_seconds.setter
    def auto_fetch_interval_seconds(self, seconds: int):
        self._settings.setValue("remote/auto_fetch_interval", seconds)

    @property
    def auto_stash_enabled(self) -> bool:
        return self._settings.value("branch/auto_stash", True, type=bool)

    @auto_stash_enabled.setter
    def auto_stash_enabled(self, enabled: bool):
        self._settings.setValue("branch/auto_stash", enabled)

    @property
    def default_ssh_key(self) -> str:
        """Path to the default SSH private key, or empty for auto-detect."""
        return self._settings.value("ssh/default_key", "")

    @default_ssh_key.setter
    def default_ssh_key(self, path: str):
        self._settings.setValue("ssh/default_key", path)

    @property
    def ssh_host_keys(self) -> dict[str, str]:
        """Per-host SSH key overrides. Maps hostname -> private key path."""
        self._settings.beginGroup("ssh/host_keys")
        result = {}
        for key in self._settings.childKeys():
            result[key] = self._settings.value(key, "")
        self._settings.endGroup()
        return result

    def set_ssh_host_key(self, host: str, key_path: str):
        """Set a per-host SSH key override."""
        self._settings.setValue(f"ssh/host_keys/{host}", key_path)

    def remove_ssh_host_key(self, host: str):
        """Remove a per-host SSH key override."""
        self._settings.remove(f"ssh/host_keys/{host}")
