"""Read Git configuration for display."""

from __future__ import annotations

import subprocess
from gitmgr.core import subprocess_env
from pathlib import Path

from gitmgr.core.datatypes import GitConfigEntry, GitConfigInfo
from gitmgr.core.exceptions import GitMgrError

SUMMARY_KEYS: tuple[str, ...] = (
    "user.name",
    "user.email",
    "user.signingkey",
    "commit.gpgsign",
    "init.defaultbranch",
    "core.editor",
    "core.autocrlf",
    "credential.helper",
    "pull.rebase",
    "merge.ff",
    "github.user",
)


def collect_git_config_info(repo_path: str | None = None) -> GitConfigInfo:
    """Collect effective Git configuration for the user (and optional repo)."""
    git_version = _git_version()
    global_config_path = _global_config_path()
    local_config_path = _local_config_path(repo_path) if repo_path else None
    all_entries = tuple(_list_config_entries(repo_path))
    summary_entries = tuple(
        _get_config_entry(key, repo_path) for key in SUMMARY_KEYS
    )
    return GitConfigInfo(
        git_version=git_version,
        global_config_path=global_config_path,
        local_config_path=local_config_path,
        repo_path=repo_path,
        summary_entries=summary_entries,
        all_entries=all_entries,
    )


def _run_git(args: list[str], *, cwd: str | None = None) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess_env.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitMgrError("git not found in PATH") from exc


def _git_version() -> str:
    result = _run_git(["--version"])
    if result.returncode != 0:
        raise GitMgrError(result.stderr.strip() or "Failed to read git version")
    return result.stdout.strip()


def _global_config_path() -> str:
    result = _run_git(["config", "--global", "--list", "--show-origin"])
    if result.returncode != 0 or not result.stdout.strip():
        return "(not configured)"
    origin = result.stdout.splitlines()[0].split("\t", 1)[0]
    return _format_origin(origin)


def _local_config_path(repo_path: str) -> str | None:
    result = _run_git(["rev-parse", "--git-path", "config"], cwd=repo_path)
    if result.returncode != 0:
        return None
    path = result.stdout.strip()
    if not path:
        return None
    return str(Path(repo_path) / path) if not Path(path).is_absolute() else path


def _list_config_entries(repo_path: str | None) -> list[GitConfigEntry]:
    if repo_path:
        result = _run_git(
            ["-C", repo_path, "config", "--list", "--show-origin"]
        )
    else:
        result = _run_git(["config", "--list", "--show-origin"])
    if result.returncode != 0:
        raise GitMgrError(result.stderr.strip() or "Failed to read git config")
    return _parse_config_list(result.stdout)


def _get_config_entry(key: str, repo_path: str | None) -> GitConfigEntry:
    if repo_path:
        result = _run_git(
            ["-C", repo_path, "config", "--show-origin", "--get", key]
        )
    else:
        result = _run_git(["config", "--show-origin", "--get", key])
    if result.returncode != 0:
        return GitConfigEntry(key=key, value="(not set)", origin="")
    origin, _, value = result.stdout.strip().partition("\t")
    return GitConfigEntry(
        key=key,
        value=value or "(not set)",
        origin=_format_origin(origin),
    )


def _parse_config_list(output: str) -> list[GitConfigEntry]:
    entries: list[GitConfigEntry] = []
    for line in output.splitlines():
        if not line.strip():
            continue
        origin, _, rest = line.partition("\t")
        if "=" not in rest:
            continue
        key, value = rest.split("=", 1)
        entries.append(
            GitConfigEntry(
                key=key,
                value=value,
                origin=_format_origin(origin),
            )
        )
    return entries


def _format_origin(origin: str) -> str:
    if origin.startswith("file:"):
        return origin.removeprefix("file:")
    return origin
