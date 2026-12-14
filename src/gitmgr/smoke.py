"""Headless self-test used by the release workflow (``--smoke-test REPO``).

Builds the real main window, opens a repository and checks that the core
layer answers, so a frozen bundle that merely starts (``--version``) but
crashes while creating the GUI or opening a repo fails the build.

Run it with ``QT_QPA_PLATFORM=offscreen``. It never touches the user's
settings: :func:`isolate_user_state` points XDG/QSettings paths at a
throw-away directory first.
"""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
import traceback

from loguru import logger


def isolate_user_state() -> None:
    """Redirect config/data/cache to a temp dir so the test leaves no trace."""
    root = tempfile.mkdtemp(prefix="gitmgr-smoke-")
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    os.environ["XDG_CONFIG_HOME"] = os.path.join(root, "config")
    os.environ["XDG_DATA_HOME"] = os.path.join(root, "data")
    os.environ["XDG_CACHE_HOME"] = os.path.join(root, "cache")
    os.environ["HOME"] = root


def check_external_tool_env() -> None:
    """Launch a stub through the external-diff path and check its environment.

    The stub records its environment. In a frozen bundle the child must not
    see the bundle's _internal directory in LD_LIBRARY_PATH (that broke
    system tools such as Meld). Raises on failure.
    """
    import time

    from gitmgr.core import subprocess_env
    from gitmgr.core.external_tools import launch_diff_tool

    work = tempfile.mkdtemp(prefix="gitmgr-smoke-tool-")
    atexit.register(shutil.rmtree, work, ignore_errors=True)
    dump = os.path.join(work, "child-env.txt")
    stub = os.path.join(work, "stub-diff.sh")
    with open(stub, "w") as f:
        f.write("#!/bin/sh\nenv > '" + dump + "'\n")
    os.chmod(stub, 0o755)

    launched = launch_diff_tool(stub, b"old\n", b"new\n", file_name="smoke.txt")
    deadline = time.time() + 20
    while launched.proc.poll() is None and time.time() < deadline:
        time.sleep(0.05)
    rc = launched.proc.poll()
    if rc != 0:
        raise RuntimeError(
            f"external diff stub did not run cleanly (exit {rc}): "
            f"{launched.read_stderr_tail()}"
        )
    with open(dump) as f:
        child = dict(
            line.rstrip("\n").split("=", 1)
            for line in f
            if "=" in line
        )
    launched.cleanup()

    child_llp = child.get("LD_LIBRARY_PATH", "")
    frozen = subprocess_env.is_frozen()
    bundle_dirs = [
        os.path.realpath(d)
        for d in (getattr(sys, "_MEIPASS", None), os.path.dirname(sys.executable))
        if d
    ]
    if frozen:
        for part in child_llp.split(os.pathsep):
            real = os.path.realpath(part) if part else ""
            if real and any(
                real == b or real.startswith(b.rstrip(os.sep) + os.sep)
                for b in bundle_dirs
            ):
                raise RuntimeError(
                    "external tool inherited the bundle library path: "
                    f"LD_LIBRARY_PATH={child_llp}"
                )
    logger.info(
        "Smoke test: external tool env ok (frozen={}, child LD_LIBRARY_PATH={!r})",
        frozen, child_llp,
    )


def run_smoke_test(app, mgr, repo_arg: str) -> int:
    """Create the main window, open *repo_arg*, process events.

    Returns:
        0 on success, 1 on any failure (also on exceptions raised inside Qt
        slots, which would otherwise only be printed).
    """
    from PySide6.QtCore import QThreadPool

    errors: list[str] = []

    def _hook(exc_type, exc, tb):
        errors.append("".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = _hook

    try:
        repo_path = os.path.abspath(repo_arg)
        window = mgr.create_window()
        window.show()
        app.processEvents()

        window.open_repository(repo_path)
        app.processEvents()
        QThreadPool.globalInstance().waitForDone(10000)
        app.processEvents()

        repo = window._repo
        if repo is None:
            raise RuntimeError(f"repository was not opened: {repo_path}")
        if os.path.realpath(repo.path) != os.path.realpath(repo_path):
            raise RuntimeError(f"opened wrong repository: {repo.path}")
        state = repo.state  # exercises the pygit2 repository-state mapping
        entries = repo.get_status()
        branch = repo.head_branch_name
        logger.info(
            "Smoke test: state={} branch={} changed_files={}",
            state.name, branch, len(entries),
        )
        check_external_tool_env()
        # Deliberately no window.close(): closing persists session state
        # (open tabs, geometry) to QSettings, and process exit is enough.
        app.processEvents()
    except Exception:
        traceback.print_exc()
        print("SMOKE TEST FAILED", file=sys.stderr)
        return 1

    if errors:
        print(f"SMOKE TEST FAILED: {len(errors)} exception(s) in Qt slots",
              file=sys.stderr)
        return 1
    print("SMOKE TEST OK")
    return 0
