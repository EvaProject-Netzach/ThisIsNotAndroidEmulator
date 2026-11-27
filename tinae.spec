# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building TINAE.exe (--onefile, --windowed, uac_admin=True)."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

project_root = Path(SPECPATH)
datas = [
    (str(project_root / "locales"), "locales"),
    (str(project_root / "assets"), "assets"),
]
datas += collect_data_files("customtkinter")

version_info = VSVersionInfo(
    ffi=FixedFileInfo(
        filevers=(1, 0, 0, 0),
        prodvers=(1, 0, 0, 0),
        mask=0x3F,
        flags=0x0,
        OS=0x40004,
        fileType=0x1,
        subtype=0x0,
        date=(0, 0),
    ),
    kids=[
        StringFileInfo(
            [
                StringTable(
                    "040904B0",
                    [
                        StringStruct("CompanyName", "EvaProject-Netzach"),
                        StringStruct(
                            "FileDescription",
                            "This Is Not Android Emulator - WSA Installer",
                        ),
                        StringStruct("FileVersion", "1.0.0.0"),
                        StringStruct("InternalName", "TINAE"),
                        StringStruct("OriginalFilename", "TINAE.exe"),
                        StringStruct("ProductName", "TINAE"),
                        StringStruct("ProductVersion", "1.0.0.0"),
                    ],
                )
            ]
        ),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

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
    version=version_info,
    icon=str(project_root / "assets" / "icons" / "tinae.ico"),
)
