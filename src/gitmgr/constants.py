"""Application-wide constants."""

import re

from gitmgr import __version__


def split_version(version: str) -> tuple[str, str]:
    """Split a ``git describe`` string into (release, build details).

    "2.1.0-10-g5d24f03" -> ("2.1.0", "10 commits after 2.1.0, 5d24f03")
    "2.1.0"             -> ("2.1.0", "")
    "5d24f03"           -> ("5d24f03", "") (no tags: bare hash)
    """
    m = re.fullmatch(r"(?P<rel>.+)-(?P<n>\d+)-g(?P<sha>[0-9a-f]+)", version)
    if not m:
        return version, ""
    rel, n, sha = m.group("rel"), int(m.group("n")), m.group("sha")
    noun = "commit" if n == 1 else "commits"
    return rel, f"{n} {noun} after {rel}, {sha}"


APP_NAME = "GitMgr"
APP_VERSION = __version__  # full, e.g. "2.1.0-10-g5d24f03"
APP_RELEASE, APP_BUILD = split_version(__version__)
APP_DISPLAY_NAME = f"GitMgr {APP_RELEASE}"
ORG_NAME = "GitMgr"

# UI defaults
SIDEBAR_MIN_WIDTH = 160
SIDEBAR_DEFAULT_WIDTH = 190
CENTER_PANEL_MIN_WIDTH = 260
RIGHT_PANEL_MIN_WIDTH = 260
RIGHT_PANEL_DEFAULT_WIDTH = 320
COMMIT_PANEL_MAX_HEIGHT = 132
UI_FONT_SIZE = 10
UI_PANEL_MARGIN = 2
UI_PANEL_SPACING = 3
SPLITTER_HANDLE_WIDTH = 3

# Threading
STATUS_DEBOUNCE_MS = 300
COMMIT_BATCH_SIZE = 500
MAX_WORKER_THREADS = 4

# File watching
WATCH_POLL_INTERVAL_MS = 5000

# Recent repos
MAX_RECENT_REPOS = 20
