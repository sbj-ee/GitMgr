"""Shared test fixtures for GitMgr tests."""

from pathlib import Path

import pygit2
import pytest
from PySide6.QtCore import QSettings


@pytest.fixture(autouse=True)
def isolated_user_config(tmp_path_factory, monkeypatch):
    """Keep tests away from the developer's own GitMgr and git settings.

    Qt ignores setPath() for the native format on macOS, so use INI files
    on every platform.
    """
    config = tmp_path_factory.mktemp("config")
    previous_format = QSettings.defaultFormat()
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    for fmt in (QSettings.Format.NativeFormat, QSettings.Format.IniFormat):
        QSettings.setPath(fmt, QSettings.Scope.UserScope, str(config))
    gitconfig = config / "gitconfig"
    gitconfig.write_text(
        "[user]\n\tname = Test User\n\temail = test@example.com\n"
        "[init]\n\tdefaultBranch = main\n"
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(gitconfig))
    try:
        yield
    finally:
        QSettings.setDefaultFormat(previous_format)


@pytest.fixture
def temp_repo(tmp_path):
    """Create a temporary bare-minimum git repository with an initial commit.

    Returns the path to the repository (str).
    """
    repo_path = str(tmp_path / "test_repo")
    repo = pygit2.init_repository(repo_path)

    # Create initial commit on main branch
    sig = pygit2.Signature("Test User", "test@example.com")
    tree = repo.TreeBuilder().write()
    repo.create_commit("refs/heads/main", sig, sig, "Initial commit", tree, [])
    repo.set_head("refs/heads/main")

    return repo_path


@pytest.fixture
def temp_repo_with_files(temp_repo):
    """Temp repo with a committed file and a modified working copy.

    - hello.txt is committed with "Hello, World!"
    - hello.txt is then modified in the working directory to "Hello, GitMgr!"
    - newfile.txt is created as an untracked file

    Returns the path to the repository (str).
    """
    repo = pygit2.Repository(temp_repo)
    workdir = repo.workdir

    # Create and commit a file
    hello = Path(workdir) / "hello.txt"
    hello.write_text("Hello, World!\n")
    repo.index.add("hello.txt")
    repo.index.write()

    sig = pygit2.Signature("Test User", "test@example.com")
    tree = repo.index.write_tree()
    parent = repo.head.target
    repo.create_commit(
        "refs/heads/main", sig, sig, "Add hello.txt", tree, [parent]
    )

    # Modify the file in working directory
    hello.write_text("Hello, GitMgr!\n")

    # Create an untracked file
    (Path(workdir) / "newfile.txt").write_text("I am untracked\n")

    return temp_repo


@pytest.fixture
def temp_repo_with_branches(temp_repo_with_files):
    """Temp repo with a 'feature' branch in addition to main.

    Returns the path to the repository (str).
    """
    repo = pygit2.Repository(temp_repo_with_files)

    # Create a feature branch pointing at HEAD
    repo.branches.create("feature", repo.head.peel())

    return temp_repo_with_files
