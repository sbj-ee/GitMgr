"""Application-wide constants."""

import re

from gitmgr import __version__


_DESCRIBE_RE = re.compile(r"(?P<rel>.+)-(?P<n>\d+)-g(?P<sha>[0-9a-f]+)")
# setuptools-scm "no-guess-dev": 2.1.0.post1.dev13+gabc1234[.d20261214]
_PEP440_DEV_RE = re.compile(
    r"(?P<rel>.+?)\.post\d+\.dev(?P<n>\d+)\+g(?P<sha>[0-9a-f]+)(?:\.d\d{8})?"
)
# Exact tag with local changes: 2.1.0+d20261214
_PEP440_DIRTY_RE = re.compile(r"(?P<rel>[^+]+)\+d\d{8}")


def split_version(version: str) -> tuple[str, str]:
    """Split a version string into (release, build details).

    Accepts ``git describe`` output (from a checkout) and setuptools-scm
    versions (from an installed or bundled build):

    "2.1.0-10-g5d24f03"           -> ("2.1.0", "10 commits after 2.1.0, 5d24f03")
    "2.1.0.post1.dev10+g5d24f03"  -> ("2.1.0", "10 commits after 2.1.0, 5d24f03")
    "2.1.0"                       -> ("2.1.0", "")
    "5d24f03" (no tags)           -> ("5d24f03", "")
    """
    m = _DESCRIBE_RE.fullmatch(version) or _PEP440_DEV_RE.fullmatch(version)
    if m:
        rel, n, sha = m.group("rel"), int(m.group("n")), m.group("sha")
        if n == 0:
            return rel, f"uncommitted changes on {rel}, {sha}"
        noun = "commit" if n == 1 else "commits"
        return rel, f"{n} {noun} after {rel}, {sha}"
    m = _PEP440_DIRTY_RE.fullmatch(version)
    if m:
        return m.group("rel"), f"uncommitted changes on {m.group('rel')}"
    return version, ""


APP_NAME = "GitMgr"
# Must match the installed desktop entry (packaging/linux/gitmgr.desktop).
# Wayland compositors use it as the app ID to find the window's icon.
DESKTOP_FILE_ID = "gitmgr"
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
# History: show "Loading changes…" only if a commit's diff takes longer than
# this, so quick loads swap the panel in one step instead of blanking it.
COMMIT_LOADING_DELAY_MS = 150
# History: how many recently viewed commit diffs to keep in memory.
COMMIT_DIFF_CACHE_SIZE = 32
MAX_WORKER_THREADS = 4

# File watching
WATCH_POLL_INTERVAL_MS = 5000

# Recent repos
MAX_RECENT_REPOS = 20
