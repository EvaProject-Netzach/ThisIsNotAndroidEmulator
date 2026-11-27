# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building TINAE.exe (--onefile, --windowed, uac_admin=True)."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

project_root = Path(SPECPATH)
datas = [
    (str(project_root / "locales"), "locales"),
    (str(project_root / "assets"), "assets"),
]
datas += collect_data_files("customtkinter")

bundled_7zr = project_root / "build" / "7zr.exe"
if bundled_7zr.is_file():
    datas.append((str(bundled_7zr), "tools"))

a = Analysis(
    [str(project_root / "src" / "tinae" / "main.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=["PIL._tkinter_finder"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="TINAE",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    uac_admin=True,
    icon=str(project_root / "assets" / "icons" / "tinae.ico"),
)
