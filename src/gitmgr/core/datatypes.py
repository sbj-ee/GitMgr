"""Data transfer objects shared across core modules.

These are plain Python dataclasses with no Qt dependencies.
They are passed between the core layer and the model/view layers.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional


class FileStatus(Enum):
    """Status of a file in the working copy or index."""

    UNMODIFIED = auto()
    MODIFIED = auto()
    ADDED = auto()
    DELETED = auto()
    RENAMED = auto()
    COPIED = auto()
    IGNORED = auto()
    UNTRACKED = auto()
    CONFLICTED = auto()
    TYPECHANGE = auto()


class RepositoryState(Enum):
    """Current state of the repository."""

    NORMAL = auto()
    MERGE = auto()
    REBASE = auto()
    REBASE_INTERACTIVE = auto()
    REBASE_MERGE = auto()
    CHERRYPICK = auto()
    REVERT = auto()
    BISECT = auto()
    APPLY_MAILBOX = auto()


@dataclass(frozen=True)
class FileEntry:
    """A file with its working-copy/staging status."""

    path: str
    status: FileStatus
    old_path: Optional[str] = None
    is_staged: bool = False
    is_binary: bool = False


@dataclass(frozen=True)
class CommitInfo:
    """Metadata for a single commit."""

    oid: str
    short_oid: str
    message: str
    summary: str
    author_name: str
    author_email: str
    author_date: datetime.datetime
    committer_name: str
    committer_email: str
    committer_date: datetime.datetime
    parent_oids: list[str] = field(default_factory=list)

    @property
    def is_merge(self) -> bool:
        return len(self.parent_oids) > 1


@dataclass(frozen=True)
class BranchInfo:
    """Information about a branch."""

    name: str
    is_head: bool = False
    is_remote: bool = False
    upstream: Optional[str] = None
    ahead: int = 0
    behind: int = 0
    target_oid: str = ""
    last_commit_message: Optional[str] = None
    last_commit_date: Optional[str] = None


@dataclass(frozen=True)
class DiffLineInfo:
    """A single line in a diff hunk."""

    origin: str  # '+', '-', ' ' (context), '>' (add eol), '<' (remove eol)
    content: str
    old_lineno: int  # -1 if not applicable
    new_lineno: int  # -1 if not applicable


@dataclass(frozen=True)
class DiffHunkInfo:
    """A hunk within a file diff."""

    header: str
    old_start: int
    old_lines: int
    new_start: int
    new_lines: int
    lines: list[DiffLineInfo] = field(default_factory=list)


@dataclass(frozen=True)
class DiffFileInfo:
    """Diff information for a single file."""

    old_path: Optional[str]
    new_path: Optional[str]
    status: FileStatus
    is_binary: bool = False
    hunks: list[DiffHunkInfo] = field(default_factory=list)
    additions: int = 0
    deletions: int = 0
    # Set when the file was skipped for being larger than the diff limit;
    # size is the larger of its old/new sizes in bytes (0 if not measured).
    is_too_large: bool = False
    size: int = 0


@dataclass(frozen=True)
class StashEntry:
    """A stash entry."""

    index: int
    message: str
    oid: str


@dataclass(frozen=True)
class TagInfo:
    """Information about a tag."""

    name: str
    target_oid: str
    message: Optional[str] = None
    is_annotated: bool = False
    tagger_name: Optional[str] = None
    tagger_date: Optional[datetime.datetime] = None


@dataclass(frozen=True)
class RemoteInfo:
    """Information about a remote."""

    name: str
    url: str
    push_url: Optional[str] = None


@dataclass(frozen=True)
class BlameLineInfo:
    """Blame annotation for a single line."""

    line_number: int
    content: str
    commit_oid: str
    author_name: str
    author_date: datetime.datetime
    orig_path: str
    orig_line_number: int


class RefType(Enum):
    """Type of reference label displayed on a commit node."""

    LOCAL_BRANCH = auto()
    REMOTE_BRANCH = auto()
    TAG = auto()
    HEAD = auto()


@dataclass(frozen=True)
class RefLabel:
    """A reference label to display on a commit node."""

    name: str
    ref_type: RefType
    is_head: bool = False  # True if this is the current HEAD branch


@dataclass(frozen=True)
class GraphNode:
    """A commit's position in the DAG visualization."""

    commit: CommitInfo
    column: int
    parent_columns: list[int] = field(default_factory=list)
    incoming_lanes: tuple[int, ...] = ()  # active lane columns entering from above
    outgoing_lanes: tuple[int, ...] = ()  # active lane columns leaving below
    ref_labels: list[RefLabel] = field(default_factory=list)
    color_index: int = 0  # stable color for this commit's branch chain
    lane_color_map: dict[int, int] = field(default_factory=dict)  # col -> color_index


@dataclass(frozen=True)
class ReflogEntry:
    """A single reflog entry."""

    oid: str
    message: str
    committer_name: str
    committer_date: datetime.datetime


@dataclass(frozen=True)
class SubmoduleInfo:
    """Information about a submodule."""

    name: str
    path: str
    url: str
    head_oid: Optional[str] = None
    is_initialized: bool = False


@dataclass(frozen=True)
class PullRequestInfo:
    """Information about a pull request."""

    number: int
    title: str
    state: str  # "OPEN", "CLOSED", "MERGED"
    author: str
    base_branch: str
    head_branch: str
    url: str
    is_draft: bool = False


@dataclass(frozen=True)
class PullRequestCommentInfo:
    """A comment or review note on a pull request."""

    author: str
    body: str
    created_at: str
    kind: str = "comment"  # "comment", "review"


@dataclass(frozen=True)
class PullRequestDetails:
    """Full pull request details for in-app review."""

    number: int
    title: str
    body: str
    state: str
    author: str
    base_branch: str
    head_branch: str
    url: str
    is_draft: bool
    mergeable: str  # MERGEABLE, CONFLICTING, UNKNOWN
    merge_state_status: str
    review_decision: str  # APPROVED, CHANGES_REQUESTED, REVIEW_REQUIRED, ""
    comments: tuple[PullRequestCommentInfo, ...]


@dataclass(frozen=True)
class SSHKeyInfo:
    """Information about a discovered SSH key."""

    name: str  # filename stem, e.g. "id_ed25519"
    private_path: str
    public_path: str  # empty if .pub missing
    key_type: str  # "ed25519", "rsa", "ecdsa", "dsa", "unknown"
    fingerprint: str  # "SHA256:..." or empty
    comment: str  # from .pub file or empty
    has_public_key: bool


@dataclass(frozen=True)
class CommitTemplate:
    """A reusable commit message template."""

    name: str
    content: str


@dataclass(frozen=True)
class UserProfile:
    """A user identity profile for commits."""

    name: str  # profile identifier
    display_name: str  # git user.name
    email: str  # git user.email
    is_default: bool = False


@dataclass(frozen=True)
class TreeEntry:
    """An entry in a commit's file tree."""

    name: str
    path: str
    oid: str
    is_tree: bool
    size: int = 0


@dataclass(frozen=True)
class LFSFileInfo:
    """Information about an LFS-tracked file."""

    path: str
    oid: str
    size: int


@dataclass(frozen=True)
class StaleBranchInfo:
    """A branch flagged as stale or already merged."""

    branch: BranchInfo
    last_commit_date: datetime.datetime
    is_merged: bool
    days_stale: int


@dataclass(frozen=True)
class WorktreeInfo:
    """Information about a Git worktree."""
    path: str
    branch: str
    head_oid: str
    is_bare: bool = False
    is_locked: bool = False


@dataclass(frozen=True)
class SnapshotInfo:
    """Information about an auto-snapshot."""
    ref_name: str
    timestamp: datetime.datetime
    operation: str
    message: str
    commit_oid: str


@dataclass(frozen=True)
class GitConfigEntry:
    """A Git configuration key/value and where it is defined."""

    key: str
    value: str
    origin: str


@dataclass(frozen=True)
class GitConfigInfo:
    """Effective Git configuration for display."""

    git_version: str
    global_config_path: str
    local_config_path: str | None
    repo_path: str | None
    summary_entries: tuple[GitConfigEntry, ...]
    all_entries: tuple[GitConfigEntry, ...]
