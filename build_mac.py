#!/usr/bin/env python3
"""
Skrypt do budowania aplikacji BibliotekarzV2 na macOS
"""

import os
import subprocess
import sys
from pathlib import Path

def build_mac_app():
    """Zbuduj aplikację na macOS używając PyInstaller"""
    
    # Sprawdź czy jesteśmy w odpowiednim folderze
    if not os.path.exists("main.py"):
        print("❌ Nie znaleziono main.py - upewnij się, że jesteś w folderze projektu")
        return False
    
    # Sprawdź czy ikona istnieje
    icon_path = "icons/Bibliotekarz.icns"
    if not os.path.exists(icon_path):
        print("⚠️ Nie znaleziono ikony - używam domyślnej")
        icon_path = None
    
    print("🔨 Rozpoczynam budowanie aplikacji Bibliotekarz...")
    
    # Podstawowe argumenty PyInstaller
    cmd = [
        "/Library/Frameworks/Python.framework/Versions/3.13/bin/pyinstaller",
        "--name=Bibliotekarz",
        "--windowed",  # Bez okna konsoli
        "--onedir",    # Folder zamiast jednego pliku (lepsze dla macOS)
        "--clean",     # Wyczyść cache
    ]
    
    # Dodaj ikonę jeśli istnieje
    if icon_path:
        cmd.extend(["--icon", icon_path])
    
    # Dodaj dane i zasoby
    data_files = [
        ("--add-data", "icons:icons"),
    ]
    
    # Sprawdź czy są inne ważne foldery
    for folder in ["resources", "assets", "data", "config"]:
        if os.path.exists(folder):
            data_files.append(("--add-data", f"{folder}:{folder}"))
            print(f"📁 Dodaję folder: {folder}")
    
    # Dodaj data files do komendy
    for flag, path in data_files:
        cmd.extend([flag, path])
    
    # Ukryj importy (zmniejsza rozmiar)
    hidden_imports = [
        "--hidden-import=PySide6.QtCore",
        "--hidden-import=PySide6.QtWidgets", 
        "--hidden-import=PySide6.QtGui",
        "--hidden-import=soundfile",
        "--hidden-import=numpy",
        "--hidden-import=scipy",
    ]
    cmd.extend(hidden_imports)
    
    # Plik główny
    cmd.append("main.py")
    
    print(f"🚀 Komenda: {' '.join(cmd)}")
    print()
    
    try:
        # Uruchom PyInstaller
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        
        print("✅ Budowanie zakończone pomyślnie!")
        print()
        
        # Sprawdź czy aplikacja została stworzona
        app_path = "dist/Bibliotekarz.app"
        if os.path.exists(app_path):
            print(f"🎉 Aplikacja gotowa: {app_path}")
            
            # Pokaż rozmiar
            size_result = subprocess.run(["du", "-sh", app_path], 
                                       capture_output=True, text=True)
            if size_result.returncode == 0:
                size = size_result.stdout.split()[0]
                print(f"📦 Rozmiar aplikacji: {size}")
            
            print()
            print("🔧 Aby uruchomić aplikację:")
            print(f"   open '{app_path}'")
            print()
            print("📁 Aby otworzyć folder z aplikacją:")
            print(f"   open dist/")
            
            return True
        else:
            print("❌ Nie znaleziono aplikacji w folderze dist/")
            return False
            
    except subprocess.CalledProcessError as e:
        print(f"❌ Błąd podczas budowania: {e}")
        print(f"Stdout: {e.stdout}")
        print(f"Stderr: {e.stderr}")
        return False
    except Exception as e:
        print(f"❌ Nieoczekiwany błąd: {e}")
        return False

def create_build_info():
    """Stwórz plik z informacjami o buildzie"""
    info_content = """# Bibliotekarz - Mac Application

## Instalacja
1. Skopiuj Bibliotekarz.app do folderu Applications
2. Uruchom aplikację

## Funkcje
- Odtwarzanie plików audio
- Funkcja Reverse
- Export z drag&drop
- Wybór kanałów (L, R, C, Ls, Rs, LFE)
- Export fragmentów

## Wymagania systemowe
- macOS 10.14 lub nowszy
- Procesor: Intel/Apple Silicon

## Kontakt
Wersja zbudowana z PyInstaller
"""
    
    with open("BUILD_INFO.md", "w", encoding="utf-8") as f:
        f.write(info_content)
    
    print("📝 Stworzono BUILD_INFO.md")

if __name__ == "__main__":
    print("🎵 Bibliotekarz - Mac App Builder")
    print("=" * 40)
    
    success = build_mac_app()
    
    if success:
        create_build_info()
        print("\n🎉 Gotowe! Aplikacja jest w folderze dist/")
    else:
        print("\n❌ Budowanie nieudane - sprawdź błędy powyżej")
        sys.exit(1)
