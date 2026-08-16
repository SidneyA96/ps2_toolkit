# -*- mode: python ; coding: utf-8 -*-
#
# build.spec
#
# Receita do PyInstaller pra gerar um .exe standalone do PS2 Toolkit
# (um unico arquivo, sem janela de console por tras, com icone). So
# necessario pra quem for DISTRIBUIR o programa - veja a secao "Gerando
# o instalavel" no README.md.
#
# Uso: pyinstaller build.spec
# Resultado: dist/PS2Toolkit.exe

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('data/ps2_titles.json', 'data'),
        ('assets/icon.ico', 'assets'),
    ],
    hiddenimports=[],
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
    name='PS2Toolkit',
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
    icon='assets/icon.ico',
)
