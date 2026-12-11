# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec — onefile, windowed, with embedded ICO and bundled tkdnd2/sv_ttk runtime.
import os
import sys

import sv_ttk
import tkinterdnd2

block_cipher = None

ICON_PATH = os.path.join(SPECPATH, "assets", "logo_mark.ico")
ASSETS_DIR = os.path.join(SPECPATH, "assets")
SV_TTK_DIR = os.path.dirname(sv_ttk.__file__)
TKDND_DIR = os.path.dirname(tkinterdnd2.__file__)


datas = [
    (ASSETS_DIR, "assets"),
    (SV_TTK_DIR, "sv_ttk"),
    (TKDND_DIR, "tkinterdnd2"),
]


a = Analysis(
    [os.path.join(SPECPATH, "run.py")],
    pathex=[SPECPATH],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "sv_ttk",
        "tkinterdnd2",
        "PIL._tkinter_finder",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest",
        "_pytest",
        "selenium",
        "seleniumbase",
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
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="MultiObjectExtractor",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON_PATH,
)
