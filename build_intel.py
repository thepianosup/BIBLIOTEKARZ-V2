#!/usr/bin/env python3
"""
Skrypt do budowania aplikacji Bibliotekarz V2 dla Intel Mac (x86_64)
"""
import os
import subprocess
import sys
from pathlib import Path

def build_intel_x64():
    """Zbuduj aplikację x86_64 dla Intel Mac"""
    print("🔨 Budowanie aplikacji x86_64 dla Intel Mac...")
    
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
    
    # Uruchom PyInstaller w trybie x86_64
    cmd = [
        "arch", "-x86_64",  # Wymuś architekturę Intel x86_64
        "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3",
        "-m", "PyInstaller",
        "--name=Bibliotekarz",
        "--windowed", 
        "--onedir",
        "--clean",
        "--noconfirm",
        "--target-arch=x86_64",  # Explicit target architecture
        "--icon=icons/Bibliotekarz.icns",
        "--add-data=icons:icons",
        "--hidden-import=PySide6.QtCore",
        "--hidden-import=PySide6.QtWidgets",
        "--hidden-import=PySide6.QtGui", 
        "--hidden-import=soundfile",
        "--hidden-import=numpy",
        "main.py"
    ]
    
    print(f"🚀 Komenda: {' '.join(cmd)}")
    
    try:
        # Uruchom PyInstaller w trybie Intel
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print("✅ PyInstaller zakończony pomyślnie")
        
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
                
                # Sprawdź przez lipo
                lipo_result = subprocess.run(
                    ["lipo", "-info", str(binary_path)], 
                    capture_output=True, text=True
                )
                print(f"🔍 Lipo info: {lipo_result.stdout.strip()}")
            
            # Stwórz informacyjny plik README
            readme_path = app_path.parent / "README_Intel_x64.txt"
            with open(readme_path, 'w') as f:
                f.write("""Bibliotekarz V2 - Intel Mac (x86_64)
=======================================

Ta aplikacja została zbudowana specjalnie dla Intel Mac (x86_64).

WYMAGANIA:
- macOS 10.14 Mojave lub nowszy
- Intel processor (x86_64)
- Nie wymaga Rosetta 2

INSTALACJA:
1. Skopiuj Bibliotekarz.app do folderu Applications
2. Kliknij prawym przyciskiem na aplikację
3. Wybierz "Otwórz" z menu kontekstowego
4. Potwierdź uruchomienie aplikacji z nieznanego developera (pierwszy raz)

UWAGA:
Ta wersja NIE będzie działać na Apple Silicon Mac bez Rosetta 2.

Wersja: Intel x86_64 natywna
Data kompilacji: $(date)
""")
            
            print(f"📄 Utworzono instrukcje: {readme_path}")
            
            return True
        else:
            print("❌ Aplikacja nie została utworzona")
            return False
            
    except subprocess.CalledProcessError as e:
        print(f"❌ Błąd podczas budowania: {e}")
        if e.stdout:
            print("STDOUT:", e.stdout[-2000:])  # Ostatnie 2000 znaków
        if e.stderr:
            print("STDERR:", e.stderr[-2000:])  # Ostatnie 2000 znaków
        return False

if __name__ == "__main__":
    success = build_intel_x64()
    sys.exit(0 if success else 1)
