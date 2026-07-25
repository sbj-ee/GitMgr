"""Custom exception hierarchy for GitMgr core operations."""


class GitMgrError(Exception):
    """Base exception for all GitMgr errors."""


class RepositoryNotFoundError(GitMgrError):
    """Raised when a Git repository cannot be found at the given path."""

    def __init__(self, path: str):
        self.path = path
        super().__init__(f"No Git repository found at: {path}")


class RepositoryError(GitMgrError):
    """Raised for general repository operation failures."""


class StagingError(GitMgrError):
    """Raised when a staging/unstaging operation fails."""


class CommitError(GitMgrError):
    """Raised when a commit operation fails."""


class BranchError(GitMgrError):
    """Raised when a branch operation fails."""


class MergeError(GitMgrError):
    """Raised when a merge operation fails."""


class MergeConflictError(MergeError):
    """Raised when a merge results in conflicts."""

    def __init__(self, conflicting_files: list[str]):
        self.conflicting_files = conflicting_files
        files = ", ".join(conflicting_files[:5])
        if len(conflicting_files) > 5:
            files += f" ... and {len(conflicting_files) - 5} more"
        super().__init__(f"Merge conflicts in: {files}")


class RemoteError(GitMgrError):
    """Raised when a remote operation fails."""


class CredentialError(RemoteError):
    """Raised when credential resolution fails."""


class StashError(GitMgrError):
    """Raised when a stash operation fails."""


class RebaseError(GitMgrError):
    """Raised when a rebase operation fails."""


class GitFlowError(GitMgrError):
    """Raised when a Git Flow operation fails."""


class PullRequestError(GitMgrError):
    """Raised when a pull request operation fails."""


class PatchError(GitMgrError):
    """Raised when a patch operation fails."""


class LFSError(GitMgrError):
    """Raised when a Git LFS operation fails."""


class ExternalToolError(GitMgrError):
    """Raised when an external diff/merge tool operation fails."""


class WorktreeError(GitMgrError):
    """Raised when a worktree operation fails."""


class SnapshotError(GitMgrError):
    """Raised when a snapshot operation fails."""


class UndoError(GitMgrError):
    """Raised when an undo operation fails."""
