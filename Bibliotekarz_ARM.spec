# -*- mode: python ; coding: utf-8 -*-
# Spec file dla Bibliotekarz - zoptymalizowany dla macOS ARM64

import sys
from pathlib import Path

block_cipher = None

# Ścieżka do projektu
project_path = Path(SPECPATH)

# Pliki danych do dołączenia
datas = [
    ('icons', 'icons'),
    ('config.json', '.'),
]

# Opcjonalne foldery
for folder in ['resources', 'assets', 'data']:
    folder_path = project_path / folder
    if folder_path.exists():
        datas.append((str(folder), folder))

# Moduły PTSL (Pro Tools)
ptsl_path = project_path / 'src' / 'core' / 'ptsl_generated'
if ptsl_path.exists():
    datas.append(('src/core/ptsl_generated', 'src/core/ptsl_generated'))

a = Analysis(
    ['main.py'],
    pathex=[str(project_path)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        # PySide6
        'PySide6.QtCore',
        'PySide6.QtWidgets',
        'PySide6.QtGui',
        'PySide6.QtMultimedia',
        # Audio
        'soundfile',
        'numpy',
        'scipy',
        'scipy.signal',
        'librosa',
        'pygame',
        'pygame.mixer',
        # Metadata
        'mutagen',
        'mutagen.wave',
        'mutagen.aiff',
        'mutagen.flac',
        'mutagen.mp3',
        # gRPC (Pro Tools)
        'grpc',
        'grpc._cython',
        'grpc._cython.cygrpc',
        # Google protobuf (wymagane przez PTSL)
        'google',
        'google.protobuf',
        'google.protobuf.descriptor',
        'google.protobuf.message',
        'google.protobuf.reflection',
        'google.protobuf.descriptor_pb2',
        'google.protobuf.symbol_database',
        'google.protobuf.internal',
        'google.protobuf.internal.builder',
        'google.protobuf.internal.containers',
        'google.protobuf.internal.decoder',
        'google.protobuf.internal.encoder',
        'google.protobuf.internal.enum_type_wrapper',
        'google.protobuf.internal.message_listener',
        'google.protobuf.internal.python_message',
        'google.protobuf.internal.type_checkers',
        'google.protobuf.internal.well_known_types',
        'google.protobuf.internal.wire_format',
        # Inne
        'json',
        'pathlib',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Usuń niepotrzebne moduły aby zmniejszyć rozmiar
        'tkinter',
        'unittest',
        'pydoc',
        'doctest',
        'pdb',
        'profile',
        'pstats',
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
    [],
    exclude_binaries=True,
    name='Bibliotekarz',
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,  # Usuń symbole debug (mniejszy rozmiar)
    upx=False,   # UPX nie działa dobrze na macOS ARM
    console=False,  # Bez okna terminala
    disable_windowed_traceback=False,
    argv_emulation=True,  # Lepsze dla macOS
    target_arch='arm64',  # Natywnie dla ARM
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=True,
    upx=False,
    upx_exclude=[],
    name='Bibliotekarz',
)

app = BUNDLE(
    coll,
    name='Bibliotekarz.app',
    icon='icons/Bibliotekarz.icns',
    bundle_identifier='com.bibliotekarz.audiomanager',
    version='2.0.0',
    info_plist={
        'CFBundleName': 'Bibliotekarz',
        'CFBundleDisplayName': 'Bibliotekarz',
        'CFBundleVersion': '2.0.0',
        'CFBundleShortVersionString': '2.0.0',
        'CFBundleIdentifier': 'com.bibliotekarz.audiomanager',
        'CFBundlePackageType': 'APPL',
        'CFBundleSignature': 'BBLK',
        'LSMinimumSystemVersion': '11.0',  # macOS 11+ (Big Sur - pierwsza wersja z natywnym ARM)
        'NSHighResolutionCapable': True,
        'NSRequiresAquaSystemAppearance': False,  # Wspiera Dark Mode
        'NSAppleEventsUsageDescription': 'Bibliotekarz potrzebuje dostępu do AppleScript dla integracji z Pro Tools.',
        'NSMicrophoneUsageDescription': 'Bibliotekarz może potrzebować dostępu do mikrofonu dla funkcji nagrywania.',
        'LSApplicationCategoryType': 'public.app-category.music',
        'CFBundleDocumentTypes': [
            {
                'CFBundleTypeName': 'Audio File',
                'CFBundleTypeExtensions': ['wav', 'aif', 'aiff', 'mp3', 'flac', 'ogg', 'm4a'],
                'CFBundleTypeRole': 'Viewer',
            }
        ],
    },
)
