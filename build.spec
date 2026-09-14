# -*- mode: python ; coding: utf-8 -*-


import os
from pathlib import Path

block_cipher = None

# Collect resources
resources_dir = Path('src/app/resources')
datas = [
    (str(resources_dir / 'services.json'), 'resources'),
    (str(resources_dir / 'styles' / 'theme.qss'), 'resources/styles'),
    ('src/app/data/schema.sql', 'src/app/data'),
    ('src/app/gui/web', 'gui/web'),
    ('src/app/gui/web', 'src/app/gui/web'),
]


a = Analysis(
    ['src/app/main.py'],
    pathex=['.'],
    binaries=[],
    datas=datas,
    hiddenimports=[
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'reportlab',
        'reportlab.platypus',
        'reportlab.lib.colors',
        'reportlab.lib.styles',
        'reportlab.lib.pagesizes',
        'dns',
        'dns.resolver',
        'websockets',
        'psutil',
        'requests',
        'sqlite3',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    name='UniWiFiManager',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # Windowed GUI app
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
