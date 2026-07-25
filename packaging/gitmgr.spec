# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for GitMgr standalone distribution."""

from pathlib import Path

import PyInstaller
from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    copy_metadata,
)
from PyInstaller.utils.hooks.qt import add_qt6_dependencies

project_root = Path(SPECPATH).resolve().parent
src_root = project_root / "src"

block_cipher = None

datas = [
    (str(project_root / "src/gitmgr/resources"), "gitmgr/resources"),
]
datas += collect_data_files("pygments", include_py_files=False)
datas += copy_metadata("pygit2")
datas += copy_metadata("PySide6")

binaries = collect_dynamic_libs("pygit2")

hiddenimports = collect_submodules("pygit2")
hiddenimports += [
    "_cffi_backend",
    "cffi",
    "loguru",
    "platformdirs",
    "pygments",
    "pygments.lexers",
    "pygments.formatters",
    "pygments.styles",
]

for qt_module in ("QtWidgets", "QtGui", "QtCore", "QtSvg"):
    qt_hook = (
        Path(PyInstaller.__file__).resolve().parent
        / "hooks"
        / f"hook-PySide6.{qt_module}.py"
    )
    qt_hiddenimports, qt_binaries, qt_datas = add_qt6_dependencies(str(qt_hook))
    hiddenimports += qt_hiddenimports
    binaries += qt_binaries
    datas += qt_datas

a = Analysis(
    [str(src_root / "gitmgr/app.py")],
    pathex=[str(src_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "numpy",
        "PIL",
        "PySide6.Qt3DAnimation",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DExtras",
        "PySide6.Qt3DInput",
        "PySide6.Qt3DLogic",
        "PySide6.Qt3DRender",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtGraphs",
        "PySide6.QtGraphsWidgets",
        "PySide6.QtLocation",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtNetworkAuth",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtQuick",
        "PySide6.QtQuick3D",
        "PySide6.QtQuickControls2",
        "PySide6.QtQuickWidgets",
        "PySide6.QtRemoteObjects",
        "PySide6.QtScxml",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtSpatialAudio",
        "PySide6.QtStateMachine",
        "PySide6.QtSvgWidgets",
        "PySide6.QtTextToSpeech",
        "PySide6.QtWebChannel",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebSockets",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="gitmgr",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project_root / "packaging/icons/gitmgr.ico")
    if (project_root / "packaging/icons/gitmgr.ico").exists()
    else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="gitmgr",
)
