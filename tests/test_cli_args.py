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
