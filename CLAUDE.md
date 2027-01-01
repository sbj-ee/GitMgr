# CLAUDE.md

This file provides guidance to Claude Code when working with this repository.

## Project Overview

GitMgr is a cross-platform (macOS + Linux) Git repository manager desktop application
built with PySide6 (Qt6) and pygit2 (libgit2). It provides a visual interface for Git
operations inspired by Git Tower.

## Architecture

Strict three-layer separation:

- `src/gitmgr/core/` -- Git operations layer (pure Python + pygit2, NO Qt imports)
- `src/gitmgr/models/` -- Qt Model/View data models
- `src/gitmgr/views/` -- Qt widgets and UI components
- `src/gitmgr/workers/` -- QRunnable background workers for async git operations
- `src/gitmgr/delegates/` -- Custom QStyledItemDelegate classes for rendering
- `src/gitmgr/syntax/` -- QSyntaxHighlighter subclasses
- `src/gitmgr/resources/` -- Icons, themes, Qt resource files
- `src/gitmgr/utils/` -- Settings, shortcuts, platform helpers

## Key Rules

1. `core/` NEVER imports from PySide6. It returns plain dataclasses.
2. `models/` and `views/` NEVER call pygit2 directly.
3. All Git operations that may take >50ms run on background threads via workers/.
4. Communication between layers uses Qt signals/slots.
5. Use loguru for logging (not stdlib logging).

## Commands

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m gitmgr              # Run the application
QT_QPA_PLATFORM=offscreen pytest  # Run all tests (GUI tests offscreen)
pytest tests/core/ -v          # Run core layer tests only
pytest tests/models/ -v        # Run model tests only
```

## Never lose the user's work

- Don't use `GIT_CHECKOUT_FORCE` or `GIT_CHECKOUT_REMOVE_UNTRACKED` to move
  HEAD; use `move_head()` / `reset_merge()` from `core/git_cli.py`.
- Don't write tracked files with `open()`/`write_bytes()`: it follows symlinks
  and skips LFS filters. Use git, or `write_worktree_file()`.

## Testing

- Core tests use real temporary git repos (via `pygit2.init_repository` in fixtures)
- Model tests use pytest-qt's `qtmodeltester`
- View tests use pytest-qt's `qtbot`
- Remote operation tests mock pygit2's RemoteCallbacks
- Pull request tests mock `subprocess.run` (never call real `gh`)

## Data Flow

```
FileSystemWatcher -> debounce (300ms) -> StatusWorker (background) ->
  GitRepository.get_status() -> FileStatusModel.refresh() -> WorkingCopyView repaint
```

## Core Modules

| Module | Purpose |
|--------|---------|
| `core/repository.py` | GitRepository wrapper -- status, refs |
| `core/git_cli.py` | Runs `git` where libgit2 is unsafe: filters, hooks, moving HEAD |
| `core/staging.py` | File, hunk, and line-level stage/unstage |
| `core/diff_engine.py` | Diff computation (workdir, staged, commit, between) |
| `core/commit_ops.py` | Commit, amend, cherry-pick |
| `core/branch_ops.py` | Branch CRUD, checkout |
| `core/log_walker.py` | Commit history traversal |
| `core/graph_builder.py` | DAG lane graph computation |
| `core/merge_ops.py` | Merge + 3-way conflict resolution |
| `core/tag_ops.py` | Lightweight/annotated tags |
| `core/stash_ops.py` | Stash save/apply/pop/drop |
| `core/blame_engine.py` | Git blame annotations |
| `core/reflog_ops.py` | Reflog traversal + undo (reset) |
| `core/rebase_ops.py` | Interactive rebase (pick/squash/fixup/drop) |
| `core/remote_ops.py` | Fetch, push, pull with callbacks |
| `core/gitflow_ops.py` | Git Flow init/start/finish for feature/release/hotfix |
| `core/submodule_ops.py` | Submodule list/update |
| `core/pullrequest_ops.py` | GitHub PR integration via `gh` CLI |
| `core/credentials.py` | SSH key discovery, credential callbacks, preferred key |
| `core/datatypes.py` | Shared dataclasses (CommitInfo, DiffFileInfo, SSHKeyInfo, etc.) |
| `core/exceptions.py` | Custom exceptions |
| `core/update.py` | Updater: versions, release JSON, SHA256SUMS, check policy |
| `core/minisign.py` | Minisign signature verification (PyNaCl/libsodium) |
| `core/update_fetch.py` | Latest release + signed downloads via `gh api` or HTTPS |
| `core/update_install.py` | Replace the Linux bundle in place |

## View Modules

| Module | Purpose |
|--------|---------|
| `views/main_window.py` | Main application window, tab management, menus |
| `views/sidebar.py` | Workspace tree (WC, History, PRs) + refs tree |
| `views/working_copy_view.py` | File status list with staging controls |
| `views/history_view.py` | Commit log table with DAG graph |
| `views/diff_viewer.py` | Unified/split diff with hunk/line controls |
| `views/commit_panel.py` | Commit message editor + amend/quick commit |
| `views/commit_detail.py` | Commit info panel (SHA, author, files, stats) |
| `views/conflict_view.py` | 3-way merge conflict resolution |
| `views/blame_view.py` | Blame annotations |
| `views/reflog_view.py` | Reflog viewer with undo actions |
| `views/rebase_view.py` | Interactive rebase editor |
| `views/branch_comparison_view.py` | Ahead/behind commit comparison |
| `views/pullrequest_view.py` | PR list with filter/create/refresh |
| `views/create_pr_dialog.py` | Create PR dialog |
| `views/image_diff_view.py` | Side-by-side image comparison |
| `views/search_dialog.py` | Commit search by message/author/SHA |
| `views/command_palette.py` | Command palette (Ctrl+Shift+P) |
| `views/welcome_view.py` | Welcome screen with recent repos |
| `views/preferences_dialog.py` | Preferences (General/Accounts/SSH Keys tabs) |
| `views/credentials_dialog.py` | HTTPS credential management |
| `views/credential_prompt.py` | Auth failure credential prompt |
| `views/statusbar_progress.py` | Non-modal status bar progress |
| `views/update_manager.py` | Help ▸ Check for Updates: check, dialog, install, restart |
| `views/update_dialog.py` | "GitMgr X.Y.Z is available" dialog |

## Center Stack Pages

The main window uses a `QStackedWidget` with indexed pages:

| Index | Widget | Purpose |
|-------|--------|---------|
| 0 | WorkingCopyView | Working copy / staging |
| 1 | HistoryView | Commit history |
| 2 | ConflictView | Merge conflict resolution |
| 3 | ReflogView | Reflog viewer |
| 4 | RebaseView | Interactive rebase |
| 5 | WelcomeView | Welcome screen |
| 6 | BranchComparisonView | Branch comparison |
| 7 | PullRequestListView | Pull requests |

## Key Patterns

### Worker Pattern
Background operations use `BaseWorker(QRunnable)` with a `WorkerSignals` object:
- `signals.finished(object)` -- result dict
- `signals.error(str, str)` -- message + traceback
- `signals.progress(int, int)` -- current/total
- `signals.message(str)` -- status text

### Credential Flow
`make_credentials_callback(preferred_ssh_key=...)` returns a callback for pygit2.
Resolution order: preferred key -> SSH agent -> default key discovery -> HTTPS credentials.
Per-host SSH key overrides stored in QSettings under `ssh/host_keys/{host}`.

### Tab State Management
Repository tabs store/restore state dicts with center page index, right panel index,
commit draft text. Tab switching uses `_switching_tabs` guard flag to prevent
`currentChanged` re-entrance during `removeTab()`/`addTab()`.

### Auto-stash
Tracks stashes by OID (not index) in QSettings since indices shift when stashes
are created/dropped.
