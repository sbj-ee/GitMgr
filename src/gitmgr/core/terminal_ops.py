"""Terminal launcher operations."""

from __future__ import annotations

import platform
import shutil
import subprocess

from loguru import logger


def open_terminal(path: str) -> None:
    """Open a terminal emulator at the given directory.

    Args:
        path: Directory to open terminal in.

    Raises:
        OSError: If no suitable terminal found or launch fails.
    """
    system = platform.system()

    if system == "Darwin":
        # macOS — use open -a Terminal
        subprocess.Popen(["open", "-a", "Terminal", path])
        logger.info("Opened Terminal at {}", path)
        return

    if system == "Linux":
        # Try common Linux terminal emulators
        terminals = [
            ("gnome-terminal", ["gnome-terminal", f"--working-directory={path}"]),
            ("konsole", ["konsole", f"--workdir={path}"]),
            ("xfce4-terminal", ["xfce4-terminal", f"--working-directory={path}"]),
            ("xterm", ["xterm", "-e", f"cd '{path}' && $SHELL"]),
        ]
        for name, cmd in terminals:
            if shutil.which(cmd[0]):
                subprocess.Popen(cmd)
                logger.info("Opened {} at {}", name, path)
                return
        raise OSError("No supported terminal emulator found")

    raise OSError(f"Unsupported platform: {system}")
