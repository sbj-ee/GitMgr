"""Tests for GitRepository wrapper."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.datatypes import (
    BranchInfo,
    FileStatus,
    RepositoryState,
)
from gitmgr.core.exceptions import RepositoryNotFoundError
from gitmgr.core.repository import GitRepository, discover_repository


class TestGitRepositoryOpen:
    """Tests for opening and inspecting repositories."""

    def test_open_valid_repo(self, temp_repo):
        repo = GitRepository(temp_repo)
        assert repo.path.rstrip("/") == temp_repo.rstrip("/")
        assert not repo.is_empty
        assert not repo.is_bare

    def test_open_nonexistent_path(self, tmp_path):
        with pytest.raises(RepositoryNotFoundError):
            GitRepository(str(tmp_path / "nonexistent"))

    def test_open_non_repo_directory(self, tmp_path):
        with pytest.raises(RepositoryNotFoundError):
            GitRepository(str(tmp_path))

    def test_repr(self, temp_repo):
        repo = GitRepository(temp_repo)
        assert "GitRepository(" in repr(repo)
        assert temp_repo in repr(repo)


class TestHeadProperties:
    """Tests for HEAD-related properties."""

    def test_head_branch_name(self, temp_repo):
        repo = GitRepository(temp_repo)
        assert repo.head_branch_name == "main"

    def test_head_oid_is_not_none(self, temp_repo):
        repo = GitRepository(temp_repo)
        assert repo.head_oid is not None
        assert len(repo.head_oid) == 40  # Full SHA

    def test_head_is_not_detached(self, temp_repo):
        repo = GitRepository(temp_repo)
        assert not repo.head_is_detached

    def test_head_is_not_unborn(self, temp_repo):
        repo = GitRepository(temp_repo)
        assert not repo.head_is_unborn

    def test_state_is_normal(self, temp_repo):
        repo = GitRepository(temp_repo)
        assert repo.state == RepositoryState.NORMAL

    def test_git_dir(self, temp_repo):
        repo = GitRepository(temp_repo)
        assert repo.git_dir.rstrip("/").endswith(".git")


class TestGetStatus:
    """Tests for file status detection."""

    def test_clean_repo_has_no_status(self, temp_repo):
        repo = GitRepository(temp_repo)
        entries = repo.get_status()
        assert entries == []

    def test_modified_file_detected(self, temp_repo_with_files):
        repo = GitRepository(temp_repo_with_files)
        entries = repo.get_status()

        # Should have unstaged modified hello.txt and untracked newfile.txt
        unstaged = [e for e in entries if not e.is_staged]
        paths = {e.path for e in unstaged}
        assert "hello.txt" in paths
        assert "newfile.txt" in paths

    def test_untracked_file_status(self, temp_repo_with_files):
        repo = GitRepository(temp_repo_with_files)
        entries = repo.get_status()

        untracked = [
            e for e in entries
            if e.path == "newfile.txt" and not e.is_staged
        ]
        assert len(untracked) == 1
        assert untracked[0].status == FileStatus.UNTRACKED

    def test_modified_file_status(self, temp_repo_with_files):
        repo = GitRepository(temp_repo_with_files)
        entries = repo.get_status()

        modified = [
            e for e in entries
            if e.path == "hello.txt" and not e.is_staged
        ]
        assert len(modified) == 1
        assert modified[0].status == FileStatus.MODIFIED

    def test_staged_file_detected(self, temp_repo_with_files):
        """Stage a file and verify it shows as staged."""
        pygit2_repo = pygit2.Repository(temp_repo_with_files)
        pygit2_repo.index.add("hello.txt")
        pygit2_repo.index.write()

        repo = GitRepository(temp_repo_with_files)
        staged = repo.get_staged_files()
        assert any(e.path == "hello.txt" for e in staged)

    def test_get_staged_files_filter(self, temp_repo_with_files):
        repo = GitRepository(temp_repo_with_files)
        staged = repo.get_staged_files()
        assert all(e.is_staged for e in staged)

    def test_get_unstaged_files_filter(self, temp_repo_with_files):
        repo = GitRepository(temp_repo_with_files)
        unstaged = repo.get_unstaged_files()
        assert all(not e.is_staged for e in unstaged)

    def test_deleted_file_detected(self, temp_repo_with_files):
        """Delete a committed file and verify detection."""
        repo_path = temp_repo_with_files
        (Path(repo_path) / "hello.txt").unlink()

        repo = GitRepository(repo_path)
        entries = repo.get_status()
        deleted = [
            e for e in entries
            if e.path == "hello.txt" and e.status == FileStatus.DELETED
        ]
        assert len(deleted) == 1


class TestListBranches:
    """Tests for branch listing."""

    def test_list_branches_main_only(self, temp_repo):
        repo = GitRepository(temp_repo)
        branches = repo.list_branches(include_remote=False)
        assert len(branches) == 1
        assert branches[0].name == "main"
        assert branches[0].is_head is True
        assert branches[0].is_remote is False

    def test_list_branches_with_feature(self, temp_repo_with_branches):
        repo = GitRepository(temp_repo_with_branches)
        branches = repo.list_branches(include_remote=False)
        names = {b.name for b in branches}
        assert "main" in names
        assert "feature" in names

    def test_head_branch_marked(self, temp_repo_with_branches):
        repo = GitRepository(temp_repo_with_branches)
        branches = repo.list_branches(include_remote=False)
        head_branches = [b for b in branches if b.is_head]
        assert len(head_branches) == 1
        assert head_branches[0].name == "main"


class TestListRemotes:
    """Tests for remote listing."""

    def test_no_remotes(self, temp_repo):
        repo = GitRepository(temp_repo)
        remotes = repo.list_remotes()
        assert remotes == []


class TestListTags:
    """Tests for tag listing."""

    def test_no_tags(self, temp_repo):
        repo = GitRepository(temp_repo)
        tags = repo.list_tags()
        assert tags == []

    def test_tag_listed(self, temp_repo):
        pygit2_repo = pygit2.Repository(temp_repo)
        target = pygit2_repo.head.target
        pygit2_repo.create_reference("refs/tags/v1.0", target)

        repo = GitRepository(temp_repo)
        tags = repo.list_tags()
        assert len(tags) == 1
        assert tags[0].name == "v1.0"


class TestListStashes:
    """Tests for stash listing."""

    def test_no_stashes(self, temp_repo):
        repo = GitRepository(temp_repo)
        stashes = repo.list_stashes()
        assert stashes == []


class TestGetCommitInfo:
    """Tests for commit info retrieval."""

    def test_get_head_commit(self, temp_repo):
        repo = GitRepository(temp_repo)
        oid = repo.head_oid
        info = repo.get_commit_info(oid)
        assert info.oid == oid
        assert info.summary == "Initial commit"
        assert info.author_name == "Test User"
        assert info.author_email == "test@example.com"

    def test_short_oid(self, temp_repo):
        repo = GitRepository(temp_repo)
        info = repo.get_commit_info(repo.head_oid)
        assert len(info.short_oid) >= 4
        assert info.oid.startswith(info.short_oid)

    def test_commit_has_dates(self, temp_repo):
        repo = GitRepository(temp_repo)
        info = repo.get_commit_info(repo.head_oid)
        assert info.author_date is not None
        assert info.committer_date is not None

    def test_initial_commit_has_no_parents(self, temp_repo):
        repo = GitRepository(temp_repo)
        info = repo.get_commit_info(repo.head_oid)
        assert info.parent_oids == []
        assert not info.is_merge

    def test_second_commit_has_parent(self, temp_repo_with_files):
        repo = GitRepository(temp_repo_with_files)
        info = repo.get_commit_info(repo.head_oid)
        assert len(info.parent_oids) == 1
        assert info.summary == "Add hello.txt"


class TestDiscoverRepository:
    """Tests for repository discovery."""

    def test_discover_from_root(self, temp_repo):
        found = discover_repository(temp_repo)
        assert found.rstrip("/") == temp_repo.rstrip("/")

    def test_discover_from_subdirectory(self, temp_repo):
        subdir = Path(temp_repo) / "subdir"
        subdir.mkdir()
        found = discover_repository(str(subdir))
        assert found.rstrip("/") == temp_repo.rstrip("/")

    def test_discover_nonexistent_raises(self, tmp_path):
        with pytest.raises(RepositoryNotFoundError):
            discover_repository(str(tmp_path))
