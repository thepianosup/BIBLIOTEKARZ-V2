#!/bin/bash
# Skrypt aktualizacji BIBLIOTEKARZ V2

echo "🔄 Aktualizacja BIBLIOTEKARZ V2"
echo "=============================="

# Przejdź do katalogu aplikacji
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
cd "$SCRIPT_DIR"

echo "📁 Katalog: $SCRIPT_DIR"

# Aktualizuj zależności
echo "📦 Aktualizowanie zależności..."
pip3 install -U -r requirements.txt

if [ $? -eq 0 ]; then
    echo "✅ Zależności zaktualizowane"
else
    echo "❌ Błąd podczas aktualizacji zależności"
    exit 1
fi

# Sprawdź nowe zależności
echo "🔍 Sprawdzanie nowych zależności..."

for package in pygame; do
    if python3 -c "import $package" 2>/dev/null; then
        echo "✅ $package"
    else
        echo "❌ $package - instaluję..."
        pip3 install $package
    fi
done

echo ""
echo "✅ Aktualizacja zakończona!"
echo ""
echo "🚀 Uruchom aplikację: ./run.sh"
