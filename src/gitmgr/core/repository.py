"""Central Git repository wrapper.

This is the primary entry point for all Git operations. It wraps
pygit2.Repository and provides a clean, typed API returning dataclasses.

Thread safety: read-only operations are safe for concurrent access.
Write operations acquire self._lock.
"""

from __future__ import annotations

import os
import threading
from typing import Optional

import pygit2
from loguru import logger

from gitmgr.core.datatypes import (
    BranchInfo,
    CommitInfo,
    FileEntry,
    FileStatus,
    RefLabel,
    RefType,
    RemoteInfo,
    RepositoryState,
    StashEntry,
    TagInfo,
    TreeEntry,
)
from gitmgr.core.exceptions import (
    RepositoryError,
    RepositoryNotFoundError,
)

# Map pygit2 status flags to our FileStatus enum
_PYGIT2_STATUS_MAP = {
    pygit2.GIT_STATUS_INDEX_NEW: (FileStatus.ADDED, True),
    pygit2.GIT_STATUS_INDEX_MODIFIED: (FileStatus.MODIFIED, True),
    pygit2.GIT_STATUS_INDEX_DELETED: (FileStatus.DELETED, True),
    pygit2.GIT_STATUS_INDEX_RENAMED: (FileStatus.RENAMED, True),
    pygit2.GIT_STATUS_INDEX_TYPECHANGE: (FileStatus.TYPECHANGE, True),
    pygit2.GIT_STATUS_WT_NEW: (FileStatus.UNTRACKED, False),
    pygit2.GIT_STATUS_WT_MODIFIED: (FileStatus.MODIFIED, False),
    pygit2.GIT_STATUS_WT_DELETED: (FileStatus.DELETED, False),
    pygit2.GIT_STATUS_WT_RENAMED: (FileStatus.RENAMED, False),
    pygit2.GIT_STATUS_WT_TYPECHANGE: (FileStatus.TYPECHANGE, False),
    pygit2.GIT_STATUS_IGNORED: (FileStatus.IGNORED, False),
    pygit2.GIT_STATUS_CONFLICTED: (FileStatus.CONFLICTED, False),
}

# Map pygit2 repository state to our enum
_PYGIT2_STATE_MAP = {
    pygit2.GIT_REPOSITORY_STATE_NONE: RepositoryState.NORMAL,
    pygit2.GIT_REPOSITORY_STATE_MERGE: RepositoryState.MERGE,
    pygit2.GIT_REPOSITORY_STATE_REVERT: RepositoryState.REVERT,
    pygit2.GIT_REPOSITORY_STATE_REVERT_SEQUENCE: RepositoryState.REVERT,
    pygit2.GIT_REPOSITORY_STATE_CHERRYPICK: RepositoryState.CHERRYPICK,
    pygit2.GIT_REPOSITORY_STATE_CHERRYPICK_SEQUENCE: RepositoryState.CHERRYPICK,
    pygit2.GIT_REPOSITORY_STATE_BISECT: RepositoryState.BISECT,
    pygit2.GIT_REPOSITORY_STATE_REBASE: RepositoryState.REBASE,
    pygit2.GIT_REPOSITORY_STATE_REBASE_INTERACTIVE: RepositoryState.REBASE_INTERACTIVE,
    pygit2.GIT_REPOSITORY_STATE_REBASE_MERGE: RepositoryState.REBASE_MERGE,
    pygit2.GIT_REPOSITORY_STATE_APPLY_MAILBOX: RepositoryState.APPLY_MAILBOX,
    pygit2.GIT_REPOSITORY_STATE_APPLY_MAILBOX_OR_REBASE: RepositoryState.APPLY_MAILBOX,
}


def discover_repository(path: str) -> str:
    """Find the git repository containing the given path.

    Walks up from *path* looking for a .git directory.

    Returns:
        The root path of the repository.

    Raises:
        RepositoryNotFoundError: If no repository is found.
    """
    try:
        found = pygit2.discover_repository(path)
        if found is None:
            raise RepositoryNotFoundError(path)
        # pygit2 returns the .git directory; get the parent
        repo = pygit2.Repository(found)
        return repo.workdir or os.path.dirname(found.rstrip("/"))
    except pygit2.GitError as exc:
        raise RepositoryNotFoundError(path) from exc


class GitRepository:
    """Thread-safe wrapper around pygit2.Repository."""

    def __init__(self, path: str):
        """Open a Git repository.

        Args:
            path: Path to the repository root or .git directory.

        Raises:
            RepositoryNotFoundError: If the path is not a valid repository.
        """
        try:
            self._repo = pygit2.Repository(path)
        except pygit2.GitError as exc:
            raise RepositoryNotFoundError(path) from exc

        self._path = self._repo.workdir or path
        self._lock = threading.Lock()
        logger.debug("Opened repository: {}", self._path)

    @property
    def path(self) -> str:
        """Root working directory of the repository."""
        return self._path

    @property
    def git_dir(self) -> str:
        """Path to the .git directory."""
        return self._repo.path

    @property
    def is_empty(self) -> bool:
        return self._repo.is_empty

    @property
    def is_bare(self) -> bool:
        return self._repo.is_bare

    @property
    def head_is_unborn(self) -> bool:
        return self._repo.head_is_unborn

    @property
    def head_oid(self) -> Optional[str]:
        """OID of HEAD, or None if head is unborn."""
        if self._repo.head_is_unborn:
            return None
        return str(self._repo.head.target)

    @property
    def head_branch_name(self) -> Optional[str]:
        """Short name of the current branch, or None if detached/unborn."""
        if self._repo.head_is_unborn:
            return None
        if self._repo.head_is_detached:
            return None
        return self._repo.head.shorthand

    @property
    def head_is_detached(self) -> bool:
        return self._repo.head_is_detached

    @property
    def state(self) -> RepositoryState:
        """Current repository state (normal, merge, rebase, etc.)."""
        return _PYGIT2_STATE_MAP.get(
            self._repo.state(), RepositoryState.NORMAL
        )

    @property
    def pygit2_repo(self) -> pygit2.Repository:
        """Direct access to the underlying pygit2.Repository.

        Use this only in core modules, never from views/models.
        """
        return self._repo

    # ── Status ───────────────────────────────────────────────────────

    def get_status(self) -> list[FileEntry]:
        """Get the status of all files in the working copy and index.

        Returns a list of FileEntry objects, one per file with a non-clean
        status. Files can appear twice (once staged, once unstaged) if they
        have both staged and unstaged changes.
        """
        entries = []
        status_dict = self._repo.status()

        for filepath, flags in status_dict.items():
            if flags == pygit2.GIT_STATUS_CURRENT:
                continue
            if flags & pygit2.GIT_STATUS_IGNORED:
                continue

            # Check for staged (index) changes
            staged_statuses = [
                pygit2.GIT_STATUS_INDEX_NEW,
                pygit2.GIT_STATUS_INDEX_MODIFIED,
                pygit2.GIT_STATUS_INDEX_DELETED,
                pygit2.GIT_STATUS_INDEX_RENAMED,
                pygit2.GIT_STATUS_INDEX_TYPECHANGE,
            ]
            for sflag in staged_statuses:
                if flags & sflag:
                    status, _ = _PYGIT2_STATUS_MAP[sflag]
                    entries.append(
                        FileEntry(
                            path=filepath,
                            status=status,
                            is_staged=True,
                        )
                    )
                    break

            # Check for unstaged (working tree) changes
            wt_statuses = [
                pygit2.GIT_STATUS_WT_NEW,
                pygit2.GIT_STATUS_WT_MODIFIED,
                pygit2.GIT_STATUS_WT_DELETED,
                pygit2.GIT_STATUS_WT_RENAMED,
                pygit2.GIT_STATUS_WT_TYPECHANGE,
            ]
            for wflag in wt_statuses:
                if flags & wflag:
                    status, _ = _PYGIT2_STATUS_MAP[wflag]
                    entries.append(
                        FileEntry(
                            path=filepath,
                            status=status,
                            is_staged=False,
                        )
                    )
                    break

            # Check for conflicts
            if flags & pygit2.GIT_STATUS_CONFLICTED:
                entries.append(
                    FileEntry(
                        path=filepath,
                        status=FileStatus.CONFLICTED,
                        is_staged=False,
                    )
                )

        return entries

    def get_staged_files(self) -> list[FileEntry]:
        """Get only staged file entries."""
        return [e for e in self.get_status() if e.is_staged]

    def get_unstaged_files(self) -> list[FileEntry]:
        """Get only unstaged/untracked file entries."""
        return [e for e in self.get_status() if not e.is_staged]

    # ── Branches ─────────────────────────────────────────────────────

    def list_branches(self, include_remote: bool = True) -> list[BranchInfo]:
        """List all branches.

        Args:
            include_remote: Whether to include remote-tracking branches.
        """
        branches = []

        for name in self._repo.branches.local:
            branch = self._repo.branches[name]
            info = self._make_branch_info(name, branch, is_remote=False)
            branches.append(info)

        if include_remote:
            for name in self._repo.branches.remote:
                branch = self._repo.branches[name]
                info = self._make_branch_info(name, branch, is_remote=True)
                branches.append(info)

        return branches

    def _make_branch_info(
        self, name: str, branch: pygit2.Branch, is_remote: bool
    ) -> BranchInfo:
        """Build a BranchInfo from a pygit2 Branch."""
        is_head = not is_remote and not self._repo.head_is_unborn and (
            self._repo.head.shorthand == name
        )
        upstream = None
        ahead = 0
        behind = 0

        if not is_remote and branch.upstream is not None:
            upstream = branch.upstream.branch_name
            try:
                local_oid = branch.target
                upstream_oid = branch.upstream.target
                ahead, behind = self._repo.ahead_behind(
                    local_oid, upstream_oid
                )
            except pygit2.GitError:
                pass

        return BranchInfo(
            name=name,
            is_head=is_head,
            is_remote=is_remote,
            upstream=upstream,
            ahead=ahead,
            behind=behind,
            target_oid=str(branch.target),
        )

    # ── Remotes ──────────────────────────────────────────────────────

    def list_remotes(self) -> list[RemoteInfo]:
        """List all configured remotes."""
        remotes = []
        for remote in self._repo.remotes:
            remotes.append(
                RemoteInfo(
                    name=remote.name,
                    url=remote.url,
                    push_url=remote.push_url if remote.push_url else None,
                )
            )
        return remotes

    # ── Tags ─────────────────────────────────────────────────────────

    def list_tags(self) -> list[TagInfo]:
        """List all tags."""
        tags = []
        for ref_name in self._repo.references:
            if not ref_name.startswith("refs/tags/"):
                continue
            tag_name = ref_name[len("refs/tags/"):]
            ref = self._repo.references[ref_name]
            target = ref.peel()

            tags.append(
                TagInfo(
                    name=tag_name,
                    target_oid=str(target.id),
                )
            )
        return tags

    # ── Ref map (for graph labels) ──────────────────────────────────

    def build_ref_map(self) -> dict[str, list[RefLabel]]:
        """Build a mapping from commit OID to reference labels.

        Returns a dict where keys are hex OID strings and values are
        lists of RefLabel for branches and tags pointing at that commit.
        """
        ref_map: dict[str, list[RefLabel]] = {}
        head_name = self.head_branch_name

        # Local branches
        for name in self._repo.branches.local:
            branch = self._repo.branches[name]
            oid = str(branch.target)
            label = RefLabel(
                name=name,
                ref_type=RefType.LOCAL_BRANCH,
                is_head=(name == head_name),
            )
            ref_map.setdefault(oid, []).append(label)

        # Remote branches
        for name in self._repo.branches.remote:
            branch = self._repo.branches[name]
            oid = str(branch.target)
            label = RefLabel(
                name=name,
                ref_type=RefType.REMOTE_BRANCH,
            )
            ref_map.setdefault(oid, []).append(label)

        # Tags
        for ref_name in self._repo.references:
            if not ref_name.startswith("refs/tags/"):
                continue
            tag_name = ref_name[len("refs/tags/"):]
            ref = self._repo.references[ref_name]
            target = ref.peel()
            oid = str(target.id)
            label = RefLabel(name=tag_name, ref_type=RefType.TAG)
            ref_map.setdefault(oid, []).append(label)

        # Detached HEAD
        if self.head_is_detached and self.head_oid:
            label = RefLabel(name="HEAD", ref_type=RefType.HEAD, is_head=True)
            ref_map.setdefault(self.head_oid, []).append(label)

        # Sort: HEAD first, then local, remote, tags
        def _sort_key(lbl: RefLabel) -> tuple:
            type_order = {
                RefType.HEAD: 0,
                RefType.LOCAL_BRANCH: 1,
                RefType.REMOTE_BRANCH: 2,
                RefType.TAG: 3,
            }
            return (0 if lbl.is_head else 1, type_order.get(lbl.ref_type, 9), lbl.name)

        for oid in ref_map:
            ref_map[oid].sort(key=_sort_key)

        return ref_map

    # ── Stashes ──────────────────────────────────────────────────────

    def list_stashes(self) -> list[StashEntry]:
        """List all stash entries by walking the stash reflog."""
        stashes = []
        try:
            for i, entry in enumerate(self._repo.references["refs/stash"].log()):
                stashes.append(
                    StashEntry(
                        index=i,
                        message=entry.message,
                        oid=str(entry.oid_new),
                    )
                )
        except KeyError:
            pass  # No stashes
        return stashes

    # ── Commit info ──────────────────────────────────────────────────

    def get_commit_info(self, oid_str: str) -> CommitInfo:
        """Get detailed info for a single commit."""
        oid = pygit2.Oid(hex=oid_str)
        commit = self._repo.get(oid)
        if commit is None or not isinstance(commit, pygit2.Commit):
            raise RepositoryError(f"Commit not found: {oid_str}")
        return self._make_commit_info(commit)

    def _make_commit_info(self, commit: pygit2.Commit) -> CommitInfo:
        """Build a CommitInfo from a pygit2 Commit."""
        from datetime import datetime, timezone, timedelta

        def _sig_to_dt(sig: pygit2.Signature) -> datetime:
            tz = timezone(timedelta(minutes=sig.offset))
            return datetime.fromtimestamp(sig.time, tz=tz)

        return CommitInfo(
            oid=str(commit.id),
            short_oid=str(commit.short_id),
            message=commit.message,
            summary=commit.message.split("\n", 1)[0],
            author_name=commit.author.name,
            author_email=commit.author.email,
            author_date=_sig_to_dt(commit.author),
            committer_name=commit.committer.name,
            committer_email=commit.committer.email,
            committer_date=_sig_to_dt(commit.committer),
            parent_oids=[str(p) for p in commit.parent_ids],
        )

    # ── Revision browser ────────────────────────────────────────────

    def list_tree(self, oid_str: str, path: str = "") -> list[TreeEntry]:
        """List files and directories at a given commit.

        Args:
            oid_str: Commit OID to browse.
            path: Subdirectory path within the tree. Empty for root.

        Returns:
            List of TreeEntry sorted directories-first then alphabetically.
        """
        oid = pygit2.Oid(hex=oid_str)
        commit = self._repo.get(oid)
        if commit is None or not isinstance(commit, pygit2.Commit):
            raise RepositoryError(f"Commit not found: {oid_str}")

        tree = commit.tree

        # Navigate to subdirectory if path specified
        if path:
            for component in path.strip("/").split("/"):
                if component not in tree:
                    raise RepositoryError(f"Path not found: {path}")
                entry = tree[component]
                obj = self._repo.get(entry.id)
                if not isinstance(obj, pygit2.Tree):
                    raise RepositoryError(f"Not a directory: {path}")
                tree = obj

        entries = []
        for entry in tree:
            obj = self._repo.get(entry.id)
            is_tree = isinstance(obj, pygit2.Tree)
            size = 0
            if isinstance(obj, pygit2.Blob):
                size = obj.size

            entry_path = f"{path}/{entry.name}".lstrip("/") if path else entry.name
            entries.append(TreeEntry(
                name=entry.name,
                path=entry_path,
                oid=str(entry.id),
                is_tree=is_tree,
                size=size,
            ))

        # Sort: directories first, then alphabetical
        entries.sort(key=lambda e: (0 if e.is_tree else 1, e.name.lower()))
        return entries

    def get_blob_content(self, blob_oid_str: str) -> bytes:
        """Read blob content by OID.

        Returns:
            Raw bytes of the blob.
        """
        oid = pygit2.Oid(hex=blob_oid_str)
        obj = self._repo.get(oid)
        if obj is None or not isinstance(obj, pygit2.Blob):
            raise RepositoryError(f"Blob not found: {blob_oid_str}")
        return obj.data

    # ── User config ──────────────────────────────────────────────────

    def get_user_config(self) -> tuple[str, str]:
        """Get (user.name, user.email) from repository config."""
        config = self._repo.config
        name = ""
        email = ""
        try:
            name = config["user.name"]
        except KeyError:
            pass
        try:
            email = config["user.email"]
        except KeyError:
            pass
        return (name, email)

    def set_user_config(self, name: str, email: str) -> None:
        """Set user.name and user.email in the repo's local config."""
        with self._lock:
            config = self._repo.config
            config["user.name"] = name
            config["user.email"] = email
            logger.debug("Set user config: {} <{}>", name, email)

    # ── Helpers ──────────────────────────────────────────────────────

    def export_archive(self, oid: str, output_path: str) -> None:
        """Export a commit tree as a ZIP archive.

        Args:
            oid: Commit OID to export.
            output_path: Path to write .zip file.
        """
        import zipfile
        commit = self._repo.get(oid)
        if commit is None:
            raise RepositoryError(f"Commit not found: {oid}")
        tree = commit.peel(pygit2.Tree)

        def _walk_tree(tree_obj, prefix=""):
            entries = []
            for entry in tree_obj:
                path = f"{prefix}{entry.name}" if not prefix else f"{prefix}/{entry.name}"
                obj = self._repo.get(entry.id)
                if obj.type == pygit2.GIT_OBJECT_TREE:
                    entries.extend(_walk_tree(obj, path))
                elif obj.type == pygit2.GIT_OBJECT_BLOB:
                    entries.append((path, obj.data))
            return entries

        file_entries = _walk_tree(tree)
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for path, data in file_entries:
                zf.writestr(path, data)
        logger.debug("Exported archive {} ({} files)", output_path, len(file_entries))

    def __repr__(self) -> str:
        return f"GitRepository({self._path!r})"
