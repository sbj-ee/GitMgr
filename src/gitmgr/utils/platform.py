"""Platform-specific helpers for macOS vs Linux."""

import platform
import sys


def is_macos() -> bool:
    return sys.platform == "darwin"


def is_linux() -> bool:
    return sys.platform.startswith("linux")


def platform_name() -> str:
    if is_macos():
        return "macOS"
    if is_linux():
        return "Linux"
    return platform.system()
