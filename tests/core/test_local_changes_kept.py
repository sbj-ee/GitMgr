"""Operations must never silently destroy uncommitted or untracked work."""

import subprocess
from pathlib import Path

import pygit2
import pytest

from gitmgr.core.exceptions import MergeError, RebaseError, RemoteError
from gitmgr.core.merge_ops import MergeEngine
from gitmgr.core.rebase_ops import RebaseEngine
from gitmgr.core.remote_ops import RemoteEngine
from gitmgr.core.undo_ops import UndoEngine, UndoStack


def git(cwd, *args):
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def make_repo(path: Path) -> Path:
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.name", "Test")
    git(path, "config", "user.email", "test@example.com")
    (path / "f").write_text("base\n")
    (path / "g").write_text("base\n")
    commit(path, "base")
    return path


def commit(path, message):
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", message)
    return git(path, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    """main, plus a branch 'topic' one commit ahead that changes only f."""
    path = make_repo(tmp_path / "repo")
    git(path, "checkout", "-q", "-b", "topic")
    (path / "f").write_text("topic\n")
    (path / "added").write_text("topic\n")
    commit(path, "topic")
    git(path, "checkout", "-q", "main")
    return path


@pytest.fixture
def clone(tmp_path):
    """(upstream, clone), with upstream one commit ahead that changes only f."""
    upstream = make_repo(tmp_path / "upstream")
    path = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(upstream), str(path))
    git(path, "config", "user.name", "Test")
    git(path, "config", "user.email", "test@example.com")
    (upstream / "f").write_text("upstream\n")
    commit(upstream, "upstream")
    return upstream, path


def merge(path, name="topic"):
    return MergeEngine(pygit2.Repository(str(path))).merge_branch(name)


class TestFastForwardMerge:
    def test_unrelated_edit_survives(self, repo):
        (repo / "g").write_text("my work\n")
        assert merge(repo) == {"result": "fast_forward"}
        assert (repo / "f").read_text() == "topic\n"
        assert (repo / "g").read_text() == "my work\n"
        assert git(repo, "status", "--porcelain") == "M g"

    def test_deleted_files_stay_deleted(self, repo):
        (repo / "g").unlink()
        merge(repo)
        assert not (repo / "g").exists()

    @pytest.mark.parametrize("name", ["f", "added"])
    def test_overlapping_work_is_refused(self, repo, name):
        (repo / name).write_text("my work\n")
        head = git(repo, "rev-parse", "HEAD")
        with pytest.raises(MergeError, match="nothing was changed"):
            merge(repo)
        assert (repo / name).read_text() == "my work\n"
        assert git(repo, "rev-parse", "HEAD") == head

    def test_undo_keeps_unrelated_edit(self, repo):
        (repo / "g").write_text("my work\n")
        handle = pygit2.Repository(str(repo))
        stack = UndoStack()
        stack.record(UndoEngine.record_head(handle, "merge", reset_mode="keep"))
        merge(repo)
        UndoEngine.apply_undo(handle, stack)
        assert (repo / "f").read_text() == "base\n"
        assert (repo / "g").read_text() == "my work\n"


class TestMerge:
    @pytest.fixture
    def diverged(self, repo):
        (repo / "other").write_text("main\n")
        commit(repo, "main moves on")
        return repo

    @pytest.fixture
    def conflicting(self, repo):
        (repo / "f").write_text("main\n")
        commit(repo, "conflict")
        return repo

    def test_staged_changes_are_not_swept_into_the_merge(self, diverged):
        (diverged / "g").write_text("staged\n")
        git(diverged, "add", "g")
        with pytest.raises(MergeError, match="staged changes"):
            merge(diverged)
        assert (diverged / "g").read_text() == "staged\n"

    def test_abort_keeps_untracked_files_and_edits(self, conflicting):
        (conflicting / "notes.txt").write_text("untracked\n")
        (conflicting / "g").write_text("my work\n")
        assert merge(conflicting)["result"] == "conflicts"
        handle = pygit2.Repository(str(conflicting))
        MergeEngine(handle).abort()
        assert (conflicting / "notes.txt").read_text() == "untracked\n"
        assert (conflicting / "g").read_text() == "my work\n"
        assert (conflicting / "f").read_text() == "main\n"
        assert not (conflicting / "added").exists()
        assert not (conflicting / ".git" / "MERGE_HEAD").exists()

    def test_abort_after_resolving(self, conflicting):
        merge(conflicting)
        engine = MergeEngine(pygit2.Repository(str(conflicting)))
        engine.resolve_all_theirs(["f"])
        engine.abort()
        assert (conflicting / "f").read_text() == "main\n"
        assert git(conflicting, "status", "--porcelain") == ""

    def test_undo_of_conflicted_merge(self, conflicting):
        handle = pygit2.Repository(str(conflicting))
        stack = UndoStack()
        stack.record(UndoEngine.record_head(handle, "merge", reset_mode="keep"))
        merge(conflicting)
        UndoEngine.apply_undo(handle, stack)
        assert git(conflicting, "status", "--porcelain") == ""


class TestPull:
    @pytest.mark.parametrize("rebase", [False, True])
    def test_unrelated_edit_survives(self, clone, rebase):
        _, path = clone
        (path / "g").write_text("my work\n")
        result = RemoteEngine(pygit2.Repository(str(path))).pull(rebase=rebase)
        assert result["merge"] == "fast_forward"
        assert (path / "f").read_text() == "upstream\n"
        assert (path / "g").read_text() == "my work\n"

    @pytest.mark.parametrize("local_commit", [False, True])
    def test_overlapping_edit_is_refused(self, clone, local_commit):
        _, path = clone
        if local_commit:
            (path / "mine").write_text("x\n")
            commit(path, "mine")
        (path / "f").write_text("my work\n")
        head = git(path, "rev-parse", "HEAD")
        with pytest.raises(RemoteError, match="nothing was changed"):
            RemoteEngine(pygit2.Repository(str(path))).pull(rebase=True)
        assert (path / "f").read_text() == "my work\n"
        assert git(path, "rev-parse", "HEAD") == head


class TestRebase:
    def test_overlapping_edit_is_refused(self, repo):
        git(repo, "checkout", "-q", "topic")
        engine = RebaseEngine(pygit2.Repository(str(repo)))
        steps = engine.get_rebase_plan(onto_ref="main")
        steps[0].action = type(steps[0].action).DROP
        (repo / "f").write_text("my work\n")
        with pytest.raises(RebaseError, match="nothing was changed"):
            engine.execute_rebase(steps, onto_ref="main")
        assert (repo / "f").read_text() == "my work\n"

    def test_abort_without_a_rebase_keeps_edits(self, repo):
        (repo / "f").write_text("my work\n")
        RebaseEngine(pygit2.Repository(str(repo))).abort()
        assert (repo / "f").read_text() == "my work\n"


class TestForcePushWithLease:
    @pytest.fixture
    def shared(self, tmp_path):
        """(mine, theirs), two clones of one bare repository."""
        seed = make_repo(tmp_path / "seed")
        bare = tmp_path / "bare.git"
        git(tmp_path, "clone", "-q", "--bare", str(seed), str(bare))
        clones = []
        for name in ("mine", "theirs"):
            git(tmp_path, "clone", "-q", str(bare), name)
            git(tmp_path / name, "config", "user.name", name)
            git(tmp_path / name, "config", "user.email", f"{name}@example.com")
            clones.append(tmp_path / name)
        return (*clones, bare)

    def test_refused_after_background_fetch(self, shared):
        mine, theirs, bare = shared
        (theirs / "theirs").write_text("x\n")
        their_oid = commit(theirs, "theirs")
        git(theirs, "push", "-q")
        engine = RemoteEngine(pygit2.Repository(str(mine)))
        engine.fetch()  # What auto-fetch does, unseen by the user
        git(mine, "commit", "-q", "--amend", "-m", "rewritten")
        with pytest.raises(RemoteError, match="never part of your branch"):
            engine.push_with_lease()
        assert git(bare, "rev-parse", "main") == their_oid

    def test_rewriting_own_pushed_commit_is_allowed(self, shared):
        mine, _, bare = shared
        (mine / "mine").write_text("x\n")
        commit(mine, "mine")
        git(mine, "push", "-q")
        git(mine, "commit", "-q", "--amend", "-m", "rewritten")
        RemoteEngine(pygit2.Repository(str(mine))).push_with_lease()
        assert git(bare, "rev-parse", "main") == git(mine, "rev-parse", "HEAD")

    def test_push_between_fetch_and_push_is_refused(self, shared, monkeypatch):
        mine, theirs, bare = shared
        git(mine, "commit", "-q", "--amend", "-m", "rewritten")
        engine = RemoteEngine(pygit2.Repository(str(mine)))
        fetch = engine.fetch

        def fetch_then_someone_pushes(*args, **kwargs):
            fetch(*args, **kwargs)
            (theirs / "theirs").write_text("x\n")
            commit(theirs, "theirs")
            git(theirs, "push", "-q")

        monkeypatch.setattr(engine, "fetch", fetch_then_someone_pushes)
        with pytest.raises(RemoteError, match="changed just now"):
            engine.push_with_lease()
        assert git(bare, "rev-parse", "main") == git(theirs, "rev-parse", "HEAD")


def test_rejected_push_is_reported(clone):
    _, path = clone
    callbacks = RemoteEngine(pygit2.Repository(str(path)))._make_callbacks()
    callbacks.push_update_reference("refs/heads/main", None)
    with pytest.raises(RemoteError, match="protected branch"):
        callbacks.push_update_reference("refs/heads/main", "protected branch")
