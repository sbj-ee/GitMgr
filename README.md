# GitMgr

A cross-platform Git repository manager for macOS and Linux, inspired by [Git Tower](https://www.git-tower.com/). Built with PySide6 (Qt6) and pygit2 (libgit2 bindings).

## Features

### Core Git Operations
- **Repository management** -- open, clone, and manage multiple repos via tabs
- **Staging** -- file, hunk, and line-level staging/unstaging with checkboxes
- **Commit** -- create, amend, quick commit (Ctrl+Enter)
- **Branching** -- create, checkout, delete, merge with conflict resolution
- **Tags** -- lightweight and annotated tag creation/deletion
- **Stash** -- save, apply, pop, drop, preview; quick stash pop via double-click
- **Remotes** -- fetch, push, pull with progress; pull with rebase support
- **Cherry-pick** -- pick commits from history context menu
- **Interactive rebase** -- pick, squash, fixup, drop, reorder commits
- **Git Flow** -- initialize, start/finish feature, release, and hotfix branches

### Visual Tools
- **Commit graph** -- DAG lane visualization in history view
- **Diff viewer** -- unified and side-by-side modes, word-level highlighting, syntax highlighting (Pygments)
- **Blame view** -- per-line author/date annotation
- **File history** -- commit log filtered to a single file
- **Image diff** -- side-by-side comparison for image files
- **Branch comparison** -- ahead/behind commit view between branches
- **Commit search** -- search by message, author, or SHA

### UI & Workflow
- **Sidebar** -- workspace tree (Working Copy, History, Pull Requests) + branches, tags, remotes, stashes, submodules
- **Repository tabs** -- work on multiple repos simultaneously (Ctrl+Tab, Ctrl+W)
- **Command palette** -- quick access to all commands (Ctrl+Shift+P)
- **Keyboard shortcuts** -- customizable shortcuts manager
- **Dark/light themes** -- toggle with QSS theming
- **Welcome screen** -- recent repositories and quick actions
- **File tree view** -- hierarchical file display with drag-and-drop staging
- **Non-modal progress** -- status bar progress for background operations

### Integrations
- **Pull requests** -- list, create, and filter PRs via GitHub CLI (`gh`)
- **SSH key management** -- discover keys, per-host key overrides, key generation
- **Preferences dialog** -- unified settings (General, Accounts, SSH Keys tabs)
- **Credential management** -- HTTPS PATs, SSH keys, `git credential` helper integration
- **Auto-fetch** -- configurable background fetch interval
- **Auto-stash** -- automatically stash/restore on branch switch
- **Reflog** -- view and undo operations via reflog
- **Submodules** -- list and update submodules from sidebar

## Requirements

- Python 3.11+
- macOS or Linux
- `gh` CLI (optional, for pull request integration)

## Installation

```bash
git clone <repo-url>
cd GitMgr
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Usage

```bash
# Run the application
python -m gitmgr

# Or use the installed entry point
gitmgr
```

## Development

```bash
# Run all tests (229 tests)
pytest

# Run core layer tests
pytest tests/core/ -v

# Run model/view tests
pytest tests/models/ -v
pytest tests/views/ -v

# Run a single test
pytest tests/core/test_staging.py::TestStaging::test_stage_file -v
```

## Architecture

Strict three-layer separation:

```
src/gitmgr/
├── core/          # Git operations (pure Python + pygit2, NO Qt imports)
│   ├── repository.py      # GitRepository wrapper
│   ├── staging.py          # Stage/unstage operations
│   ├── diff_engine.py      # Diff computation
│   ├── commit_ops.py       # Commit, amend, cherry-pick
│   ├── branch_ops.py       # Branch CRUD + checkout
│   ├── log_walker.py       # Commit history traversal
│   ├── graph_builder.py    # DAG graph computation
│   ├── merge_ops.py        # Merge + conflict resolution
│   ├── tag_ops.py          # Tag operations
│   ├── stash_ops.py        # Stash operations
│   ├── blame_engine.py     # Git blame
│   ├── reflog_ops.py       # Reflog + undo
│   ├── rebase_ops.py       # Interactive rebase
│   ├── remote_ops.py       # Fetch, push, pull
│   ├── gitflow_ops.py      # Git Flow workflows
│   ├── submodule_ops.py    # Submodule operations
│   ├── pullrequest_ops.py  # GitHub PR integration (gh CLI)
│   ├── credentials.py      # SSH key discovery + credential callbacks
│   ├── datatypes.py        # Shared dataclasses
│   └── exceptions.py       # Custom exceptions
├── models/        # Qt Model/View data models
│   ├── file_status_model.py
│   └── commit_log_model.py
├── views/         # Qt widgets and UI
│   ├── main_window.py
│   ├── sidebar.py
│   ├── working_copy_view.py
│   ├── history_view.py
│   ├── diff_viewer.py
│   ├── commit_panel.py
│   ├── commit_detail.py
│   ├── conflict_view.py
│   ├── blame_view.py
│   ├── reflog_view.py
│   ├── rebase_view.py
│   ├── branch_comparison_view.py
│   ├── pullrequest_view.py
│   ├── create_pr_dialog.py
│   ├── image_diff_view.py
│   ├── search_dialog.py
│   ├── command_palette.py
│   ├── welcome_view.py
│   ├── preferences_dialog.py
│   ├── credentials_dialog.py
│   ├── credential_prompt.py
│   ├── progress_dialog.py
│   └── statusbar_progress.py
├── workers/       # Background thread workers
│   ├── base_worker.py
│   ├── status_worker.py
│   ├── diff_worker.py
│   ├── log_worker.py
│   ├── fetch_worker.py
│   ├── push_worker.py
│   ├── pull_worker.py
│   └── pr_worker.py
├── delegates/     # Custom item delegates
│   ├── graph_delegate.py
│   └── sidebar_delegate.py
├── syntax/        # Syntax highlighting
│   ├── code_highlighter.py
│   └── diff_highlighter.py
├── utils/         # Settings, shortcuts, platform helpers
│   ├── settings.py
│   ├── shortcuts.py
│   ├── theme.py
│   └── platform.py
├── resources/     # Icons, themes, Qt resources
├── constants.py
├── app.py         # Application entry point
└── __main__.py
```

### Key Rules

1. `core/` NEVER imports from PySide6 -- returns plain dataclasses
2. `models/` and `views/` NEVER call pygit2 directly
3. Git operations >50ms run on background threads via `workers/`
4. Layer communication uses Qt signals/slots
5. Logging via loguru (not stdlib logging)

### Data Flow

```
FileSystemWatcher -> debounce (300ms) -> StatusWorker (background) ->
  GitRepository.get_status() -> FileStatusModel.refresh() -> WorkingCopyView repaint
```

## Dependencies

| Package | Purpose |
|---------|---------|
| PySide6 | Qt6 GUI framework |
| pygit2 | libgit2 Python bindings |
| loguru | Structured logging |
| platformdirs | Cross-platform config directories |
| Pygments | Syntax highlighting in diffs |

## License

MIT
