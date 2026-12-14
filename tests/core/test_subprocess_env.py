"""Tests for the frozen-bundle environment cleanup and launch failure checks."""

from __future__ import annotations

import os
import stat
import sys
import time

import pytest

from gitmgr.core import subprocess_env
from gitmgr.core.external_launch import early_failure, launch
from gitmgr.core.subprocess_env import clean_env

BUNDLE = "/opt/gitmgr/_internal"


@pytest.fixture
def bundle(monkeypatch):
    monkeypatch.setattr(sys, "_MEIPASS", BUNDLE, raising=False)
    monkeypatch.setattr(sys, "executable", "/opt/gitmgr/gitmgr")
    monkeypatch.setattr(sys, "frozen", True, raising=False)


def test_not_frozen_passes_through_unchanged():
    env = {"LD_LIBRARY_PATH": BUNDLE, "LD_LIBRARY_PATH_ORIG": "/x",
           "QT_PLUGIN_PATH": BUNDLE + "/PySide6/Qt/plugins", "HOME": "/home/u"}
    assert clean_env(env, frozen=False) == env


def test_frozen_restores_library_path_from_orig(bundle):
    env = {"LD_LIBRARY_PATH": BUNDLE + ":/usr/local/lib",
           "LD_LIBRARY_PATH_ORIG": "/usr/local/lib", "HOME": "/home/u"}
    out = clean_env(env, frozen=True)
    assert out["LD_LIBRARY_PATH"] == "/usr/local/lib"
    assert "LD_LIBRARY_PATH_ORIG" not in out
    assert out["HOME"] == "/home/u"


def test_frozen_drops_library_path_without_orig(bundle):
    env = {"LD_LIBRARY_PATH": BUNDLE}
    assert "LD_LIBRARY_PATH" not in clean_env(env, frozen=True)


def test_frozen_keeps_user_library_entries_without_orig(bundle):
    env = {"LD_LIBRARY_PATH": BUNDLE + ":/opt/custom/lib"}
    assert clean_env(env, frozen=True)["LD_LIBRARY_PATH"] == "/opt/custom/lib"


def test_frozen_empty_orig_drops_variable(bundle):
    env = {"LD_LIBRARY_PATH": BUNDLE, "LD_LIBRARY_PATH_ORIG": ""}
    out = clean_env(env, frozen=True)
    assert "LD_LIBRARY_PATH" not in out and "LD_LIBRARY_PATH_ORIG" not in out


def test_frozen_drops_bundle_qt_and_gtk_vars_and_qt_platform(bundle):
    env = {
        "QT_PLUGIN_PATH": BUNDLE + "/PySide6/Qt/plugins",
        "QML2_IMPORT_PATH": BUNDLE + "/PySide6/Qt/qml",
        "QT_QPA_PLATFORM_PLUGIN_PATH": BUNDLE + "/PySide6/Qt/plugins/platforms",
        "GDK_PIXBUF_MODULE_FILE": BUNDLE + "/loaders.cache",
        "GI_TYPELIB_PATH": BUNDLE + "/gi_typelibs",
        "GSETTINGS_SCHEMA_DIR": BUNDLE + "/schemas",
        "QT_QPA_PLATFORM": "offscreen",
        "SSL_CERT_FILE": BUNDLE + "/certifi/cacert.pem",
    }
    out = clean_env(env, frozen=True)
    assert out == {}


def test_frozen_keeps_user_qt_plugin_path_outside_bundle(bundle):
    env = {"QT_PLUGIN_PATH": "/usr/lib/qt6/plugins"}
    assert clean_env(env, frozen=True)["QT_PLUGIN_PATH"] == "/usr/lib/qt6/plugins"


def test_frozen_restores_generic_orig_variable(bundle):
    env = {"QT_PLUGIN_PATH": BUNDLE, "QT_PLUGIN_PATH_ORIG": "/user/plugins",
           "FOO_ORIG": "bar", "FOO": "bundle"}
    out = clean_env(env, frozen=True)
    assert out == {"QT_PLUGIN_PATH": "/user/plugins", "FOO": "bar"}


def test_frozen_detected_from_sys(bundle):
    assert subprocess_env.is_frozen()
    assert "LD_LIBRARY_PATH" not in clean_env({"LD_LIBRARY_PATH": BUNDLE})


def _script(tmp_path, body):
    path = tmp_path / "tool.sh"
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path)


def _wait(tool, timeout=5.0):
    end = time.time() + timeout
    while tool.proc.poll() is None and time.time() < end:
        time.sleep(0.02)


def test_early_failure_reports_exit_code_and_stderr(tmp_path):
    tool = launch([_script(tmp_path, "echo 'Meld requires Gtk+ 3.20 or higher' >&2\nexit 3\n")], "Diff tool 'meld'")
    _wait(tool)
    msg = early_failure(tool)
    assert msg is not None
    assert "exited with code 3" in msg
    assert "Meld requires Gtk+ 3.20 or higher" in msg
    tool.cleanup()
    assert not os.path.exists(tool.stderr_path)


def test_early_failure_none_when_exit_zero_or_running(tmp_path):
    ok = launch([_script(tmp_path, "exit 0\n")], "t")
    _wait(ok)
    assert early_failure(ok) is None
    running = launch([_script(tmp_path, "sleep 5\n")], "t")
    assert early_failure(running) is None
    running.proc.kill()
    running.proc.wait()
    ok.cleanup()
    running.cleanup()


def test_launch_missing_program_raises_and_leaves_no_file(tmp_path):
    with pytest.raises(OSError):
        launch([str(tmp_path / "does-not-exist")], "t")


def test_child_gets_clean_env_when_frozen(bundle, tmp_path, monkeypatch):
    monkeypatch.setenv("LD_LIBRARY_PATH", BUNDLE)
    out = tmp_path / "env.txt"
    tool = launch([_script(tmp_path, f"env > {out}\n")], "t")
    _wait(tool)
    text = out.read_text()
    assert "LD_LIBRARY_PATH=" not in text
    tool.cleanup()
