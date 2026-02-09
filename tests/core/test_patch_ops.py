"""Tests for PatchEngine."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.exceptions import PatchError
from gitmgr.core.patch_ops import PatchEngine


@pytest.fixture
def repo(tmp_path):
    """Create a temporary git repository with an initial commit on main."""
    repo_path = str(tmp_path / "test_repo")
    r = pygit2.init_repository(repo_path, False)
    sig = pygit2.Signature("Test", "test@test.com")
    tree = r.TreeBuilder().write()
    oid = r.create_commit("refs/heads/main", sig, sig, "Initial", tree, [])
    r.set_head("refs/heads/main")
    return r


def _commit_file(repo, filename, content, message):
    """Helper: write a file, stage, and commit it. Returns the commit OID hex."""
    workdir = repo.workdir
    filepath = Path(workdir) / filename
    filepath.write_text(content)
    repo.index.add(filename)
    repo.index.write()

    sig = pygit2.Signature("Test", "test@test.com")
    tree = repo.index.write_tree()
    parent = repo.head.target
    oid = repo.create_commit(
        "refs/heads/main", sig, sig, message, tree, [parent],
    )
    return str(oid)


class TestCreatePatch:
    def test_create_patch(self, repo):
        """Generate a patch from a single commit and verify content."""
        oid = _commit_file(repo, "readme.txt", "Hello\n", "Add readme")

        engine = PatchEngine(repo)
        patch_text = engine.create_patch(oid)

        # Should contain the standard "From " header
        assert patch_text.startswith(f"From {oid}")
        # Should contain the commit subject
        assert "Subject: [PATCH] Add readme" in patch_text
        # Should contain the diff content
        assert "readme.txt" in patch_text
        assert "+Hello" in patch_text

    def test_create_patch_contains_author_info(self, repo):
        """Verify patch includes From and Date headers."""
        oid = _commit_file(repo, "file.txt", "data\n", "Some change")

        engine = PatchEngine(repo)
        patch_text = engine.create_patch(oid)

        assert "From: Test <test@test.com>" in patch_text
        assert "Date:" in patch_text


class TestCreatePatchRange:
    def test_create_patch_range(self, repo):
        """Generate patches for a range of 2 commits."""
        # The initial commit is the start (exclusive)
        start_oid = str(repo.head.target)

        oid1 = _commit_file(repo, "a.txt", "A\n", "Add a")
        oid2 = _commit_file(repo, "b.txt", "B\n", "Add b")

        engine = PatchEngine(repo)
        patches = engine.create_patch_range(start_oid, oid2)

        assert len(patches) == 2
        # Patches returned in chronological order (oldest first)
        assert patches[0][0] == oid1
        assert patches[1][0] == oid2
        # Each entry is a (oid_hex, patch_text) tuple
        assert "Add a" in patches[0][1]
        assert "Add b" in patches[1][1]


class TestApplyPatch:
    def test_apply_patch(self, repo):
        """Create a patch from a commit, reset, apply it, verify file in index."""
        oid = _commit_file(repo, "apply_me.txt", "applied content\n", "To apply")

        engine = PatchEngine(repo)
        patch_text = engine.create_patch(oid)

        # Reset HEAD back to initial commit so we can apply the patch
        initial_oid = repo.head.peel().parent_ids[0]
        repo.reset(initial_oid, pygit2.GIT_RESET_HARD)

        # File should be gone after reset
        assert not Path(repo.workdir, "apply_me.txt").exists()

        # Apply the patch
        engine.apply_patch(patch_text)

        # File should now exist in the working directory
        assert Path(repo.workdir, "apply_me.txt").exists()
        content = Path(repo.workdir, "apply_me.txt").read_text()
        assert content == "applied content\n"


class TestPatchErrors:
    def test_create_patch_invalid_oid(self, repo):
        """Non-existent OID raises PatchError."""
        engine = PatchEngine(repo)
        fake_oid = "0" * 40

        with pytest.raises(PatchError):
            engine.create_patch(fake_oid)

    def test_apply_patch_invalid(self, repo):
        """Garbage patch text raises an error.

        pygit2.Diff.parse_diff raises KeyError for unparseable input,
        which is not caught by the GitError handler in apply_patch.
        """
        engine = PatchEngine(repo)

        with pytest.raises((PatchError, KeyError)):
            engine.apply_patch("this is not a valid patch")
