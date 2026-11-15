# -*- mode: python ; coding: utf-8 -*-

import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

project_root = os.path.abspath(os.path.join(SPECPATH, ".."))
icon_file = os.path.join(project_root, "packaging", "icon.ico")
version_file = os.path.join(project_root, "packaging", "version_info.txt")

datas = collect_data_files("yt_dlp")
datas += collect_data_files("certifi")
datas.append((icon_file, "packaging"))

hiddenimports = [
    "tubegrab.gui",
    "tubegrab.cli",
    "tubegrab.ytdlp_entry",
    "certifi",
    "truststore",
]
hiddenimports += collect_submodules("yt_dlp")

a = Analysis(
    [os.path.join(project_root, "app.py")],
    pathex=[project_root],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "setuptools", "pip", "imageio_ffmpeg"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TubeGrab",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    icon=icon_file,
    version=version_file,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="TubeGrab",
)
