"""Tests for RemoteEngine using local bare repository as 'remote'."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.exceptions import RemoteError
from gitmgr.core.remote_ops import RemoteEngine, clone_repository


@pytest.fixture
def local_remote_pair(tmp_path):
    """Create a local repo and a bare 'remote' repo for testing.

    Returns (local_repo_path, remote_repo_path).
    The local repo has 'origin' pointing to the bare repo.
    """
    # Create bare "remote" repository
    remote_path = str(tmp_path / "remote.git")
    remote_repo = pygit2.init_repository(remote_path, bare=True)

    # Create local repository
    local_path = str(tmp_path / "local")
    local_repo = pygit2.init_repository(local_path)

    # Add remote
    local_repo.remotes.create("origin", remote_path)

    # Create initial commit in local
    sig = pygit2.Signature("Test User", "test@example.com")
    tree = local_repo.TreeBuilder().write()
    local_repo.create_commit(
        "refs/heads/main", sig, sig, "Initial commit", tree, []
    )
    local_repo.set_head("refs/heads/main")

    # Add a file and commit
    hello = Path(local_repo.workdir) / "hello.txt"
    hello.write_text("Hello, World!\n")
    local_repo.index.add("hello.txt")
    local_repo.index.write()

    tree = local_repo.index.write_tree()
    parent = local_repo.head.target
    local_repo.create_commit(
        "refs/heads/main", sig, sig, "Add hello.txt", tree, [parent]
    )

    return local_path, remote_path


class TestFetch:
    def test_fetch_from_origin(self, local_remote_pair):
        local_path, remote_path = local_remote_pair

        # First push to the remote so there's something to fetch
        local_repo = pygit2.Repository(local_path)
        engine = RemoteEngine(local_repo)
        engine.push()

        # Set the bare remote's HEAD to main so clones get the right branch
        remote_repo = pygit2.Repository(remote_path)
        remote_repo.set_head("refs/heads/main")

        # Create a new commit in a second clone
        clone_path = str(Path(local_path).parent / "clone")
        clone_repo = pygit2.clone_repository(remote_path, clone_path)
        hello = Path(clone_repo.workdir) / "hello.txt"
        hello.write_text("Modified by clone\n")
        clone_repo.index.add("hello.txt")
        clone_repo.index.write()
        sig = pygit2.Signature("Clone User", "clone@example.com")
        tree = clone_repo.index.write_tree()
        parent = clone_repo.head.target
        clone_repo.create_commit(
            "refs/heads/main", sig, sig, "Clone commit", tree, [parent]
        )
        # Push clone changes to remote
        clone_remote = clone_repo.remotes["origin"]
        clone_remote.push(["refs/heads/main:refs/heads/main"])

        # Now fetch in original local
        result = engine.fetch()
        assert result["remote"] == "origin"

    def test_fetch_nonexistent_remote_raises(self, local_remote_pair):
        local_path, _ = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        with pytest.raises(RemoteError, match="Remote not found"):
            engine.fetch(remote_name="nonexistent")

    def test_fetch_with_progress(self, local_remote_pair):
        local_path, _ = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        messages = []
        engine.fetch(message_cb=lambda msg: messages.append(msg))
        assert len(messages) >= 1  # At least "Fetching from origin..."


class TestPush:
    def test_push_to_origin(self, local_remote_pair):
        local_path, remote_path = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        result = engine.push()
        assert result["remote"] == "origin"

        # Verify the remote has the commit
        remote_repo = pygit2.Repository(remote_path)
        assert not remote_repo.is_empty
        main_ref = remote_repo.references.get("refs/heads/main")
        assert main_ref is not None

    def test_push_nonexistent_remote_raises(self, local_remote_pair):
        local_path, _ = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        with pytest.raises(RemoteError, match="Remote not found"):
            engine.push(remote_name="nonexistent")

    def test_push_with_messages(self, local_remote_pair):
        local_path, _ = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        messages = []
        engine.push(message_cb=lambda msg: messages.append(msg))
        assert any("Pushing" in m for m in messages)


class TestPull:
    def test_pull_up_to_date(self, local_remote_pair):
        local_path, _ = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        # Push first so remote has our commits
        engine.push()

        # Pull should be up to date
        result = engine.pull()
        assert result["merge"] == "up_to_date"

    def test_pull_fast_forward(self, local_remote_pair):
        local_path, remote_path = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        # Push local to remote
        engine.push()

        # Set the bare remote's HEAD to main so clones get the right branch
        remote_repo = pygit2.Repository(remote_path)
        remote_repo.set_head("refs/heads/main")

        # Create a commit directly in the remote via a clone
        clone_path = str(Path(local_path).parent / "clone2")
        clone_repo = pygit2.clone_repository(remote_path, clone_path)
        new_file = Path(clone_repo.workdir) / "new.txt"
        new_file.write_text("New file\n")
        clone_repo.index.add("new.txt")
        clone_repo.index.write()
        sig = pygit2.Signature("Clone User", "clone@example.com")
        tree = clone_repo.index.write_tree()
        parent = clone_repo.head.target
        clone_repo.create_commit(
            "refs/heads/main", sig, sig, "Add new.txt", tree, [parent]
        )
        clone_remote = clone_repo.remotes["origin"]
        clone_remote.push(["refs/heads/main:refs/heads/main"])

        # Pull in original - should fast-forward
        result = engine.pull()
        assert result["merge"] == "fast_forward"

        # Verify the file exists in working dir
        assert (Path(repo.workdir) / "new.txt").exists()

    def test_pull_rebase_up_to_date(self, local_remote_pair):
        local_path, _ = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        engine.push()

        result = engine.pull(rebase=True)
        assert result["merge"] == "up_to_date"

    def test_pull_rebase_fast_forward(self, local_remote_pair):
        local_path, remote_path = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        engine.push()

        remote_repo = pygit2.Repository(remote_path)
        remote_repo.set_head("refs/heads/main")

        # Create commit via clone
        clone_path = str(Path(local_path).parent / "clone_rebase_ff")
        clone_repo = pygit2.clone_repository(remote_path, clone_path)
        new_file = Path(clone_repo.workdir) / "rebase_ff.txt"
        new_file.write_text("Rebase fast-forward\n")
        clone_repo.index.add("rebase_ff.txt")
        clone_repo.index.write()
        sig = pygit2.Signature("Clone User", "clone@example.com")
        tree = clone_repo.index.write_tree()
        parent = clone_repo.head.target
        clone_repo.create_commit(
            "refs/heads/main", sig, sig, "Add rebase_ff.txt", tree, [parent]
        )
        clone_repo.remotes["origin"].push(["refs/heads/main:refs/heads/main"])

        result = engine.pull(rebase=True)
        assert result["merge"] == "fast_forward"
        assert (Path(repo.workdir) / "rebase_ff.txt").exists()

    def test_pull_rebase_diverged(self, local_remote_pair):
        local_path, remote_path = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        # Push initial state to remote
        engine.push()

        remote_repo = pygit2.Repository(remote_path)
        remote_repo.set_head("refs/heads/main")

        # Create a remote commit via clone
        clone_path = str(Path(local_path).parent / "clone_rebase_div")
        clone_repo = pygit2.clone_repository(remote_path, clone_path)
        remote_file = Path(clone_repo.workdir) / "remote_change.txt"
        remote_file.write_text("Remote change\n")
        clone_repo.index.add("remote_change.txt")
        clone_repo.index.write()
        sig = pygit2.Signature("Clone User", "clone@example.com")
        tree = clone_repo.index.write_tree()
        parent = clone_repo.head.target
        clone_repo.create_commit(
            "refs/heads/main", sig, sig, "Remote commit", tree, [parent]
        )
        clone_repo.remotes["origin"].push(["refs/heads/main:refs/heads/main"])

        # Create a local commit (diverges from remote)
        local_file = Path(repo.workdir) / "local_change.txt"
        local_file.write_text("Local change\n")
        repo.index.add("local_change.txt")
        repo.index.write()
        local_sig = pygit2.Signature("Local User", "local@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", local_sig, local_sig, "Local commit", tree, [parent]
        )

        head_before = repo.head.target

        result = engine.pull(rebase=True)
        assert result["merge"] == "rebased"
        assert result["replayed"] == 1

        # Both files should exist
        assert (Path(repo.workdir) / "remote_change.txt").exists()
        assert (Path(repo.workdir) / "local_change.txt").exists()

        # HEAD should have changed (rebased commit has different OID)
        assert repo.head.target != head_before


class TestCloneRepository:
    def test_clone_repository(self, local_remote_pair, tmp_path):
        """Clone from a local bare repo that has content."""
        local_path, remote_path = local_remote_pair
        local_repo = pygit2.Repository(local_path)
        engine = RemoteEngine(local_repo)

        # Push so the bare remote has content
        engine.push()

        # Set the bare remote's HEAD to main
        remote_repo = pygit2.Repository(remote_path)
        remote_repo.set_head("refs/heads/main")

        # Clone the bare repo to a new location
        clone_dest = str(tmp_path / "cloned_repo")
        result_path = clone_repository(remote_path, clone_dest)

        assert Path(result_path).exists()
        cloned_repo = pygit2.Repository(result_path)
        assert not cloned_repo.is_empty
        assert (Path(result_path) / "hello.txt").exists()

    def test_clone_repository_bad_url(self, tmp_path):
        """Clone with a bad URL raises RemoteError."""
        bad_url = str(tmp_path / "nonexistent_repo.git")
        clone_dest = str(tmp_path / "clone_dest")

        with pytest.raises(RemoteError, match="Clone failed"):
            clone_repository(bad_url, clone_dest)


class TestPushWithLease:
    def test_push_with_lease_no_remote_changes(self, local_remote_pair):
        """push_with_lease succeeds when remote hasn't changed."""
        local_path, remote_path = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        # Initial push to establish tracking refs
        engine.push()

        # Fetch to create tracking ref
        engine.fetch()

        # Make a local commit
        new_file = Path(repo.workdir) / "lease_test.txt"
        new_file.write_text("push with lease test\n")
        repo.index.add("lease_test.txt")
        repo.index.write()
        sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", sig, sig, "Lease test commit", tree, [parent]
        )

        # push_with_lease should succeed since remote hasn't changed
        result = engine.push_with_lease()
        assert result["remote"] == "origin"
        assert result["force_with_lease"] is True

    def test_push_with_lease_remote_changed(self, local_remote_pair):
        """push_with_lease raises RemoteError when remote has diverged."""
        local_path, remote_path = local_remote_pair
        repo = pygit2.Repository(local_path)
        engine = RemoteEngine(repo)

        # Push initial state to remote
        engine.push()

        # Set the bare remote's HEAD to main
        remote_repo = pygit2.Repository(remote_path)
        remote_repo.set_head("refs/heads/main")

        # Fetch to create tracking ref
        engine.fetch()

        # Simulate someone else pushing to the remote via a clone
        clone_path = str(Path(local_path).parent / "interloper")
        clone_repo = pygit2.clone_repository(remote_path, clone_path)
        interloper_file = Path(clone_repo.workdir) / "interloper.txt"
        interloper_file.write_text("Someone else's commit\n")
        clone_repo.index.add("interloper.txt")
        clone_repo.index.write()
        sig = pygit2.Signature("Interloper", "interloper@example.com")
        tree = clone_repo.index.write_tree()
        parent = clone_repo.head.target
        clone_repo.create_commit(
            "refs/heads/main", sig, sig, "Interloper commit", tree, [parent]
        )
        clone_repo.remotes["origin"].push(["refs/heads/main:refs/heads/main"])

        # Make a local commit
        local_file = Path(repo.workdir) / "local_lease.txt"
        local_file.write_text("Local change\n")
        repo.index.add("local_lease.txt")
        repo.index.write()
        local_sig = pygit2.Signature("Test User", "test@example.com")
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/main", local_sig, local_sig, "Local commit", tree, [parent]
        )

        # push_with_lease should detect the remote change and raise
        with pytest.raises(RemoteError, match="changed"):
            engine.push_with_lease()
