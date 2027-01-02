# GitMgr

A cross-platform Git repository manager for macOS and Linux, inspired by [Git Tower](https://www.git-tower.com/). Built with PySide6 (Qt6) and pygit2 (libgit2 bindings).

![GitMgr main window: commit history with branch graph, sidebar, and a selected commit's details and diff](docs/screenshots/main-window.png)

## Features

### Core Git Operations
- **Repository management** -- open, clone, and manage multiple repos via tabs
- **Staging** -- file, hunk, and line-level staging/unstaging with checkboxes
- **Commit** -- create, amend, quick commit (Ctrl+Enter), GPG signing
- **Branching** -- create, checkout, delete, merge with conflict resolution
- **Tags** -- lightweight and annotated tag creation/deletion
- **Stash** -- save, apply, pop, drop, preview; quick stash pop via double-click
- **Remotes** -- fetch, push, pull with progress; pull with rebase support
- **Cherry-pick, revert, reset** -- from history context menu
- **Interactive rebase** -- pick, squash, fixup, drop, reorder commits
- **Git Flow** -- initialize, start/finish feature, release, and hotfix branches
- **Worktrees** -- list and manage linked worktrees from the sidebar
- **LFS** -- list and inspect Git LFS tracked files

### Visual Tools
- **Commit graph** -- DAG lane visualization in history view
- **Diff viewer** -- unified and side-by-side modes, word-level highlighting, syntax highlighting (Pygments)
- **Revision browser** -- browse file contents at any commit with syntax highlighting
- **Blame view** -- per-line author/date annotation
- **File history** -- commit log filtered to a single file
- **Image diff** -- side-by-side comparison for image files
- **Branch comparison** -- ahead/behind commit view between branches
- **Commit search** -- search by message, author, or SHA
- **Grep panel** -- search file contents across the working tree

### UI & Workflow
- **Sidebar** -- workspace tree (Working Copy, History, Pull Requests) + branches, tags, remotes, stashes, submodules, worktrees
- **Repository tabs** -- work on multiple repos simultaneously (Ctrl+Tab, Ctrl+W)
- **Multi-window** -- open additional main windows for side-by-side repo work
- **Command palette** -- quick access to all commands (Ctrl+Shift+P)
- **Keyboard shortcuts** -- common operations bound to standard shortcuts
- **Dark/light themes** -- toggle with QSS theming
- **Welcome screen** -- recent repositories and quick actions
- **File tree view** -- hierarchical file display with drag-and-drop staging
- **Non-modal progress** -- status bar progress for background operations
- **Repository state badge** -- visible indicator for merge, rebase, and other in-progress states
- **Safety settings** -- optional confirmation before destructive operations
- **Universal undo** -- Ctrl+Z reverses recent commits, merges, branch/tag deletes, stash drops, and more

### Integrations
- **Pull requests** -- list, create, and filter PRs via GitHub CLI (`gh`); in-app review (approve, request changes, comment), merge (merge commit, squash, rebase), close/reopen, and comment without leaving the app
- **Open on GitHub/GitLab** -- jump to repo, commit, or branch in the browser
- **SSH key management** -- discover keys, per-host key overrides, key generation
- **Preferences dialog** -- unified settings (General, Accounts, SSH Keys tabs)
- **Credential management** -- HTTPS PATs, SSH keys, `git credential` helper integration
- **Auto-fetch** -- configurable background fetch interval
- **Auto-stash** -- automatically stash/restore on branch switch
- **Reflog** -- view and undo operations via reflog
- **Submodules** -- list and update submodules from sidebar
- **External tools** -- launch configured diff/merge tools
- **Gitmoji picker** -- insert emoji prefixes into commit messages
- **Repository statistics** -- contributor, commit, and disk usage summary

## Requirements

- Python 3.11+
- macOS or Linux
- `gh` CLI (optional, for pull request integration)
- `gpg` (optional, for signed commits)

## Installation

### Quick install (recommended for development)

From a clone of this repository:

```bash
git clone https://github.com/sbj-ee/GitMgr.git
cd GitMgr
./scripts/install.sh
```

That installs GitMgr into your user environment and adds a desktop launcher. Use `./scripts/install.sh --pipx` if you prefer an isolated `pipx` environment.

Linux also needs Git and libgit2 available on the system:

```bash
# Debian/Ubuntu
sudo apt install git libgit2-dev

# Fedora
sudo dnf install git libgit2-devel
```

### Standalone Linux bundle

Download the `gitmgr-*-linux-*.tar.gz` asset from [GitHub Releases](https://github.com/sbj-ee/GitMgr/releases), then:

```bash
tar -xzf gitmgr-*-linux-*.tar.gz
cd gitmgr-*-linux-*
./install.sh
gitmgr
```

The portable bundle includes its own Python runtime and does not require a separate virtual environment. Git itself must be installed.

### Updates

**Help ▸ Check for Updates…** asks GitHub for the latest GitMgr release. GitMgr also checks on its own a few seconds after it starts, at most once a day; turn that off in **Preferences ▸ General ▸ Updates**.

- **Standalone Linux bundle** (installed with its `install.sh`): **Install and Restart** downloads the new bundle, checks it, replaces `~/.local/opt/gitmgr`, and starts the new version. The previous copy is kept until the next start.
- **Running from Python** (a clone with `scripts/install.sh`, `pip`, `pipx`, and every macOS install, since releases don't include a macOS build yet): GitMgr shows the release notes and a link to the release; update with `git pull` and `./scripts/install.sh`.

Nothing is installed unless the release's `SHA256SUMS` carries a valid [minisign](https://jedisct1.github.io/minisign/) signature from GitMgr's release key (key ID `7C2D117D47733240`, built into the app) and the download matches its checksum. The repository is public, so the update check works without the GitHub CLI: GitMgr asks GitHub's API anonymously over HTTPS. If the [GitHub CLI](https://cli.github.com/) (`gh`) is installed, GitMgr asks through it first and falls back to anonymous HTTPS if `gh` can't answer; GitMgr never sees or stores your token. **Skip This Version** keeps automatic checks quiet until a newer release comes out. See [docs/RELEASING.md](docs/RELEASING.md) for how releases are signed.

### Manual developer setup

```bash
git clone https://github.com/sbj-ee/GitMgr.git
cd GitMgr
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### Build a release bundle locally

```bash
./scripts/build_linux.sh
```

This produces `dist/gitmgr-<version>-linux-<arch>.tar.gz` from the exact dependency versions in `packaging/requirements-build.lock`.

## Usage

```bash
# Run the application
python -m gitmgr

# Open a repository on launch
python -m gitmgr /path/to/repo

# Or use the installed entry point
gitmgr
gitmgr /path/to/repo
```

## Development

```bash
# Run all tests (547 tests)
pytest

# Run core layer tests
pytest tests/core/ -v

# Run model/view tests
pytest tests/models/ -v
pytest tests/views/ -v

# Run worker tests
pytest tests/workers/ -v

# Run a single test
pytest tests/core/test_staging.py::TestStaging::test_stage_file -v
```

## Architecture

Strict three-layer separation:

```
src/gitmgr/
├── core/          # Git operations (pure Python + pygit2, NO Qt imports)
│   ├── repository.py      # GitRepository wrapper
│   ├── staging.py           # Stage/unstage operations
│   ├── diff_engine.py       # Diff computation
│   ├── commit_ops.py        # Commit, amend, cherry-pick, GPG signing
│   ├── branch_ops.py        # Branch CRUD + checkout
│   ├── log_walker.py        # Commit history traversal
│   ├── graph_builder.py     # DAG graph computation
│   ├── merge_ops.py         # Merge + conflict resolution
│   ├── tag_ops.py           # Tag operations
│   ├── stash_ops.py         # Stash operations
│   ├── blame_engine.py      # Git blame
│   ├── reflog_ops.py        # Reflog + undo
│   ├── rebase_ops.py        # Interactive rebase
│   ├── remote_ops.py        # Fetch, push, pull
│   ├── gitflow_ops.py       # Git Flow workflows
│   ├── submodule_ops.py     # Submodule operations
│   ├── worktree_ops.py      # Worktree management
│   ├── lfs_ops.py           # Git LFS helpers
│   ├── stats_ops.py         # Repository statistics
│   ├── snapshot_ops.py      # Working-copy snapshots
│   ├── undo_ops.py          # Universal undo stack
│   ├── search_ops.py        # Commit search
│   ├── patch_ops.py         # Patch export/apply
│   ├── editor_ops.py        # Open files in external editor
│   ├── external_tools.py    # Diff/merge tool launchers
│   ├── pullrequest_ops.py   # GitHub PR integration (gh CLI)
│   ├── credentials.py       # SSH key discovery + credential callbacks
│   ├── datatypes.py         # Shared dataclasses
│   └── exceptions.py        # Custom exceptions
├── models/        # Qt Model/View data models
│   ├── file_status_model.py
│   └── commit_log_model.py
├── views/         # Qt widgets and UI
│   ├── main_window.py
│   ├── sidebar.py
│   ├── working_copy_view.py
│   ├── history_view.py
│   ├── diff_viewer.py
│   ├── revision_browser.py
│   ├── commit_panel.py
│   ├── commit_detail.py
│   ├── conflict_view.py
│   ├── blame_view.py
│   ├── reflog_view.py
│   ├── rebase_view.py
│   ├── branch_comparison_view.py
│   ├── pullrequest_view.py
│   ├── pullrequest_detail_view.py
│   ├── grep_panel.py
│   ├── gitmoji_picker.py
│   ├── search_dialog.py
│   ├── command_palette.py
│   ├── welcome_view.py
│   ├── preferences_dialog.py
│   ├── clone_dialog.py
│   ├── remote_dialog.py
│   ├── repo_stats_dialog.py
│   ├── create_pr_dialog.py
│   ├── create_tag_dialog.py
│   ├── coauthor_dialog.py
│   ├── image_diff_view.py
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
│   ├── clone_worker.py
│   ├── sync_worker.py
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
