"""Tests for TP17 CLI argument parsing."""

from __future__ import annotations

import argparse


def test_argparse_accepts_repo_path():
    """Argparse should accept an optional positional repo path."""
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", nargs="?", default=None)
    args = parser.parse_args(["/path/to/repo"])
    assert args.repo == "/path/to/repo"


def test_argparse_no_args():
    """Argparse should return None when no repo path given."""
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", nargs="?", default=None)
    args = parser.parse_args([])
    assert args.repo is None


def test_configure_app_identity_sets_desktop_file_name(qapp):
    from gitmgr.app import configure_app_identity
    from gitmgr.constants import DESKTOP_FILE_ID

    old = (qapp.applicationName(), qapp.organizationName(), qapp.desktopFileName())
    try:
        configure_app_identity(qapp)
        assert qapp.desktopFileName() == DESKTOP_FILE_ID == "gitmgr"
        assert qapp.applicationName() == "GitMgr"
    finally:
        qapp.setApplicationName(old[0])
        qapp.setOrganizationName(old[1])
        qapp.setDesktopFileName(old[2])


def test_desktop_entry_matches_app_id():
    from pathlib import Path

    from gitmgr.constants import DESKTOP_FILE_ID

    root = Path(__file__).resolve().parent.parent
    entry = root / "packaging" / "linux" / f"{DESKTOP_FILE_ID}.desktop"
    text = entry.read_text()
    assert "Icon=gitmgr" in text


def test_version_flag_prints_version():
    import subprocess
    import sys

    import gitmgr

    out = subprocess.run(
        [sys.executable, "-m", "gitmgr", "--version"],
        capture_output=True, text=True, timeout=60,
    )
    assert out.returncode == 0
    assert gitmgr.__version__ in out.stdout
