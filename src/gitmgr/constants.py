"""Application-wide constants."""

from gitmgr import __version__

APP_NAME = "GitMgr"
APP_DISPLAY_NAME = f"GitMgr v{__version__}"
ORG_NAME = "GitMgr"

# UI defaults
SIDEBAR_MIN_WIDTH = 180
SIDEBAR_DEFAULT_WIDTH = 220
CENTER_PANEL_MIN_WIDTH = 300
RIGHT_PANEL_MIN_WIDTH = 300

# Threading
STATUS_DEBOUNCE_MS = 300
COMMIT_BATCH_SIZE = 500
MAX_WORKER_THREADS = 4

# File watching
WATCH_POLL_INTERVAL_MS = 5000

# Recent repos
MAX_RECENT_REPOS = 20
