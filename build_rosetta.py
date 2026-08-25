#!/usr/bin/env python3
"""
Skrypt do budowania aplikacji Bibliotekarz V2 z obsługą Intel Mac przez Rosetta
"""
import os
import subprocess
import sys
from pathlib import Path

def build_rosetta_compatible():
    """Zbuduj aplikację ARM64 kompatybilną z Intel Mac przez Rosetta"""
    print("🔨 Budowanie aplikacji ARM64 z obsługą Rosetta...")
    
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
    
    # Parametry PyInstaller - standardowy ARM64 build
    cmd = [
        "/Library/Frameworks/Python.framework/Versions/3.13/bin/pyinstaller",
        "--name=Bibliotekarz",
        "--windowed",
        "--onedir",
        "--clean",
        "--noconfirm",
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
        # Uruchom PyInstaller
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
            
            # Dodaj informację o kompatybilności z Rosetta w Info.plist
            info_plist_path = app_path / "Contents/Info.plist"
            if info_plist_path.exists():
                print("📝 Modyfikowanie Info.plist dla kompatybilności z Rosetta...")
                
                # Wczytaj Info.plist
                with open(info_plist_path, 'r') as f:
                    plist_content = f.read()
                
                # Dodaj LSRequiresNativeExecution = false (pozwala na Rosetta)
                if "LSRequiresNativeExecution" not in plist_content:
                    # Znajdź miejsce przed zamykającym </dict>
                    insertion_point = plist_content.rfind("</dict>")
                    if insertion_point != -1:
                        rosetta_entry = """	<key>LSRequiresNativeExecution</key>
	<false/>
	<key>LSMinimumSystemVersion</key>
	<string>11.0</string>
"""
                        new_content = (plist_content[:insertion_point] + 
                                     rosetta_entry + 
                                     plist_content[insertion_point:])
                        
                        with open(info_plist_path, 'w') as f:
                            f.write(new_content)
                        
                        print("✅ Info.plist zaktualizowany dla kompatybilności z Rosetta")
            
            # Stwórz informacyjny plik README
            readme_path = app_path.parent / "README_Intel_Mac.txt"
            with open(readme_path, 'w') as f:
                f.write("""Bibliotekarz V2 - Intel Mac Compatibility
==========================================

Ta aplikacja została zbudowana dla Apple Silicon (ARM64), ale może być uruchomiona 
na Intel Mac przez Rosetta 2.

WYMAGANIA DLA INTEL MAC:
- macOS 11.0 Big Sur lub nowszy
- Rosetta 2 zainstalowane

INSTALACJA ROSETTA 2 (jeśli nie jest zainstalowane):
Otwórz Terminal i uruchom:
sudo softwareupdate --install-rosetta

URUCHOMIENIE:
1. Skopiuj Bibliotekarz.app do folderu Applications
2. Kliknij prawym przyciskiem na aplikację
3. Wybierz "Otwórz" z menu kontekstowego
4. Potwierdź uruchomienie aplikacji z nieznanego developera (pierwszy raz)

Aplikacja będzie działać przez Rosetta 2 na Intel Mac.

Wersja: ARM64 z kompatybilnością Rosetta
Data: $(date)
""")
            
            print(f"📄 Utworzono instrukcje: {readme_path}")
            
            return True
        else:
            print("❌ Aplikacja nie została utworzona")
            return False
            
    except subprocess.CalledProcessError as e:
        print(f"❌ Błąd podczas budowania: {e}")
        print("STDERR:", e.stderr)
        return False

if __name__ == "__main__":
    success = build_rosetta_compatible()
    sys.exit(0 if success else 1)
