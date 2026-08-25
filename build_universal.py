#!/usr/bin/env python3
"""
Skrypt do budowania Universal Binary dla Bibliotekarz V2
"""
import os
import subprocess
import sys
from pathlib import Path

def build_universal_binary():
    """Zbuduj Universal Binary aplikacji"""
    print("🔨 Budowanie Universal Binary Bibliotekarz V2...")
    
    # Sprawdź czy jesteśmy w odpowiednim folderze
    if not Path("main.py").exists():
        print("❌ Błąd: main.py nie znaleziony. Uruchom z folderu projektu.")
        return False
    
    # Wyczyść poprzednie buildy
    if Path("build").exists():
        print("🧹 Czyszczenie poprzednich buildów...")
        subprocess.run(["rm", "-rf", "build"], check=True)
    if Path("dist").exists():
        subprocess.run(["rm", "-rf", "dist"], check=True)
    
    # Parametry PyInstaller dla Universal Binary
    cmd = [
        "/Library/Frameworks/Python.framework/Versions/3.13/bin/pyinstaller",
        "--name=Bibliotekarz",
        "--windowed",
        "--onedir",
        "--clean",
        "--noconfirm",
        "--target-arch=universal2",
        "--icon=icons/Bibliotekarz.icns",
        "--add-data=icons:icons",
        "--hidden-import=PySide6.QtCore",
        "--hidden-import=PySide6.QtWidgets", 
        "--hidden-import=PySide6.QtGui",
        "--hidden-import=soundfile",
        "--hidden-import=numpy",
        "--hidden-import=pygame",
        "--hidden-import=mutagen",
        "--hidden-import=mutagen.mp3",
        "--hidden-import=mutagen.flac",
        "--hidden-import=mutagen.mp4",
        # Wyłącz problematyczne biblioteki dla compatibility
        "--exclude-module=scipy",
        "--exclude-module=librosa",
        "--exclude-module=sklearn",
        "--exclude-module=matplotlib",
        # Dodaj explicit collect dla numpy
        "--collect-all=numpy",
        "--collect-submodules=numpy",
        "main.py"
    ]
    
    print(f"🚀 Komenda: {' '.join(cmd)}")
    
    try:
        # Uruchom PyInstaller
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print("✅ PyInstaller zakończony pomyślnie")
        print(result.stdout)
        
        # Sprawdź czy aplikacja została utworzona
        app_path = Path("dist/Bibliotekarz.app")
        if app_path.exists():
            print(f"✅ Aplikacja utworzona: {app_path}")
            
            # Sprawdź architekturę binarki
            binary_path = app_path / "Contents/MacOS/Bibliotekarz"
            if binary_path.exists():
                arch_result = subprocess.run(
                    ["file", str(binary_path)], 
                    capture_output=True, text=True
                )
                print(f"🔍 Architektura binarki: {arch_result.stdout.strip()}")
                
                lipo_result = subprocess.run(
                    ["lipo", "-info", str(binary_path)], 
                    capture_output=True, text=True
                )
                print(f"🔍 Lipo info: {lipo_result.stdout.strip()}")
            
            return True
        else:
            print("❌ Aplikacja nie została utworzona")
            return False
            
    except subprocess.CalledProcessError as e:
        print(f"❌ Błąd podczas budowania: {e}")
        print("STDOUT:", e.stdout)
        print("STDERR:", e.stderr)
        return False

if __name__ == "__main__":
    success = build_universal_binary()
    sys.exit(0 if success else 1)
