"""Tests for GitRepository wrapper."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.datatypes import (
    BranchInfo,
    FileStatus,
    RefType,
    RepositoryState,
)
from gitmgr.core.exceptions import RepositoryError, RepositoryNotFoundError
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


class TestBuildRefMap:
    """Tests for build_ref_map()."""

    def test_ref_map_has_head_branch(self, temp_repo):
        repo = GitRepository(temp_repo)
        ref_map = repo.build_ref_map()
        # Should have at least one entry with is_head=True
        found_head = False
        for labels in ref_map.values():
            for label in labels:
                if label.is_head:
                    found_head = True
                    assert label.ref_type == RefType.LOCAL_BRANCH
                    assert label.name == "main"
        assert found_head

    def test_ref_map_multiple_branches(self, temp_repo_with_branches):
        repo = GitRepository(temp_repo_with_branches)
        ref_map = repo.build_ref_map()
        all_names = [
            label.name
            for labels in ref_map.values()
            for label in labels
        ]
        assert "main" in all_names
        assert "feature" in all_names

    def test_ref_map_includes_tags(self, temp_repo):
        repo = GitRepository(temp_repo)
        # Create a tag
        pygit2_repo = repo.pygit2_repo
        pygit2_repo.references.create("refs/tags/v1.0", pygit2_repo.head.target)
        ref_map = repo.build_ref_map()
        tag_labels = [
            label
            for labels in ref_map.values()
            for label in labels
            if label.ref_type == RefType.TAG
        ]
        assert len(tag_labels) == 1
        assert tag_labels[0].name == "v1.0"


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


class TestListTree:
    """Tests for commit tree browsing."""

    def test_list_tree_root(self, temp_repo_with_files):
        """List tree at root of a commit with files."""
        repo = GitRepository(temp_repo_with_files)
        oid = repo.head_oid
        entries = repo.list_tree(oid)

        assert isinstance(entries, list)
        assert len(entries) >= 1

        # hello.txt was committed by the fixture
        names = {e.name for e in entries}
        assert "hello.txt" in names

        # Verify TreeEntry fields
        hello_entry = [e for e in entries if e.name == "hello.txt"][0]
        assert hello_entry.path == "hello.txt"
        assert hello_entry.is_tree is False
        assert hello_entry.size > 0
        assert len(hello_entry.oid) == 40

    def test_list_tree_subdir(self, temp_repo):
        """Create files in a subdirectory, list tree at that path."""
        pygit2_repo = pygit2.Repository(temp_repo)
        workdir = pygit2_repo.workdir

        # Create a subdirectory with a file
        subdir = Path(workdir) / "src"
        subdir.mkdir()
        (subdir / "main.py").write_text("print('hello')\n")
        pygit2_repo.index.add("src/main.py")
        pygit2_repo.index.write()

        sig = pygit2.Signature("Test User", "test@example.com")
        tree = pygit2_repo.index.write_tree()
        parent = pygit2_repo.head.target
        pygit2_repo.create_commit(
            "refs/heads/main", sig, sig, "Add src/main.py", tree, [parent]
        )

        repo = GitRepository(temp_repo)
        oid = repo.head_oid

        # List root - should have "src" directory
        root_entries = repo.list_tree(oid)
        src_entries = [e for e in root_entries if e.name == "src"]
        assert len(src_entries) == 1
        assert src_entries[0].is_tree is True

        # List subdirectory
        sub_entries = repo.list_tree(oid, path="src")
        assert len(sub_entries) == 1
        assert sub_entries[0].name == "main.py"
        assert sub_entries[0].path == "src/main.py"
        assert sub_entries[0].is_tree is False

    def test_list_tree_invalid_oid(self, temp_repo):
        """Test with bad OID raises appropriate error."""
        repo = GitRepository(temp_repo)
        fake_oid = "0" * 40
        with pytest.raises(RepositoryError):
            repo.list_tree(fake_oid)


class TestGetBlobContent:
    """Tests for blob content retrieval."""

    def test_get_blob_content(self, temp_repo_with_files):
        """Get a blob's content by OID and verify bytes match."""
        repo = GitRepository(temp_repo_with_files)
        oid = repo.head_oid

        # Get the tree entries to find a blob OID
        entries = repo.list_tree(oid)
        hello_entry = [e for e in entries if e.name == "hello.txt"][0]

        content = repo.get_blob_content(hello_entry.oid)
        assert isinstance(content, bytes)
        assert b"Hello, World!" in content

    def test_get_blob_content_invalid(self, temp_repo):
        """Test with bad OID raises RepositoryError."""
        repo = GitRepository(temp_repo)
        fake_oid = "0" * 40
        with pytest.raises(RepositoryError):
            repo.get_blob_content(fake_oid)


class TestUserConfig:
    """Tests for user config get/set."""

    def test_get_user_config(self, temp_repo):
        """get_user_config returns (name, email) strings."""
        repo = GitRepository(temp_repo)
        name, email = repo.get_user_config()
        assert isinstance(name, str)
        assert isinstance(email, str)

    def test_set_user_config(self, temp_repo):
        """set_user_config writes values that get_user_config can read back."""
        repo = GitRepository(temp_repo)
        repo.set_user_config("New User", "new@example.com")

        name, email = repo.get_user_config()
        assert name == "New User"
        assert email == "new@example.com"
