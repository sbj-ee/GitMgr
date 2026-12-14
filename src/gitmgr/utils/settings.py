"""Application settings wrapper with typed accessors."""

import json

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

    # ── Commit Templates ─────────────────────────────────────────────

    @property
    def commit_templates(self) -> list[dict]:
        """List of {name, content} dicts, stored as JSON."""
        raw = self._settings.value("commit/templates", "[]")
        try:
            templates = json.loads(raw) if isinstance(raw, str) else []
        except (json.JSONDecodeError, TypeError):
            templates = []
        return templates if isinstance(templates, list) else []

    @commit_templates.setter
    def commit_templates(self, templates: list[dict]):
        self._settings.setValue("commit/templates", json.dumps(templates))

    # ── User Profiles ─────────────────────────────────────────────────

    @property
    def user_profiles(self) -> list[dict]:
        """List of {name, display_name, email, is_default} dicts."""
        raw = self._settings.value("user/profiles", "[]")
        try:
            profiles = json.loads(raw) if isinstance(raw, str) else []
        except (json.JSONDecodeError, TypeError):
            profiles = []
        return profiles if isinstance(profiles, list) else []

    @user_profiles.setter
    def user_profiles(self, profiles: list[dict]):
        self._settings.setValue("user/profiles", json.dumps(profiles))

    @property
    def active_profile_name(self) -> str:
        return self._settings.value("user/active_profile", "")

    @active_profile_name.setter
    def active_profile_name(self, name: str):
        self._settings.setValue("user/active_profile", name)

    # ── External Tools ────────────────────────────────────────────────

    @property
    def external_diff_tool(self) -> str:
        return self._settings.value("tools/diff_tool", "")

    @external_diff_tool.setter
    def external_diff_tool(self, path: str):
        self._settings.setValue("tools/diff_tool", path)

    @property
    def external_merge_tool(self) -> str:
        return self._settings.value("tools/merge_tool", "")

    @external_merge_tool.setter
    def external_merge_tool(self, path: str):
        self._settings.setValue("tools/merge_tool", path)

    # ── Repository Bookmarks / Groups ─────────────────────────────────

    @property
    def bookmarked_repos(self) -> list[str]:
        value = self._settings.value("bookmarks/repos", [])
        return value if isinstance(value, list) else []

    @bookmarked_repos.setter
    def bookmarked_repos(self, repos: list[str]):
        self._settings.setValue("bookmarks/repos", repos)

    @property
    def repo_groups(self) -> dict[str, list[str]]:
        """Dict of group_name -> list of repo paths, stored as JSON."""
        raw = self._settings.value("bookmarks/groups", "{}")
        try:
            groups = json.loads(raw) if isinstance(raw, str) else {}
        except (json.JSONDecodeError, TypeError):
            groups = {}
        return groups if isinstance(groups, dict) else {}

    @repo_groups.setter
    def repo_groups(self, groups: dict[str, list[str]]):
        self._settings.setValue("bookmarks/groups", json.dumps(groups))

    # ── Stale Branch Detection ────────────────────────────────────────

    @property
    def stale_branch_threshold_days(self) -> int:
        return int(self._settings.value("branch/stale_threshold_days", 90))

    @stale_branch_threshold_days.setter
    def stale_branch_threshold_days(self, days: int):
        self._settings.setValue("branch/stale_threshold_days", days)

    @property
    def gpg_key_id(self) -> str:
        return self._settings.value("commit/gpg_key_id", "")

    @gpg_key_id.setter
    def gpg_key_id(self, key_id: str):
        self._settings.setValue("commit/gpg_key_id", key_id)

    @property
    def gpg_sign_commits(self) -> bool:
        return self._settings.value("commit/gpg_sign", False, type=bool)

    @gpg_sign_commits.setter
    def gpg_sign_commits(self, enabled: bool):
        self._settings.setValue("commit/gpg_sign", enabled)

    @property
    def snapshot_auto_cleanup_days(self) -> int:
        return int(self._settings.value("snapshot/auto_cleanup_days", 30))

    @snapshot_auto_cleanup_days.setter
    def snapshot_auto_cleanup_days(self, days: int):
        self._settings.setValue("snapshot/auto_cleanup_days", days)

    # ── Diff Options ──────────────────────────────────────────────────

    @property
    def diff_ignore_whitespace(self) -> bool:
        return self._settings.value("diff/ignore_whitespace", False, type=bool)

    @diff_ignore_whitespace.setter
    def diff_ignore_whitespace(self, ignore: bool):
        self._settings.setValue("diff/ignore_whitespace", ignore)

    @property
    def diff_context_lines(self) -> int:
        return int(self._settings.value("diff/context_lines", 3))

    @diff_context_lines.setter
    def diff_context_lines(self, lines: int):
        self._settings.setValue("diff/context_lines", lines)

    # ── External Editor ───────────────────────────────────────────────

    @property
    def external_editor(self) -> str:
        return self._settings.value("tools/editor", "")

    @external_editor.setter
    def external_editor(self, editor: str):
        self._settings.setValue("tools/editor", editor)

    # ── Pull / Merge Strategy ─────────────────────────────────────────

    @property
    def pull_strategy(self) -> str:
        """'merge', 'rebase', or 'ff-only'."""
        return self._settings.value("pull/strategy", "merge")

    @pull_strategy.setter
    def pull_strategy(self, strategy: str):
        self._settings.setValue("pull/strategy", strategy)

    # ── Diff Algorithm ────────────────────────────────────────────────

    @property
    def diff_algorithm(self) -> str:
        """'myers', 'patience', 'minimal', or 'histogram'."""
        return self._settings.value("diff/algorithm", "myers")

    @diff_algorithm.setter
    def diff_algorithm(self, algorithm: str):
        self._settings.setValue("diff/algorithm", algorithm)

    # ── Commit Subject Limit ──────────────────────────────────────────

    @property
    def commit_subject_limit(self) -> int:
        return int(self._settings.value("commit/subject_limit", 72))

    @commit_subject_limit.setter
    def commit_subject_limit(self, limit: int):
        self._settings.setValue("commit/subject_limit", limit)

    # ── Max Diff File Size ────────────────────────────────────────────

    @property
    def max_diff_file_size_kb(self) -> int:
        return int(self._settings.value("diff/max_file_size_kb", 1024))

    @max_diff_file_size_kb.setter
    def max_diff_file_size_kb(self, size_kb: int):
        self._settings.setValue("diff/max_file_size_kb", size_kb)

    # ── Diff Word Wrap ────────────────────────────────────────────────

    @property
    def diff_word_wrap(self) -> bool:
        return self._settings.value("diff/word_wrap", False, type=bool)

    @diff_word_wrap.setter
    def diff_word_wrap(self, wrap: bool):
        self._settings.setValue("diff/word_wrap", wrap)

    # ── Confirm Destructive Ops ───────────────────────────────────────

    @property
    def confirm_destructive_ops(self) -> bool:
        return self._settings.value("safety/confirm_destructive", True, type=bool)

    @confirm_destructive_ops.setter
    def confirm_destructive_ops(self, confirm: bool):
        self._settings.setValue("safety/confirm_destructive", confirm)

    # ── Updates (Help ▸ Check for Updates) ──

    @property
    def check_updates_automatically(self) -> bool:
        return self._settings.value("updates/auto_check", True, type=bool)

    @check_updates_automatically.setter
    def check_updates_automatically(self, enabled: bool):
        self._settings.setValue("updates/auto_check", enabled)

    @property
    def update_last_check(self) -> str:
        """ISO 8601 UTC time of the last automatic check, or empty."""
        return str(self._settings.value("updates/last_check", "") or "")

    @update_last_check.setter
    def update_last_check(self, iso: str):
        self._settings.setValue("updates/last_check", iso)

    @property
    def update_skipped_version(self) -> str:
        """Tag the user chose to skip ("Skip This Version"), or empty."""
        return str(self._settings.value("updates/skipped_version", "") or "")

    @update_skipped_version.setter
    def update_skipped_version(self, tag: str):
        self._settings.setValue("updates/skipped_version", tag)
