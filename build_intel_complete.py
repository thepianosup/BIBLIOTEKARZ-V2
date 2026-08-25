#!/usr/bin/env python3
"""
Kompletny skrypt do budowania aplikacji Bibliotekarz V2 dla Intel Mac
Tworzy osobne środowisko x86_64 i instaluje wszystkie wymagane biblioteki
"""
import os
import subprocess
import sys
import tempfile
import shutil
from pathlib import Path

def setup_intel_environment():
    """Stwórz środowisko x86_64 dla Intel Mac"""
    print("🔧 Tworzenie środowiska x86_64 dla Intel Mac...")
    
    # Stwórz folder dla Intel build
    intel_dir = Path("intel_build")
    if intel_dir.exists():
        print("🧹 Usuwanie poprzedniego środowiska Intel...")
        shutil.rmtree(intel_dir)
    
    intel_dir.mkdir()
    
    # Stwórz virtual environment x86_64
    venv_dir = intel_dir / "venv"
    print(f"📦 Tworzenie virtual environment w {venv_dir}...")
    
    cmd = [
        "arch", "-x86_64", 
        "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3",
        "-m", "venv", str(venv_dir)
    ]
    
    try:
        subprocess.run(cmd, check=True)
        print("✅ Virtual environment utworzone")
    except subprocess.CalledProcessError as e:
        print(f"❌ Błąd tworzenia venv: {e}")
        return None, None
    
    # Ścieżki do Python i pip w venv
    python_exe = venv_dir / "bin" / "python3"
    pip_exe = venv_dir / "bin" / "pip3"
    
    return python_exe, pip_exe

def install_intel_packages(pip_exe):
    """Zainstaluj pakiety w środowisku x86_64"""
    print("📦 Instalowanie pakietów w środowisku x86_64...")
    
    # Ustaw zmienne środowiskowe dla numpy Intel
    intel_env = os.environ.copy()
    intel_env['NPY_DISABLE_CPU_FEATURES'] = 'AVX512F,AVX512CD,AVX512VL,AVX512BW,AVX512DQ'
    intel_env['OPENBLAS_NUM_THREADS'] = '1'
    intel_env['MKL_NUM_THREADS'] = '1'
    
    packages = [
        "PyInstaller>=6.0",
        "PySide6>=6.8.0", 
        "numpy>=2.0.0,<2.4.0",  # Kompatybilna wersja z Python 3.13
        "soundfile>=0.12.0",
        "mutagen>=1.47.0",
        "pygame>=2.6.0"
    ]
    
    for package in packages:
        print(f"📦 Instalowanie {package}...")
        cmd = [
            "arch", "-x86_64",
            str(pip_exe), "install", package
        ]
        
        try:
            result = subprocess.run(cmd, check=True, capture_output=True, text=True, env=intel_env)
            print(f"✅ {package} zainstalowane")
        except subprocess.CalledProcessError as e:
            print(f"❌ Błąd instalacji {package}: {e}")
            if e.stderr:
                print(f"STDERR: {e.stderr[-500:]}")  # Ostatnie 500 znaków
            return False
    
    return True

def build_intel_app(python_exe):
    """Zbuduj aplikację używając środowiska x86_64"""
    print("🔨 Budowanie aplikacji w środowisku x86_64...")
    
    # Wyczyść poprzednie buildy
    for folder in ["build", "dist"]:
        if Path(folder).exists():
            print(f"🧹 Usuwanie {folder}...")
            shutil.rmtree(folder)
    
    # Komenda PyInstaller
    cmd = [
        "arch", "-x86_64",
        str(python_exe), "-m", "PyInstaller",
        "--name=Bibliotekarz",
        "--windowed",
        "--onedir", 
        "--clean",
        "--noconfirm",
        "--target-arch=x86_64",
        "--icon=icons/Bibliotekarz.icns",
        "--add-data=icons:icons",
        "--hidden-import=PySide6.QtCore",
        "--hidden-import=PySide6.QtWidgets",
        "--hidden-import=PySide6.QtGui",
        "--hidden-import=soundfile",
        "--hidden-import=numpy",
        "--hidden-import=numpy.core",
        "--hidden-import=numpy.core._multiarray_umath",
        "--hidden-import=pygame",
        "--hidden-import=mutagen",
        "--hidden-import=mutagen.mp3",
        "--hidden-import=mutagen.flac",
        "--hidden-import=mutagen.mp4",
        # Dodatkowe imports dla numpy stabilności
        "--collect-submodules=numpy",
        "--collect-data=numpy",
        # Wyklucz problematyczne moduły
        "--exclude-module=matplotlib",
        "--exclude-module=scipy", 
        "--exclude-module=librosa",
        "--exclude-module=sklearn",
        "main.py"
    ]
    
    print(f"🚀 Komenda: {' '.join(cmd)}")
    
    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print("✅ PyInstaller zakończony pomyślnie")
        
        # Sprawdź czy aplikacja została utworzona
        app_path = Path("dist/Bibliotekarz.app")
        if app_path.exists():
            print(f"✅ Aplikacja utworzona: {app_path}")
            
            # Sprawdź architekturę
            binary_path = app_path / "Contents/MacOS/Bibliotekarz"
            if binary_path.exists():
                arch_result = subprocess.run(
                    ["file", str(binary_path)], 
                    capture_output=True, text=True
                )
                print(f"🔍 Architektura: {arch_result.stdout.strip()}")
                
                # Sprawdź przez lipo
                lipo_result = subprocess.run(
                    ["lipo", "-info", str(binary_path)], 
                    capture_output=True, text=True
                )
                print(f"🔍 Lipo: {lipo_result.stdout.strip()}")
                
            # Stwórz README
            readme_path = app_path.parent / "README_Intel_Native.txt"
            with open(readme_path, 'w') as f:
                f.write("""Bibliotekarz V2 - Intel Mac Native (x86_64)
=============================================

Ta aplikacja została zbudowana natywnie dla Intel Mac (x86_64).

WYMAGANIA:
- macOS 10.14 Mojave lub nowszy  
- Intel processor (x86_64)
- NIE działa na Apple Silicon bez Rosetta 2

INSTALACJA:
1. Skopiuj Bibliotekarz.app do folderu Applications
2. Uruchom przez podwójne kliknięcie lub prawy klik → Otwórz

UWAGI:
- Wersja natywna dla Intel
- Optymalizowana wydajność na Intel Mac
- Nie zawiera scipy/librosa (zredukowana funkcjonalność audio)

Wersja: Intel x86_64 natywna
Środowisko: Dedykowane x86_64 virtual environment  
Data: $(date)
""")
            
            print(f"📄 Instrukcje: {readme_path}")
            return True
        else:
            print("❌ Aplikacja nie została utworzona")
            return False
            
    except subprocess.CalledProcessError as e:
        print(f"❌ Błąd PyInstaller: {e}")
        if e.stdout:
            print("STDOUT:", e.stdout[-1000:])
        if e.stderr:
            print("STDERR:", e.stderr[-1000:])
        return False

def main():
    """Główna funkcja budowania dla Intel"""
    print("🏗️ Bibliotekarz V2 - Intel x86_64 Builder")
    print("=" * 50)
    
    # Sprawdź wymagania
    if not Path("main.py").exists():
        print("❌ main.py nie znaleziony. Uruchom z folderu projektu.")
        return False
    
    # Krok 1: Stwórz środowisko
    python_exe, pip_exe = setup_intel_environment()
    if not python_exe or not pip_exe:
        print("❌ Nie udało się stworzyć środowiska Intel")
        return False
    
    # Krok 2: Zainstaluj pakiety
    if not install_intel_packages(pip_exe):
        print("❌ Nie udało się zainstalować pakietów")
        return False
    
    # Krok 3: Zbuduj aplikację
    if not build_intel_app(python_exe):
        print("❌ Nie udało się zbudować aplikacji")
        return False
    
    print("\n🎉 Budowanie Intel x86_64 zakończone pomyślnie!")
    print("📦 Aplikacja dostępna w: dist/Bibliotekarz.app")
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
