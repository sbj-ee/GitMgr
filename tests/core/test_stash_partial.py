"""Tests for partial/file-level stash operations."""

from __future__ import annotations

import os

import pytest

from gitmgr.core.stash_ops import StashEngine


@pytest.fixture
def stash_repo(tmp_path):
    """Create a repo with some committed files for stash testing."""
    import pygit2

    repo = pygit2.init_repository(str(tmp_path), False)
    # Set HEAD to main
    repo.set_head("refs/heads/main")

    # Create initial commit with two files
    for name, content in [("file_a.txt", "aaa"), ("file_b.txt", "bbb")]:
        (tmp_path / name).write_text(content)
        repo.index.add(name)

    repo.index.write()
    sig = pygit2.Signature("Test", "test@test.com")
    tree = repo.index.write_tree()
    repo.create_commit("refs/heads/main", sig, sig, "init", tree, [])

    return repo


def test_stash_specific_files(stash_repo):
    """Stash only specified files, leaving others modified."""
    workdir = stash_repo.workdir

    # Modify both files
    with open(os.path.join(workdir, "file_a.txt"), "w") as f:
        f.write("modified a")
    with open(os.path.join(workdir, "file_b.txt"), "w") as f:
        f.write("modified b")

    engine = StashEngine(stash_repo)
    ref = engine.stash_files(["file_a.txt"])

    assert ref == "stash@{0}"

    # file_a.txt should be restored to original
    with open(os.path.join(workdir, "file_a.txt")) as f:
        assert f.read() == "aaa"

    # file_b.txt should still be modified
    with open(os.path.join(workdir, "file_b.txt")) as f:
        assert f.read() == "modified b"


def test_stash_files_with_message(stash_repo):
    """Stash files with a custom message."""
    workdir = stash_repo.workdir

    with open(os.path.join(workdir, "file_a.txt"), "w") as f:
        f.write("changed")

    engine = StashEngine(stash_repo)
    ref = engine.stash_files(["file_a.txt"], message="WIP: save file_a")
    assert ref == "stash@{0}"


def test_stash_files_leaves_unstashed_modified(stash_repo):
    """Verify files NOT in the stash list remain modified."""
    workdir = stash_repo.workdir

    with open(os.path.join(workdir, "file_a.txt"), "w") as f:
        f.write("changed a")
    with open(os.path.join(workdir, "file_b.txt"), "w") as f:
        f.write("changed b")

    engine = StashEngine(stash_repo)
    engine.stash_files(["file_a.txt"])

    # file_b should still have changes
    with open(os.path.join(workdir, "file_b.txt")) as f:
        content = f.read()
    assert content == "changed b"
