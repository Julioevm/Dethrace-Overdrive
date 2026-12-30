# -*- mode: python ; coding: utf-8 -*-
"""Bundle the desktop launcher as one standalone executable."""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all


ROOT = Path(SPECPATH).resolve().parent
TOOLS = ROOT / "tools"

# Pillow is optional when running from source, but bundled so HD vehicle
# textures work in the standalone launcher without installing Python packages.
pil_datas, pil_binaries, pil_hidden = collect_all("PIL")

a = Analysis(
    [str(TOOLS / "launcher.py")],
    pathex=[str(TOOLS)],
    binaries=pil_binaries,
    datas=pil_datas,
    hiddenimports=[
        "model_viewer",
        "vehicle",
        "decode_datatxt",
        "PIL.Image",
        *pil_hidden,
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="dethrace-launcher",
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
    icon=str(ROOT / "packaging" / "windows" / "dethrace.ico")
    if sys.platform == "win32"
    else None,
)
