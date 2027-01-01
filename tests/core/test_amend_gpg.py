"""Tests for GPG signing of new and amended commits."""

from __future__ import annotations

import pygit2
import pytest

from gitmgr.core.commit_ops import CommitEngine
from gitmgr.core.exceptions import CommitError

FAKE_GPG = """#!/bin/sh
echo "$@" >> "{log}"
cat > /dev/null
echo "[GNUPG:] SIG_CREATED D 1 8 00 1 X" >&2
echo "-----BEGIN PGP SIGNATURE-----"
echo "fake"
echo "-----END PGP SIGNATURE-----"
"""


@pytest.fixture
def signing_repo(tmp_path):
    """A repo whose gpg.program is a stub that logs its arguments."""
    repo = pygit2.init_repository(str(tmp_path / "repo"), initial_head="main")
    repo.config["user.name"] = "Test"
    repo.config["user.email"] = "test@example.com"
    log = tmp_path / "gpg.log"
    gpg = tmp_path / "gpg"
    gpg.write_text(FAKE_GPG.format(log=log))
    gpg.chmod(0o755)
    repo.config["gpg.program"] = str(gpg)
    repo.config["gpg.format"] = "openpgp"
    CommitEngine(repo).create_commit("initial")
    assert not log.exists()
    return repo, log


def test_create_signed_commit(signing_repo):
    repo, log = signing_repo
    oid = CommitEngine(repo).create_commit("signed", gpg_sign=True, gpg_key_id="ABCD1234")
    assert repo[oid].gpg_signature[0] is not None
    assert str(repo.head.target) == oid
    assert "ABCD1234" in log.read_text()


def test_amend_signed_commit(signing_repo):
    repo, log = signing_repo
    oid = CommitEngine(repo).amend_commit("amended", gpg_sign=True, gpg_key_id="ABCD1234")
    assert repo[oid].gpg_signature[0] is not None
    assert repo[oid].message == "amended"
    assert "ABCD1234" in log.read_text()


def test_app_setting_overrides_commit_gpgsign(signing_repo):
    repo, log = signing_repo
    repo.config["commit.gpgsign"] = True
    CommitEngine(repo).create_commit("unsigned", gpg_sign=False)
    assert not log.exists()


def test_signing_failure_commits_nothing(signing_repo):
    repo, _ = signing_repo
    repo.config["gpg.program"] = "false"
    before = repo.head.target
    with pytest.raises(CommitError, match="Nothing was committed"):
        CommitEngine(repo).create_commit("signed", gpg_sign=True)
    assert repo.head.target == before
