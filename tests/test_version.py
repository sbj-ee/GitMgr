"""Version resolution and display parsing."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

import gitmgr
from gitmgr.constants import split_version

PKG_INIT = Path(gitmgr.__file__)


def test_version_is_resolved():
    assert gitmgr.__version__
    assert gitmgr.__version__ != "0.0.0"


@pytest.mark.parametrize(
    ("raw", "release", "build"),
    [
        ("2.1.0.post1.dev13+g15e98ccf5", "2.1.0", "13 commits after 2.1.0, 15e98ccf5"),
        ("2.1.0.post1.dev13+g15e98cc.d20261214", "2.1.0",
         "13 commits after 2.1.0, 15e98cc"),
        ("2.1.0.post1.dev0+g15e98cc.d20261214", "2.1.0",
         "uncommitted changes on 2.1.0, 15e98cc"),
        ("2.1.0+d20261214", "2.1.0", "uncommitted changes on 2.1.0"),
        ("2.2.0rc1.post1.dev2+gabc1234", "2.2.0rc1", "2 commits after 2.2.0rc1, abc1234"),
        ("0.0.0+unknown", "0.0.0+unknown", ""),
    ],
)
def test_split_setuptools_scm_versions(raw, release, build):
    assert split_version(raw) == (release, build)


def _run_copied_package(tmp_path: Path, *, with_build_file: str | None) -> str:
    """Import a copy of gitmgr/__init__.py from inside an unrelated repo."""
    other = tmp_path / "otherproj"
    pkg = other / "src" / "gitmgr"
    pkg.mkdir(parents=True)
    (other / "pyproject.toml").write_text('[project]\nname = "otherproj"\n')
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run(["git", "init", "-q"], cwd=other, check=True)
    subprocess.run(["git", "add", "."], cwd=other, check=True)
    subprocess.run([*git, "commit", "-qm", "init"], cwd=other, check=True)
    subprocess.run(["git", "tag", "v9.9.9"], cwd=other, check=True)
    (pkg / "__init__.py").write_text(PKG_INIT.read_text())
    if with_build_file is not None:
        (pkg / "_version.py").write_text(f"version = {with_build_file!r}\n")
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "sys.modules.pop('gitmgr', None); import gitmgr; print(gitmgr.__version__)"
    )
    out = subprocess.run(
        [sys.executable, "-I", "-c", code, str(other / "src")],
        capture_output=True, text=True, check=True, cwd=tmp_path,
    )
    return out.stdout.strip()


def test_install_inside_other_repo_ignores_that_repos_tags(tmp_path):
    version = _run_copied_package(tmp_path, with_build_file="3.4.5")
    assert version == "3.4.5"


def test_build_file_placeholder_is_skipped(tmp_path):
    # setuptools-scm's fallback "0.0.0" (no git metadata) must not win
    # over installed metadata or the unknown marker.
    version = _run_copied_package(tmp_path, with_build_file="0.0.0")
    assert version != "0.0.0"
    assert version != "9.9.9"
