"""Run the git command line for operations libgit2 does not do safely.

libgit2 knows nothing about clean/smudge filters (Git LFS) or hooks, and its
forced checkout overwrites local edits. These helpers hand those steps to git
itself, which refuses to lose work and never writes through symbolic links.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Mapping

import pygit2

from gitmgr.core import subprocess_env
from gitmgr.core.exceptions import GitMgrError

_MAX_ERROR_LINES = 40


class GitCommandError(GitMgrError):
    """git exited with an error; the message is its output."""


def run_git(
    repo: pygit2.Repository,
    args: list[str],
    *,
    input: str | None = None,
    env: Mapping[str, str] | None = None,
) -> str:
    """Run git in *repo*'s working tree and return stdout.

    Paths after "--" are taken literally (no glob or pathspec magic). There is
    no timeout: LFS transfers and hooks can legitimately take minutes.

    Raises:
        GitCommandError: If git is missing or exits with an error.
    """
    cmd = ["git", "-C", repo.workdir or repo.path]
    if "--" in args:
        # Only when needed: git passes this option on to hooks.
        cmd.append("--literal-pathspecs")
    cmd.extend(args)
    stdin = {"stdin": subprocess.DEVNULL} if input is None else {"input": input}
    try:
        result = subprocess_env.run(
            cmd,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            **stdin,
        )
    except OSError as exc:
        raise GitCommandError(f"Could not run git: {exc}") from exc
    if result.returncode != 0:
        output = "\n".join(
            part for part in (result.stderr.strip(), result.stdout.strip()) if part
        )
        lines = output.splitlines()[-_MAX_ERROR_LINES:]
        raise GitCommandError(
            "\n".join(lines) or f"git {args[0]} exited with code {result.returncode}"
        )
    return result.stdout


def move_head(repo: pygit2.Repository, oid: pygit2.Oid) -> None:
    """Move the current branch (or detached HEAD) to *oid*, keeping local edits.

    Same rules as ``git merge --ff-only``: uncommitted changes to files the
    move doesn't touch are kept; if it would overwrite a modified or untracked
    file, nothing changes at all.

    Raises:
        GitCommandError: If local changes would be overwritten.
    """
    # Entries written by libgit2 can have stale stat data, which read-tree
    # would take for local changes. Exit status 1 only means "some are dirty".
    try:
        run_git(repo, ["update-index", "-q", "--refresh"])
    except GitCommandError:
        pass
    run_git(repo, ["read-tree", "-m", "-u", "HEAD", str(oid)])
    if repo.head_is_detached:
        repo.set_head(oid)
    else:
        repo.references[repo.head.name].set_target(oid)
    repo.index.read()


def reset_merge(repo: pygit2.Repository) -> None:
    """Undo an in-progress merge (``git reset --merge``).

    Untracked files and unstaged edits made before the merge are kept.
    """
    run_git(repo, ["reset", "--merge"])
    repo.state_cleanup()
    repo.index.read()


def has_staged_changes(repo: pygit2.Repository) -> bool:
    """True if the index differs from HEAD."""
    if repo.head_is_unborn:
        return len(repo.index) > 0
    repo.index.read()
    return len(repo.index.diff_to_tree(repo.head.peel(pygit2.Tree))) > 0


def worktree_path(repo: pygit2.Repository, path: str) -> Path:
    """Absolute path of *path*, refusing to go through a symlinked folder.

    The last component itself may be a symlink; callers that write must
    replace it, not follow it (see write_worktree_file).

    Raises:
        GitCommandError: If the path leaves the working tree.
    """
    parts = Path(path).parts
    if not parts or Path(path).is_absolute() or ".." in parts:
        raise GitCommandError(f"Path is outside the repository: {path}")
    current = Path(repo.workdir)
    for part in parts[:-1]:
        current = current / part
        if current.is_symlink():
            raise GitCommandError(
                f"{path} is beyond a symbolic link, so it was not written"
            )
    return current / parts[-1]


def write_worktree_file(
    repo: pygit2.Repository, path: str, content: bytes, *, symlink: bool = False
) -> None:
    """Write *content* to a tracked path, replacing a symlink instead of following it."""
    full_path = worktree_path(repo, path)
    full_path.parent.mkdir(parents=True, exist_ok=True)
    if full_path.is_symlink() or (symlink and full_path.exists()):
        full_path.unlink()
    if symlink:
        os.symlink(os.fsdecode(content), full_path)
    else:
        full_path.write_bytes(content)
