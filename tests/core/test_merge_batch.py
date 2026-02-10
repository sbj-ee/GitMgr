"""Tests for batch conflict resolution (resolve_all_ours / resolve_all_theirs)."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.merge_ops import MergeEngine


@pytest.fixture
def conflict_repo(temp_repo_with_files):
    """Create a repo with merge conflicts in multiple files."""
    repo = pygit2.Repository(temp_repo_with_files)
    workdir = Path(repo.workdir)

    # Clean working dir
    (workdir / "hello.txt").write_text("Hello, World!\n")
    (workdir / "newfile.txt").unlink()

    # Create two files on main
    for name in ["a.txt", "b.txt", "c.txt"]:
        (workdir / name).write_text(f"main content for {name}\n")
        repo.index.add(name)
    repo.index.add("hello.txt")
    repo.index.write()
    sig = pygit2.Signature("Test", "test@test.com")
    tree = repo.index.write_tree()
    parent = repo.head.target
    main_commit = repo.create_commit(
        "refs/heads/main", sig, sig, "Add files on main", tree, [parent]
    )

    # Create feature branch from parent of the main_commit
    repo.branches.create("conflict-branch", repo.get(parent))
    repo.checkout(repo.branches["conflict-branch"])

    # Create conflicting content on the branch
    for name in ["a.txt", "b.txt", "c.txt"]:
        (workdir / name).write_text(f"branch content for {name}\n")
        repo.index.add(name)
    repo.index.write()
    tree = repo.index.write_tree()
    branch_head = repo.head.target
    repo.create_commit(
        "refs/heads/conflict-branch", sig, sig, "Add files on branch", tree, [branch_head]
    )

    # Switch back to main and attempt merge
    repo.checkout(repo.branches["main"])
    engine = MergeEngine(repo)
    try:
        engine.merge_branch("conflict-branch")
    except Exception:
        pass  # Expected to have conflicts

    return temp_repo_with_files


def test_resolve_all_ours(conflict_repo):
    """resolve_all_ours should resolve all conflicts using ours version."""
    repo = pygit2.Repository(conflict_repo)
    engine = MergeEngine(repo)
    conflicts = engine.get_conflicts()
    paths = [c["path"] for c in conflicts]
    assert len(paths) >= 1  # At least some conflicts

    engine.resolve_all_ours(paths)
    remaining = engine.get_conflicts()
    assert len(remaining) == 0


def test_resolve_all_theirs(conflict_repo):
    """resolve_all_theirs should resolve all conflicts using theirs version."""
    repo = pygit2.Repository(conflict_repo)
    engine = MergeEngine(repo)
    conflicts = engine.get_conflicts()
    paths = [c["path"] for c in conflicts]
    assert len(paths) >= 1

    engine.resolve_all_theirs(paths)
    remaining = engine.get_conflicts()
    assert len(remaining) == 0
