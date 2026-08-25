#!/bin/bash
# Skrypt startowy dla BIBLIOTEKARZ V2

echo "🎵 BIBLIOTEKARZ V2 - Audio Library Manager"
echo "=========================================="

# Sprawdź czy Python jest zainstalowany
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 nie jest zainstalowany"
    exit 1
fi

# Przejdź do katalogu aplikacji
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
cd "$SCRIPT_DIR"

echo "📁 Katalog aplikacji: $SCRIPT_DIR"

# Sprawdź czy zależności są zainstalowane
echo "🔍 Sprawdzanie zależności..."

MISSING_DEPS=0

for package in PySide6 mutagen librosa soundfile matplotlib numpy; do
    if python3 -c "import $package" 2>/dev/null; then
        echo "✅ $package"
    else
        echo "❌ $package - brak"
        MISSING_DEPS=1
    fi
done

# Zainstaluj brakujące zależności
if [ $MISSING_DEPS -eq 1 ]; then
    echo ""
    echo "⚠️  Niektóre zależności nie są zainstalowane."
    echo "Czy chcesz je zainstalować teraz? (y/n)"
    read -r response
    
    if [[ "$response" =~ ^[Yy]$ ]]; then
        echo "📦 Instalowanie zależności..."
        pip3 install -r requirements.txt
        
        if [ $? -eq 0 ]; then
            echo "✅ Zależności zainstalowane pomyślnie"
        else
            echo "❌ Błąd podczas instalacji zależności"
            exit 1
        fi
    else
        echo "⚠️  Aplikacja może nie działać poprawnie bez wszystkich zależności"
    fi
fi

echo ""
echo "🚀 Uruchamianie BIBLIOTEKARZ V2..."
echo ""

# Uruchom aplikację
python3 main.py

echo ""
echo "👋 BIBLIOTEKARZ V2 zakończony"
