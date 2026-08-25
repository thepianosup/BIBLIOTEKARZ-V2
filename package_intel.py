#!/usr/bin/env python3
"""
Skrypt do pakowania aplikacji Intel Bibliotekarz V2 do przesłania
"""
import os
import subprocess
import sys
from pathlib import Path
from datetime import datetime

def package_intel_app():
    """Spakuj aplikację Intel do archiwum ZIP"""
    print("📦 Pakowanie aplikacji Intel Bibliotekarz V2...")
    
    app_path = Path("dist/Bibliotekarz.app")
    if not app_path.exists():
        print("❌ Aplikacja nie znaleziona. Uruchom najpierw build_intel_complete.py")
        return False
    
    # Nazwa archiwum z datą
    date_str = datetime.now().strftime("%Y%m%d_%H%M")
    zip_name = f"Bibliotekarz_V2_Intel_x64_{date_str}.zip"
    
    print(f"📁 Tworzenie archiwum: {zip_name}")
    
    # Przejdź do folderu dist
    original_dir = os.getcwd()
    os.chdir("dist")
    
    try:
        # Stwórz archiwum ZIP
        cmd = ["zip", "-r", f"../{zip_name}", "Bibliotekarz.app", "README_Intel_Native.txt"]
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        
        print("✅ Archiwum utworzone pomyślnie")
        
        # Wróć do głównego folderu
        os.chdir(original_dir)
        
        # Sprawdź rozmiar archiwum
        zip_path = Path(zip_name)
        if zip_path.exists():
            size_mb = zip_path.stat().st_size / (1024 * 1024)
            print(f"📊 Rozmiar archiwum: {size_mb:.1f} MB")
            print(f"📦 Gotowe do przesłania: {zip_path.absolute()}")
            
            # Instrukcje dla użytkownika
            print("\n📋 INSTRUKCJE DLA INTEL MAC:")
            print("1. Prześlij archiwum na Intel Mac")
            print("2. Rozpakuj archiwum")
            print("3. Skopiuj Bibliotekarz.app do Applications")
            print("4. Uruchom przez prawy klik → Otwórz")
            print("\n⚠️  UWAGA: Ta wersja działa TYLKO na Intel Mac!")
            
            return True
        else:
            print("❌ Nie znaleziono utworzonego archiwum")
            return False
            
    except subprocess.CalledProcessError as e:
        print(f"❌ Błąd tworzenia archiwum: {e}")
        return False
    finally:
        os.chdir(original_dir)

if __name__ == "__main__":
    success = package_intel_app()
    sys.exit(0 if success else 1)
