"""Tests for GPG signing support in amend_commit."""

from __future__ import annotations

import inspect

import pytest
import pygit2

from gitmgr.core.commit_ops import CommitEngine


def test_amend_commit_accepts_gpg_params():
    """amend_commit should accept gpg_sign and gpg_key_id parameters."""
    sig = inspect.signature(CommitEngine.amend_commit)
    assert "gpg_sign" in sig.parameters
    assert "gpg_key_id" in sig.parameters
    assert sig.parameters["gpg_sign"].default is False
    assert sig.parameters["gpg_key_id"].default == ""


def test_amend_commit_with_gpg_sign(tmp_path):
    """amend_commit with gpg_sign=True should call _create_signed_commit."""
    # Create a test repo with an initial commit
    repo = pygit2.init_repository(str(tmp_path), initial_head="main")
    sig = pygit2.Signature("Test", "test@test.com")
    tree = repo.index.write_tree()
    repo.create_commit("refs/heads/main", sig, sig, "initial", tree, [])

    engine = CommitEngine(repo)

    # Mock _create_signed_commit to verify it's called
    called = []
    original = engine._create_signed_commit
    def mock_signed(*args, **kwargs):
        called.append(True)
        # Fall through to creating an unsigned commit for the test
        return repo.create_commit(
            None, args[1], args[2], args[3], args[4], args[5]
        )
    engine._create_signed_commit = mock_signed

    oid = engine.amend_commit(message="amended", gpg_sign=True, gpg_key_id="ABCD1234")
    assert len(called) == 1
    assert oid  # should return a valid OID
