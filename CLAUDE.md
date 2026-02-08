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
pytest                         # Run all tests
pytest tests/core/ -v          # Run core layer tests only
pytest tests/models/ -v        # Run model tests only
```

## Testing

- Core tests use real temporary git repos (via pygit2.init_repository in fixtures)
- Model tests use pytest-qt's qtmodeltester
- View tests use pytest-qt's qtbot
- Remote operation tests mock pygit2's RemoteCallbacks

## Data Flow

```
FileSystemWatcher -> debounce (300ms) -> StatusWorker (background) ->
  GitRepository.get_status() -> FileStatusModel.refresh() -> WorkingCopyView repaint
```
