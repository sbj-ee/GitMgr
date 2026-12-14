"""Launch GUI helper programs and notice when they fail straight away.

External diff/merge tools, editors and terminals are started without
waiting, so a tool that dies immediately (wrong library path, missing
dependency, bad arguments) used to fail silently. These helpers capture the
child's stderr to a temp file and let the UI check, a moment later, whether
the process already exited with an error.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass

from gitmgr.core import subprocess_env

# How long after launch the UI checks for an early failure.
EARLY_CHECK_MS = 1500
_TAIL_LINES = 12
_TAIL_CHARS = 1500


@dataclass
class LaunchedTool:
    """A started external program plus the file holding its stderr."""

    proc: subprocess.Popen
    stderr_path: str
    label: str

    def read_stderr_tail(self) -> str:
        try:
            with open(self.stderr_path, "rb") as f:
                data = f.read()
        except OSError:
            return ""
        text = data.decode("utf-8", "replace").strip()
        lines = [ln for ln in text.splitlines() if ln.strip()]
        tail = "\n".join(lines[-_TAIL_LINES:])
        return tail[-_TAIL_CHARS:]

    def cleanup(self) -> None:
        try:
            os.unlink(self.stderr_path)
        except OSError:
            pass


def launch(cmd: list[str], label: str, **kwargs) -> LaunchedTool:
    """Start *cmd* detached, with a cleaned environment and captured stderr.

    Raises:
        OSError: If the program cannot be started at all.
    """
    fd, path = tempfile.mkstemp(prefix="gitmgr-tool-", suffix=".stderr")
    try:
        with os.fdopen(fd, "wb") as err:
            kwargs.setdefault("stdin", subprocess.DEVNULL)
            kwargs.setdefault("stdout", subprocess.DEVNULL)
            proc = subprocess_env.popen(cmd, stderr=err, **kwargs)
    except OSError:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise
    return LaunchedTool(proc, path, label)


def early_failure(tool: LaunchedTool) -> str | None:
    """Describe why *tool* failed, or None if it is running or exited 0.

    Does not wait: it only looks at whether the process has already ended,
    so it is safe to call from the UI thread.
    """
    rc = tool.proc.poll()
    if rc is None or rc == 0:
        return None
    if rc < 0:
        msg = f"{tool.label} was terminated by signal {-rc}."
    else:
        msg = f"{tool.label} exited with code {rc}."
    tail = tool.read_stderr_tail()
    if tail:
        msg += "\n\n" + tail
    return msg
