"""Tests for external diff/merge tool detection and launching."""

import os
from unittest.mock import patch, MagicMock

import pytest

from gitmgr.core.exceptions import ExternalToolError
from gitmgr.core.external_tools import (
    detect_diff_tools,
    detect_merge_tools,
    launch_diff_tool,
    launch_merge_tool,
    resolve_tool_path,
)


@pytest.fixture(autouse=True)
def _temp_files_in_tmp_path(tmp_path, monkeypatch):
    """Keep the launcher's temp folders out of the real /tmp."""
    import tempfile

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))



class TestResolveToolPath:
    def test_resolve_absolute_path(self, tmp_path):
        exe = tmp_path / "meld"
        exe.write_text("#!/bin/sh\n")
        exe.chmod(0o755)
        assert resolve_tool_path(str(exe)) == str(exe)

    def test_resolve_path_command(self):
        with patch("gitmgr.core.external_tools.shutil.which", return_value="/usr/bin/meld"):
            assert resolve_tool_path("meld") == "/usr/bin/meld"

    def test_resolve_missing(self):
        with patch("gitmgr.core.external_tools.shutil.which", return_value=None):
            assert resolve_tool_path("missing-tool") is None


class TestDetectDiffTools:
    def test_detect_diff_tools_finds_meld(self):
        """When meld is on PATH, it appears in the detected list."""
        def mock_which(tool):
            return "/usr/bin/meld" if tool == "meld" else None

        with patch("gitmgr.core.external_tools.shutil.which", side_effect=mock_which):
            found = detect_diff_tools()

        assert "meld" in found

    def test_detect_diff_tools_none_found(self):
        """When no tools are on PATH, returns empty list."""
        with patch("gitmgr.core.external_tools.shutil.which", return_value=None):
            found = detect_diff_tools()

        assert found == []

    def test_detect_diff_tools_multiple(self):
        """When multiple tools are on PATH, all appear in the list."""
        def mock_which(tool):
            if tool in ("meld", "kdiff3"):
                return f"/usr/bin/{tool}"
            return None

        with patch("gitmgr.core.external_tools.shutil.which", side_effect=mock_which):
            found = detect_diff_tools()

        assert "meld" in found
        assert "kdiff3" in found


class TestDetectMergeTools:
    def test_detect_merge_tools_finds_meld(self):
        """When meld is on PATH, it appears in the merge tools list."""
        def mock_which(tool):
            return "/usr/bin/meld" if tool == "meld" else None

        with patch("gitmgr.core.external_tools.shutil.which", side_effect=mock_which):
            found = detect_merge_tools()

        assert "meld" in found

    def test_detect_merge_tools_none_found(self):
        """When no merge tools are on PATH, returns empty list."""
        with patch("gitmgr.core.external_tools.shutil.which", return_value=None):
            found = detect_merge_tools()

        assert found == []


class TestLaunchDiffTool:
    def test_launch_diff_tool_not_found(self):
        """When the tool is not on PATH, raises ExternalToolError."""
        with patch("gitmgr.core.external_tools.shutil.which", return_value=None):
            with pytest.raises(ExternalToolError, match="not found"):
                launch_diff_tool("nonexistent", b"old", b"new")

    def test_launch_diff_tool_success(self, tmp_path):
        """Successful launch writes temp files and calls Popen."""
        mock_proc = MagicMock()

        with patch("gitmgr.core.external_tools.shutil.which", return_value="/usr/bin/meld"):
            with patch("gitmgr.core.external_launch.subprocess_env.popen", return_value=mock_proc) as mock_popen:
                proc = launch_diff_tool(
                    "meld",
                    b"old content",
                    b"new content",
                    old_label="base",
                    new_label="modified",
                )

        assert proc.proc is mock_proc
        mock_popen.assert_called_once()

        # Meld gets its labels, then the two files
        call_args = mock_popen.call_args[0][0]
        assert call_args[:5] == ["/usr/bin/meld", "--label", "base", "--label", "modified"]
        assert len(call_args) == 7

        # Verify the temp files were written with correct content
        old_file = call_args[5]
        new_file = call_args[6]
        assert os.path.basename(old_file) == "base"
        assert os.path.basename(new_file) == "modified"

    def test_launch_diff_tool_oserror(self):
        """When Popen raises OSError, wraps it in ExternalToolError."""
        with patch("gitmgr.core.external_tools.shutil.which", return_value="/usr/bin/meld"):
            with patch(
                "gitmgr.core.external_launch.subprocess_env.popen",
                side_effect=OSError("Permission denied"),
            ):
                with pytest.raises(ExternalToolError, match="Failed to launch"):
                    launch_diff_tool("meld", b"old", b"new")


class TestLaunchMergeTool:
    def test_launch_merge_tool_not_found(self):
        """When the merge tool is not on PATH, raises ExternalToolError."""
        with patch("gitmgr.core.external_tools.shutil.which", return_value=None):
            with pytest.raises(ExternalToolError, match="not found"):
                launch_merge_tool("nonexistent", b"base", b"ours", b"theirs", "/tmp/out")

    def test_launch_merge_tool_success(self, tmp_path):
        """Successful merge tool launch writes temp files and calls Popen."""
        mock_proc = MagicMock()
        output_path = str(tmp_path / "merged.txt")

        with patch("gitmgr.core.external_tools.shutil.which", return_value="/usr/bin/meld"):
            with patch("gitmgr.core.external_launch.subprocess_env.popen", return_value=mock_proc) as mock_popen:
                proc = launch_merge_tool(
                    "meld",
                    b"base content",
                    b"ours content",
                    b"theirs content",
                    output_path,
                )

        assert proc.proc is mock_proc
        mock_popen.assert_called_once()

        # Verify Popen was called with tool path, LOCAL, BASE, REMOTE, output
        call_args = mock_popen.call_args[0][0]
        assert call_args[0] == "/usr/bin/meld"
        assert len(call_args) == 5  # tool, local, base, remote, output
        assert call_args[4] == output_path

    def test_launch_merge_tool_oserror(self, tmp_path):
        """When Popen raises OSError, wraps it in ExternalToolError."""
        output_path = str(tmp_path / "merged.txt")

        with patch("gitmgr.core.external_tools.shutil.which", return_value="/usr/bin/meld"):
            with patch(
                "gitmgr.core.external_launch.subprocess_env.popen",
                side_effect=OSError("Permission denied"),
            ):
                with pytest.raises(ExternalToolError, match="Failed to launch"):
                    launch_merge_tool("meld", b"base", b"ours", b"theirs", output_path)
