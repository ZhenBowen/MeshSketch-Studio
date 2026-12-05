# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for MeshSketch Studio (one-folder windowed build).

Build from the repository root:

    <python-3.11> -m PyInstaller --noconfirm --clean packaging/MeshSketchStudio.spec

The output is placed in ``dist/MeshSketchStudio/``.  Nothing is installed into
the user's Python environment.
"""

from pathlib import Path

SPEC_DIR = Path(SPECPATH).resolve()
ROOT = SPEC_DIR.parent

block_cipher = None

a = Analysis(
    [str(ROOT / "launch.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[],
    hiddenimports=[
        "PySide6.QtSvg",
        "PySide6.QtPdf",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "shapely", "ezdxf"],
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
    name="MeshSketchStudio",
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
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="MeshSketchStudio",
)
