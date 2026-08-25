#!/usr/bin/env python3
"""
Skrypt do budowania aplikacji BibliotekarzV2 na macOS ARM (Apple Silicon M1/M2/M3/M4)
Tworzy natywną aplikację .app zoptymalizowaną dla procesorów ARM64
"""

import os
import subprocess
import sys
import shutil
from pathlib import Path
from datetime import datetime

# Konfiguracja
APP_NAME = "Bibliotekarz"
APP_VERSION = "2.0.0"
APP_BUNDLE_ID = "com.bibliotekarz.audiomanager"

def check_requirements():
    """Sprawdź wymagania do budowania"""
    print("🔍 Sprawdzam wymagania...")
    
    errors = []
    
    # Sprawdź czy jesteśmy na ARM Mac
    arch = subprocess.run(["uname", "-m"], capture_output=True, text=True).stdout.strip()
    if arch != "arm64":
        print(f"⚠️ Architektura: {arch} - budujesz na {arch}, aplikacja będzie dla tej architektury")
    else:
        print(f"✅ Architektura: ARM64 (Apple Silicon)")
    
    # Sprawdź Python
    python_version = sys.version_info
    print(f"✅ Python: {python_version.major}.{python_version.minor}.{python_version.micro}")
    
    # Sprawdź czy mamy main.py
    if not os.path.exists("main.py"):
        errors.append("Nie znaleziono main.py")
    
    # Sprawdź PyInstaller
    try:
        import PyInstaller
        print(f"✅ PyInstaller: {PyInstaller.__version__}")
    except ImportError:
        errors.append("PyInstaller nie jest zainstalowany. Uruchom: pip3 install pyinstaller")
    
    # Sprawdź PySide6
    try:
        import PySide6
        print(f"✅ PySide6: {PySide6.__version__}")
    except ImportError:
        errors.append("PySide6 nie jest zainstalowany")
    
    if errors:
        print("\n❌ Błędy:")
        for err in errors:
            print(f"   - {err}")
        return False
    
    return True

def create_spec_file():
    """Stwórz plik .spec dla PyInstaller z optymalizacjami dla ARM"""
    
    # Sprawdź czy jest ikona
    icon_path = "icons/Bibliotekarz.icns"
    icon_line = f"'{icon_path}'" if os.path.exists(icon_path) else "None"
    
    spec_content = f'''# -*- mode: python ; coding: utf-8 -*-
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
    hooksconfig={{}},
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
    name='{APP_NAME}',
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
    name='{APP_NAME}',
)

app = BUNDLE(
    coll,
    name='{APP_NAME}.app',
    icon={icon_line},
    bundle_identifier='{APP_BUNDLE_ID}',
    version='{APP_VERSION}',
    info_plist={{
        'CFBundleName': '{APP_NAME}',
        'CFBundleDisplayName': '{APP_NAME}',
        'CFBundleVersion': '{APP_VERSION}',
        'CFBundleShortVersionString': '{APP_VERSION}',
        'CFBundleIdentifier': '{APP_BUNDLE_ID}',
        'CFBundlePackageType': 'APPL',
        'CFBundleSignature': 'BBLK',
        'LSMinimumSystemVersion': '11.0',  # macOS 11+ (Big Sur - pierwsza wersja z natywnym ARM)
        'NSHighResolutionCapable': True,
        'NSRequiresAquaSystemAppearance': False,  # Wspiera Dark Mode
        'NSAppleEventsUsageDescription': 'Bibliotekarz potrzebuje dostępu do AppleScript dla integracji z Pro Tools.',
        'NSMicrophoneUsageDescription': 'Bibliotekarz może potrzebować dostępu do mikrofonu dla funkcji nagrywania.',
        'LSApplicationCategoryType': 'public.app-category.music',
        'CFBundleDocumentTypes': [
            {{
                'CFBundleTypeName': 'Audio File',
                'CFBundleTypeExtensions': ['wav', 'aif', 'aiff', 'mp3', 'flac', 'ogg', 'm4a'],
                'CFBundleTypeRole': 'Viewer',
            }}
        ],
    }},
)
'''
    
    spec_path = f"{APP_NAME}_ARM.spec"
    with open(spec_path, "w", encoding="utf-8") as f:
        f.write(spec_content)
    
    print(f"✅ Stworzono plik spec: {spec_path}")
    return spec_path

def build_app(spec_path):
    """Zbuduj aplikację używając PyInstaller"""
    print("\n🔨 Rozpoczynam budowanie aplikacji...")
    print("   To może potrwać kilka minut...\n")
    
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--clean",
        "--noconfirm",
        spec_path
    ]
    
    print(f"📦 Komenda: {' '.join(cmd)}\n")
    
    try:
        # Uruchom PyInstaller z widocznym outputem
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        
        # Wyświetlaj output w czasie rzeczywistym
        for line in process.stdout:
            # Filtruj mniej ważne linie
            if any(x in line.lower() for x in ['error', 'warning', 'info:', 'building', 'copying', 'bundle']):
                print(f"   {line.rstrip()}")
        
        process.wait()
        
        if process.returncode == 0:
            print("\n✅ Budowanie zakończone pomyślnie!")
            return True
        else:
            print(f"\n❌ Budowanie nieudane (kod: {process.returncode})")
            return False
            
    except Exception as e:
        print(f"\n❌ Błąd: {e}")
        return False

def post_build():
    """Czynności po budowaniu"""
    app_path = f"dist/{APP_NAME}.app"
    
    if not os.path.exists(app_path):
        print("❌ Nie znaleziono zbudowanej aplikacji")
        return False
    
    print("\n📋 Informacje o aplikacji:")
    
    # Rozmiar
    result = subprocess.run(["du", "-sh", app_path], capture_output=True, text=True)
    if result.returncode == 0:
        size = result.stdout.split()[0]
        print(f"   📦 Rozmiar: {size}")
    
    # Architektura
    exe_path = f"{app_path}/Contents/MacOS/{APP_NAME}"
    if os.path.exists(exe_path):
        result = subprocess.run(["file", exe_path], capture_output=True, text=True)
        if "arm64" in result.stdout:
            print("   🏃 Architektura: ARM64 (natywna dla Apple Silicon)")
        elif "x86_64" in result.stdout:
            print("   🏃 Architektura: x86_64 (Intel/Rosetta)")
        else:
            print(f"   🏃 Architektura: {result.stdout.strip()}")
    
    # Data budowania
    print(f"   📅 Data: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"   🏷️ Wersja: {APP_VERSION}")
    
    print(f"\n🎉 Aplikacja gotowa: {app_path}")
    print("\n📁 Jak zainstalować:")
    print(f"   1. Otwórz Finder: open dist/")
    print(f"   2. Przeciągnij '{APP_NAME}.app' do folderu Applications")
    print(f"\n🚀 Aby uruchomić teraz:")
    print(f"   open '{app_path}'")
    
    return True

def create_dmg():
    """Opcjonalnie stwórz DMG do dystrybucji"""
    app_path = f"dist/{APP_NAME}.app"
    dmg_path = f"dist/{APP_NAME}-{APP_VERSION}-arm64.dmg"
    
    if not os.path.exists(app_path):
        return False
    
    print("\n📀 Tworzę obraz DMG...")
    
    # Usuń stary DMG
    if os.path.exists(dmg_path):
        os.remove(dmg_path)
    
    cmd = [
        "hdiutil", "create",
        "-volname", APP_NAME,
        "-srcfolder", app_path,
        "-ov",
        "-format", "UDZO",  # Skompresowany
        dmg_path
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            # Rozmiar DMG
            dmg_size = subprocess.run(["du", "-sh", dmg_path], capture_output=True, text=True)
            size = dmg_size.stdout.split()[0] if dmg_size.returncode == 0 else "?"
            print(f"✅ DMG gotowy: {dmg_path} ({size})")
            return True
        else:
            print(f"⚠️ Nie udało się stworzyć DMG: {result.stderr}")
            return False
    except Exception as e:
        print(f"⚠️ Błąd tworzenia DMG: {e}")
        return False

def main():
    """Główna funkcja"""
    print("=" * 60)
    print(f"🎵 {APP_NAME} - Builder dla macOS ARM64 (Apple Silicon)")
    print("=" * 60)
    print()
    
    # Sprawdź wymagania
    if not check_requirements():
        print("\n❌ Nie spełniono wymagań - napraw błędy i spróbuj ponownie")
        sys.exit(1)
    
    # Stwórz spec file
    spec_path = create_spec_file()
    
    # Zbuduj aplikację
    if not build_app(spec_path):
        print("\n❌ Budowanie nieudane")
        sys.exit(1)
    
    # Post-build
    post_build()
    
    # Opcjonalnie stwórz DMG
    create_dmg_input = input("\n📀 Czy stworzyć plik DMG do dystrybucji? (t/n): ").strip().lower()
    if create_dmg_input in ['t', 'y', 'tak', 'yes']:
        create_dmg()
    
    print("\n" + "=" * 60)
    print("🎉 Gotowe!")
    print("=" * 60)

if __name__ == "__main__":
    main()
