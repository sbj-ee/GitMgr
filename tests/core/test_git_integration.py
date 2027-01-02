"""Filters, hooks and symlinks behave as they do with git itself."""

import os
import subprocess

import pygit2
import pytest

from gitmgr.core.commit_ops import CommitEngine
from gitmgr.core.exceptions import CommitError, MergeError, StagingError
from gitmgr.core.git_cli import write_worktree_file
from gitmgr.core.merge_ops import MergeEngine
from gitmgr.core.staging import StagingEngine


def git(cwd, *args):
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.name", "Test")
    git(path, "config", "user.email", "test@example.com")
    return path


def commit(path, message):
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", message)
    return git(path, "rev-parse", "HEAD")


def add_hook(path, name, body):
    hook = path / ".git" / "hooks" / name
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\n{body}\n")
    hook.chmod(0o755)


class TestFilters:
    """A filter that stores upper case stands in for Git LFS."""

    @pytest.fixture
    def filtered(self, repo):
        git(repo, "config", "filter.up.clean", "tr a-z A-Z")
        git(repo, "config", "filter.up.smudge", "tr A-Z a-z")
        (repo / ".gitattributes").write_text("*.bin filter=up\n")
        (repo / "a.bin").write_text("hello\n")
        commit(repo, "base")
        (repo / "a.bin").write_text("changed\n")
        return repo, StagingEngine(pygit2.Repository(str(repo)))

    def test_stage_file(self, filtered):
        repo, engine = filtered
        engine.stage_file("a.bin")
        assert git(repo, "show", ":a.bin") == "CHANGED"

    def test_stage_all(self, filtered):
        repo, engine = filtered
        engine.stage_all()
        assert git(repo, "show", ":a.bin") == "CHANGED"

    def test_discard(self, filtered):
        repo, engine = filtered
        engine.discard_file("a.bin")
        assert (repo / "a.bin").read_text() == "hello\n"

    def test_partial_staging_is_refused(self, filtered):
        _, engine = filtered
        with pytest.raises(StagingError, match="whole file"):
            engine.stage_hunk("a.bin", 0)

    @pytest.mark.parametrize(
        "operation", ["unstage_hunk", "unstage_lines", "discard_hunk", "discard_lines"]
    )
    def test_partial_unstage_and_discard_are_refused(self, filtered, operation):
        repo, engine = filtered
        if operation.startswith("unstage"):
            engine.stage_file("a.bin")
        before_index = git(repo, "ls-files", "--stage")
        before_content = git(repo, "show", ":a.bin")

        with pytest.raises(StagingError, match="whole file"):
            args = ("a.bin", 0, {0}) if operation.endswith("lines") else ("a.bin", 0)
            getattr(engine, operation)(*args)

        assert git(repo, "ls-files", "--stage") == before_index
        assert git(repo, "show", ":a.bin") == before_content
        assert (repo / "a.bin").read_text() == "changed\n"

    def test_fast_forward(self, filtered):
        repo, _ = filtered
        git(repo, "checkout", "-q", "-b", "topic")
        commit(repo, "topic")
        git(repo, "checkout", "-q", "main")
        MergeEngine(pygit2.Repository(str(repo))).merge_branch("topic")
        assert (repo / "a.bin").read_text() == "changed\n"


def test_stage_path_is_literal(repo):
    (repo / "*.txt").write_text("x")
    (repo / "b.txt").write_text("x")
    StagingEngine(pygit2.Repository(str(repo))).stage_file("*.txt")
    assert git(repo, "ls-files") == "*.txt"


class TestHooks:
    @pytest.fixture
    def staged(self, repo):
        (repo / "f").write_text("1")
        commit(repo, "base")
        (repo / "f").write_text("2")
        git(repo, "add", "f")
        return repo, CommitEngine(pygit2.Repository(str(repo)))

    def test_failing_pre_commit_blocks_commit_and_amend(self, staged):
        repo, engine = staged
        add_hook(repo, "pre-commit", "echo 'secret found' >&2; exit 1")
        head = git(repo, "rev-parse", "HEAD")
        with pytest.raises(CommitError, match="secret found"):
            engine.create_commit("msg")
        with pytest.raises(CommitError, match="secret found"):
            engine.amend_commit("msg")
        assert git(repo, "rev-parse", "HEAD") == head

    def test_commit_msg_hook_can_edit_message(self, staged):
        repo, engine = staged
        add_hook(repo, "commit-msg", 'echo "Ticket: 1" >> "$1"')
        engine.create_commit("msg\n")
        assert git(repo, "log", "-1", "--format=%B") == "msg\nTicket: 1"

    def test_merge_is_concluded_with_both_parents(self, repo):
        (repo / "f").write_text("base\n")
        commit(repo, "base")
        git(repo, "checkout", "-q", "-b", "topic")
        (repo / "f").write_text("topic\n")
        theirs = commit(repo, "topic")
        git(repo, "checkout", "-q", "main")
        (repo / "f").write_text("main\n")
        ours = commit(repo, "main")
        handle = pygit2.Repository(str(repo))
        engine = MergeEngine(handle)
        engine.merge_branch("topic")
        engine.resolve_all_theirs(["f"])
        oid = CommitEngine(handle).create_commit("merged")
        assert [str(p) for p in handle[oid].parent_ids] == [ours, theirs]
        assert handle.state() == 0


class TestSymlinks:
    @pytest.fixture
    def outside(self, tmp_path):
        target = tmp_path / "outside"
        target.mkdir()
        (target / "f").write_text("original")
        return target

    def test_checkout_file_replaces_symlink(self, repo, outside):
        (repo / "f").write_text("payload")
        old = commit(repo, "file")
        (repo / "f").unlink()
        (repo / "f").symlink_to(outside / "f")
        commit(repo, "symlink")
        StagingEngine(pygit2.Repository(str(repo))).checkout_file_at_commit("f", old)
        assert (outside / "f").read_text() == "original"
        assert not (repo / "f").is_symlink()
        assert (repo / "f").read_text() == "payload"

    def test_checkout_file_below_symlinked_folder(self, repo, outside):
        (repo / "d").mkdir()
        (repo / "d" / "f").write_text("payload")
        old = commit(repo, "folder")
        git(repo, "rm", "-rq", "d")
        (repo / "d").symlink_to(outside)
        commit(repo, "symlink")
        try:
            StagingEngine(pygit2.Repository(str(repo))).checkout_file_at_commit("d/f", old)
        except StagingError:
            pass  # Refusing is fine too; writing outside is not
        assert (outside / "f").read_text() == "original"

    def test_discard_replaces_symlink(self, repo, outside):
        (repo / "f").write_text("tracked")
        commit(repo, "file")
        (repo / "f").unlink()
        (repo / "f").symlink_to(outside / "f")
        StagingEngine(pygit2.Repository(str(repo))).discard_file("f")
        assert (outside / "f").read_text() == "original"
        assert (repo / "f").read_text() == "tracked"

    def test_resolving_conflict_does_not_follow_symlink(self, repo, outside):
        (repo / "f").write_text("base\n")
        commit(repo, "base")
        git(repo, "checkout", "-q", "-b", "topic")
        (repo / "f").write_text("payload\n")
        commit(repo, "topic")
        git(repo, "checkout", "-q", "main")
        (repo / "f").unlink()
        (repo / "f").symlink_to(outside / "f")
        commit(repo, "symlink")
        engine = MergeEngine(pygit2.Repository(str(repo)))
        try:
            engine.merge_branch("topic")
        except MergeError:
            pytest.skip("libgit2 refused the merge")
        engine.resolve_all_theirs(["f"])
        assert (outside / "f").read_text() == "original"
        assert (repo / "f").read_text() == "payload\n"
        engine.abort()
        assert os.readlink(repo / "f") == str(outside / "f")

    def test_write_below_symlinked_folder_is_refused(self, repo, outside):
        (repo / "d").symlink_to(outside)
        handle = pygit2.Repository(str(repo))
        for path in ("d/f", "../outside/f", str(outside / "f")):
            with pytest.raises(Exception, match="symbolic link|outside the repository"):
                write_worktree_file(handle, path, b"payload")
        assert (outside / "f").read_text() == "original"
