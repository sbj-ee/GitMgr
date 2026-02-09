"""GitMgr - A cross-platform Git repository manager."""

import subprocess


def _get_version() -> str:
    """Get version from git tags, falling back to a hardcoded default."""
    try:
        result = subprocess.run(
            ["git", "describe", "--tags", "--always"],
            capture_output=True, text=True, timeout=5,
            cwd=__path__[0] if __path__ else None,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip().lstrip("v")
    except Exception:
        pass
    return "1.0.0"


__version__ = _get_version()
