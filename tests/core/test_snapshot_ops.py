"""Tests for SnapshotEngine."""

import datetime
from pathlib import Path

import pygit2
import pytest

from gitmgr.core.exceptions import SnapshotError
from gitmgr.core.snapshot_ops import SNAPSHOT_REF_PREFIX, SnapshotEngine


@pytest.fixture
def repo_with_config(temp_repo):
    """Temp repo with user config set."""
    repo = pygit2.Repository(temp_repo)
    repo.config["user.name"] = "Test User"
    repo.config["user.email"] = "test@example.com"
    return temp_repo


class TestSnapshotEngine:
    """Tests for automatic snapshot operations."""

    def test_create_snapshot(self, repo_with_config):
        """Test creating a snapshot."""
        repo = pygit2.Repository(repo_with_config)
        engine = SnapshotEngine(repo)

        # Create a snapshot
        snapshot = engine.create_snapshot("rebase", "testing snapshot")

        # Verify snapshot ref exists
        assert snapshot.ref_name.startswith(SNAPSHOT_REF_PREFIX)
        assert snapshot.ref_name in repo.references

        # Verify commit exists
        ref = repo.references[snapshot.ref_name]
        commit = repo.get(ref.target)
        assert commit is not None
        assert "Snapshot before rebase" in commit.message
        assert "testing snapshot" in commit.message

        # Verify snapshot info
        assert snapshot.operation == "rebase"
        assert snapshot.commit_oid == str(commit.id)
        assert isinstance(snapshot.timestamp, datetime.datetime)

    def test_list_snapshots(self, repo_with_config):
        """Test listing snapshots sorted by timestamp."""
        repo = pygit2.Repository(repo_with_config)
        engine = SnapshotEngine(repo)

        # Create two snapshots with slight delay
        snap1 = engine.create_snapshot("reset")
        snap2 = engine.create_snapshot("rebase")

        # List snapshots
        snapshots = engine.list_snapshots()

        # Should have both snapshots
        assert len(snapshots) >= 2

        # Should be sorted newest first
        snap2_in_list = None
        snap1_in_list = None

        for snap in snapshots:
            if snap.ref_name == snap2.ref_name:
                snap2_in_list = snap
            if snap.ref_name == snap1.ref_name:
                snap1_in_list = snap

        assert snap2_in_list is not None
        assert snap1_in_list is not None

        # Find positions
        snap2_idx = snapshots.index(snap2_in_list)
        snap1_idx = snapshots.index(snap1_in_list)

        # snap2 should come before snap1 (newer first)
        assert snap2_idx <= snap1_idx

    def test_delete_snapshot(self, repo_with_config):
        """Test deleting a snapshot."""
        repo = pygit2.Repository(repo_with_config)
        engine = SnapshotEngine(repo)

        # Create and delete a snapshot
        snapshot = engine.create_snapshot("test")
        assert snapshot.ref_name in repo.references

        engine.delete_snapshot(snapshot.ref_name)
        assert snapshot.ref_name not in repo.references

    def test_delete_nonexistent_snapshot(self, repo_with_config):
        """Test error when deleting non-existent snapshot."""
        repo = pygit2.Repository(repo_with_config)
        engine = SnapshotEngine(repo)

        with pytest.raises(SnapshotError, match="not found"):
            engine.delete_snapshot("refs/snapshots/nonexistent")

    def test_restore_snapshot(self, repo_with_config):
        """Test restoring from a snapshot."""
        repo = pygit2.Repository(repo_with_config)
        engine = SnapshotEngine(repo)

        # Create a file and commit it
        workdir = Path(repo.workdir)
        test_file = workdir / "test.txt"
        test_file.write_text("original content")

        repo.index.add("test.txt")
        repo.index.write()

        sig = pygit2.Signature("Test User", "test@example.com")
        tree_id = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit("refs/heads/main", sig, sig, "Add test.txt", tree_id, [parent])

        # Create a snapshot
        snapshot = engine.create_snapshot("test")

        # Modify the file
        test_file.write_text("modified content")
        repo.index.add("test.txt")
        repo.index.write()

        # Restore snapshot
        engine.restore_snapshot(snapshot.ref_name)

        # File should be back to original
        assert test_file.read_text() == "original content"

    def test_restore_nonexistent_snapshot(self, repo_with_config):
        """Test error when restoring non-existent snapshot."""
        repo = pygit2.Repository(repo_with_config)
        engine = SnapshotEngine(repo)

        with pytest.raises(SnapshotError, match="not found"):
            engine.restore_snapshot("refs/snapshots/nonexistent")

    def test_cleanup_old_snapshots(self, repo_with_config):
        """Test cleanup of old snapshots."""
        repo = pygit2.Repository(repo_with_config)
        engine = SnapshotEngine(repo)

        # Create a snapshot
        snapshot = engine.create_snapshot("old-operation")

        # Manually create an "old" snapshot by creating ref with old timestamp
        old_ref_name = f"{SNAPSHOT_REF_PREFIX}20200101-000000-ancient"

        # Get current HEAD
        head_oid = repo.head.target

        # Create the old ref
        repo.references.create(old_ref_name, head_oid, force=True)

        # Verify it exists
        assert old_ref_name in repo.references

        # Cleanup snapshots older than 30 days (the old one should be deleted)
        deleted_count = engine.cleanup_old_snapshots(days=30)

        # Old snapshot should be deleted
        assert old_ref_name not in repo.references
        assert deleted_count >= 1

        # Recent snapshot should still exist
        assert snapshot.ref_name in repo.references

    def test_snapshot_without_signature(self, temp_repo):
        """Test snapshot creation without user config (uses default)."""
        repo = pygit2.Repository(temp_repo)
        engine = SnapshotEngine(repo)

        # Should not fail even without user.name/email configured
        snapshot = engine.create_snapshot("test")

        # Verify it was created
        assert snapshot.ref_name in repo.references
        ref = repo.references[snapshot.ref_name]
        commit = repo.get(ref.target)
        assert commit is not None

        # Should have some signature (either from git config or fallback)
        assert commit.author.name != ""
        assert commit.author.email != ""
