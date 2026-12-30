# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_submodules

BASE = r'D:\PetAI_Source'
CKPT = r'C:\Users\sszzz\.cache\torch\hub\checkpoints'

datas = [
    (os.path.join(BASE, 'templates'), 'templates'),
    (os.path.join(BASE, 'static'), 'static'),
    (os.path.join(BASE, 'db', 'local_config.json'), 'db'),
    (os.path.join(BASE, 'db', 'supabase_schema.sql'), 'db'),
    (os.path.join(BASE, '.env.supabase'), '.'),
    (os.path.join(BASE, 'imagenet_classes.txt'), '.'),
]
for name in ('mobilenet_v3_small-047dcff4.pth',
             'squeezenet1_1-b8a52dc0.pth',
             'mobilenet_v3_large-8738ca79.pth'):
    p = os.path.join(CKPT, name)
    if os.path.exists(p):
        datas.append((p, os.path.join('torch_home', 'hub', 'checkpoints')))

hiddenimports = [
    'flask', 'flask_cors', 'PIL', 'PIL.Image', 'cv2', 'numpy', 'sqlite3',
    'requests', 'torch', 'torch.nn', 'torchvision', 'torchvision.models',
    'torchvision.transforms', 'cryptography',
    'webview', 'webview.platforms.edgechromium', 'webview.platforms.winforms',
    'clr_loader', 'pythonnet', 'clr',
]
for pkg in ('supabase', 'postgrest', 'gotrue', 'storage3', 'realtime',
            'httpx', 'httpcore', 'h11', 'anyio'):
    try:
        hiddenimports += collect_submodules(pkg)
    except Exception:
        pass

a = Analysis(
    [os.path.join(BASE, 'desktop_main.py')],
    pathex=[BASE],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['matplotlib', 'tkinter', 'pandas', 'scipy', 'IPython', 'notebook', 'pytest'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PetAI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='PetAI',
)
