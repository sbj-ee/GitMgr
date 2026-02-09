"""Tests for GitFlowEngine."""

from pathlib import Path

import pygit2
import pytest

from gitmgr.core.exceptions import GitFlowError
from gitmgr.core.gitflow_ops import GitFlowEngine


@pytest.fixture
def flow_repo(tmp_path):
    """Create a repo with main branch and a commit for Git Flow testing."""
    repo_path = str(tmp_path / "flow_repo")
    repo = pygit2.init_repository(repo_path)

    sig = pygit2.Signature("Test User", "test@example.com")
    hello = Path(repo.workdir) / "hello.txt"
    hello.write_text("Hello\n")
    repo.index.add("hello.txt")
    repo.index.write()
    tree = repo.index.write_tree()
    repo.create_commit("refs/heads/main", sig, sig, "Initial commit", tree, [])
    repo.set_head("refs/heads/main")
    repo.checkout_head(strategy=pygit2.GIT_CHECKOUT_FORCE)

    return repo_path


class TestInitialize:
    def test_initialize_creates_develop(self, flow_repo):
        repo = pygit2.Repository(flow_repo)
        engine = GitFlowEngine(repo)

        engine.initialize(main="main", develop="develop")

        assert engine.is_initialized()
        assert "develop" in repo.branches.local

    def test_initialize_writes_config(self, flow_repo):
        repo = pygit2.Repository(flow_repo)
        engine = GitFlowEngine(repo)

        engine.initialize(main="main", develop="develop")

        config = engine.get_config()
        assert config["branch.master"] == "main"
        assert config["branch.develop"] == "develop"
        assert config["prefix.feature"] == "feature/"

    def test_not_initialized_by_default(self, flow_repo):
        repo = pygit2.Repository(flow_repo)
        engine = GitFlowEngine(repo)

        assert not engine.is_initialized()


class TestFeature:
    def test_start_feature(self, flow_repo):
        repo = pygit2.Repository(flow_repo)
        engine = GitFlowEngine(repo)
        engine.initialize()

        branch = engine.start_feature("login")

        assert branch == "feature/login"
        assert "feature/login" in repo.branches.local
        assert repo.head.shorthand == "feature/login"

    def test_finish_feature_merges_to_develop(self, flow_repo):
        repo = pygit2.Repository(flow_repo)
        engine = GitFlowEngine(repo)
        engine.initialize()
        engine.start_feature("login")

        # Add a commit on the feature branch
        sig = pygit2.Signature("Test User", "test@example.com")
        login = Path(repo.workdir) / "login.py"
        login.write_text("# login\n")
        repo.index.add("login.py")
        repo.index.write()
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/feature/login", sig, sig,
            "Add login", tree, [parent],
        )

        result = engine.finish_feature("login")

        assert result["result"] in ("fast_forward", "merged")
        assert "feature/login" not in repo.branches.local
        assert repo.head.shorthand == "develop"

    def test_start_feature_without_init_raises(self, flow_repo):
        repo = pygit2.Repository(flow_repo)
        engine = GitFlowEngine(repo)

        with pytest.raises(GitFlowError, match="not initialized"):
            engine.start_feature("test")


class TestRelease:
    def test_start_release(self, flow_repo):
        repo = pygit2.Repository(flow_repo)
        engine = GitFlowEngine(repo)
        engine.initialize()

        branch = engine.start_release("1.0")

        assert branch == "release/1.0"
        assert "release/1.0" in repo.branches.local

    def test_finish_release_tags_and_merges(self, flow_repo):
        repo = pygit2.Repository(flow_repo)
        engine = GitFlowEngine(repo)
        engine.initialize()
        engine.start_release("1.0")

        # Add a commit on the release branch
        sig = pygit2.Signature("Test User", "test@example.com")
        notes = Path(repo.workdir) / "RELEASE.md"
        notes.write_text("# Release 1.0\n")
        repo.index.add("RELEASE.md")
        repo.index.write()
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/release/1.0", sig, sig,
            "Release notes", tree, [parent],
        )

        result = engine.finish_release("1.0")

        assert result["tag"] == "v1.0"
        assert "release/1.0" not in repo.branches.local
        # Tag should exist
        assert "refs/tags/v1.0" in [r for r in repo.references]


class TestHotfix:
    def test_start_hotfix(self, flow_repo):
        repo = pygit2.Repository(flow_repo)
        engine = GitFlowEngine(repo)
        engine.initialize()

        branch = engine.start_hotfix("fix-crash")

        assert branch == "hotfix/fix-crash"
        assert "hotfix/fix-crash" in repo.branches.local

    def test_finish_hotfix_tags_and_merges(self, flow_repo):
        repo = pygit2.Repository(flow_repo)
        engine = GitFlowEngine(repo)
        engine.initialize()
        engine.start_hotfix("fix-crash")

        # Add a commit on the hotfix branch
        sig = pygit2.Signature("Test User", "test@example.com")
        fix = Path(repo.workdir) / "fix.py"
        fix.write_text("# fix\n")
        repo.index.add("fix.py")
        repo.index.write()
        tree = repo.index.write_tree()
        parent = repo.head.target
        repo.create_commit(
            "refs/heads/hotfix/fix-crash", sig, sig,
            "Fix crash", tree, [parent],
        )

        result = engine.finish_hotfix("fix-crash")

        assert result["tag"] == "fix-crash"
        assert "hotfix/fix-crash" not in repo.branches.local
        assert "refs/tags/fix-crash" in [r for r in repo.references]
