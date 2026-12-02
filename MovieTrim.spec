# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: one folder, no console window, jpegtran bundled."""

import os

block_cipher = None

EXCLUDES = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtQml", "PySide6.QtQuick",
    "PySide6.QtQuickWidgets", "PySide6.QtDesigner", "PySide6.QtTest",
    "tkinter", "matplotlib", "pandas", "scipy", "IPython", "pytest",
]

# Qt ships a lot we never touch; dropping it takes ~40 MB off the bundle.
DROP_PREFIX = ("Qt6Quick", "Qt6Qml", "Qt6Pdf", "Qt6WebEngine", "Qt6Designer",
               "Qt6VirtualKeyboard", "Qt63D")


def _prune(dest: str) -> bool:
    name = os.path.basename(dest).lower()
    norm = dest.replace("\\", "/").lower()
    if name == "opengl32sw.dll":
        return True
    if any(name.startswith(p.lower()) for p in DROP_PREFIX):
        return True
    if "/translations/" in norm and not name.startswith("qtbase_"):
        return True
    return False

a = Analysis(
    ["run.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("app/vendor", "app/vendor"),
        ("app/assets", "app/assets"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

a.binaries = [entry for entry in a.binaries if not _prune(entry[0])]
a.datas = [entry for entry in a.datas if not _prune(entry[0])]

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MovieTrim_v2",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon="app/assets/app.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="MovieTrim_v2",
)
