"""Tests for SubmoduleEngine."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.submodule_ops import SubmoduleEngine


@pytest.fixture
def repo_with_submodule(tmp_path):
    """Create a repo with a submodule via manual .gitmodules + gitlink."""
    # Create a "remote" bare repo with a commit
    remote_path = str(tmp_path / "remote_repo")
    remote = pygit2.init_repository(remote_path, bare=True)
    sig = pygit2.Signature("Test User", "test@example.com")
    builder = remote.TreeBuilder()
    blob = remote.create_blob(b"hello from submodule\n")
    builder.insert("readme.txt", blob, pygit2.GIT_FILEMODE_BLOB)
    tree = builder.write()
    sub_oid = remote.create_commit(
        "refs/heads/main", sig, sig, "Initial submodule commit",
        tree, [],
    )
    remote.set_head("refs/heads/main")

    # Create the parent repo
    parent_path = str(tmp_path / "parent_repo")
    parent = pygit2.init_repository(parent_path)
    sig = pygit2.Signature("Test User", "test@example.com")

    # Write .gitmodules file
    gitmodules_content = (
        '[submodule "libs/sub"]\n'
        f'\tpath = libs/sub\n'
        f'\turl = {remote_path}\n'
    )
    workdir = parent.workdir
    Path(workdir, ".gitmodules").write_text(gitmodules_content)

    # Add .gitmodules to index
    parent.index.add(".gitmodules")

    # Add a gitlink entry for the submodule
    # GIT_FILEMODE_COMMIT = 0o160000 (gitlink)
    gitlink_entry = pygit2.IndexEntry(
        "libs/sub", sub_oid, 0o160000,
    )
    parent.index.add(gitlink_entry)
    parent.index.write()

    # Create the initial commit
    tree = parent.index.write_tree()
    parent.create_commit(
        "refs/heads/main", sig, sig, "Add submodule",
        tree, [],
    )
    parent.set_head("refs/heads/main")

    return parent_path, remote_path


class TestListSubmodules:
    def test_list_submodules(self, repo_with_submodule):
        parent_path, _ = repo_with_submodule
        repo = pygit2.Repository(parent_path)
        engine = SubmoduleEngine(repo)

        subs = engine.list_submodules()
        assert len(subs) == 1
        assert subs[0].name == "libs/sub"
        assert subs[0].path == "libs/sub"

    def test_no_submodules(self, temp_repo):
        repo = pygit2.Repository(temp_repo)
        engine = SubmoduleEngine(repo)

        subs = engine.list_submodules()
        assert subs == []

    def test_submodule_has_url(self, repo_with_submodule):
        parent_path, remote_path = repo_with_submodule
        repo = pygit2.Repository(parent_path)
        engine = SubmoduleEngine(repo)

        subs = engine.list_submodules()
        assert remote_path in subs[0].url
