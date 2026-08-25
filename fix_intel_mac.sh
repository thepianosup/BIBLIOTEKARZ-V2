#!/bin/bash
# Script do naprawy aplikacji Bibliotekarz na Intel Mac

echo "🔧 Naprawa aplikacji Bibliotekarz na Intel Mac..."

# Sprawdź czy podano ścieżkę jako argument
if [ "$1" ]; then
    APP_PATH="$1"
else
    # Sprawdź w bieżącym folderze
    if [ -d "./Bibliotekarz.app" ]; then
        APP_PATH="./Bibliotekarz.app"
    elif [ -d "/Applications/Bibliotekarz.app" ]; then
        APP_PATH="/Applications/Bibliotekarz.app"
    else
        echo "❌ Aplikacja nie znaleziona!"
        echo "📁 Użyj: ./fix_intel_mac.sh /ścieżka/do/Bibliotekarz.app"
        echo "📁 Lub uruchom w folderze z Bibliotekarz.app"
        exit 1
    fi
fi

# Sprawdź czy aplikacja istnieje
if [ ! -d "$APP_PATH" ]; then
    echo "❌ Aplikacja nie znaleziona w $APP_PATH"
    exit 1
fi

echo "✅ Aplikacja znaleziona: $APP_PATH"

# Sprawdź architekturę
echo "🔍 Sprawdzanie architektury..."
file "$APP_PATH/Contents/MacOS/Bibliotekarz"

# Usuń quarantine
echo "🧹 Usuwanie quarantine..."
sudo xattr -r -d com.apple.quarantine "$APP_PATH" 2>/dev/null || echo "Quarantine już usunięte lub nie istnieje"

# Sprawdź xattr
echo "🔍 Sprawdzanie xattr..."
xattr "$APP_PATH"

# Podpisz aplikację
echo "✍️ Podpisywanie aplikacji..."
codesign --force --deep --sign - "$APP_PATH"

# Sprawdź podpis
echo "🔍 Sprawdzanie podpisu..."
codesign -dv "$APP_PATH" 2>&1

# Sprawdź uprawnienia
echo "🔍 Sprawdzanie uprawnień..."
ls -la "$APP_PATH/Contents/MacOS/Bibliotekarz"

# Nadaj uprawnienia wykonywania
echo "🔧 Nadawanie uprawnień wykonywania..."
chmod +x "$APP_PATH/Contents/MacOS/Bibliotekarz"

echo "✅ Naprawa zakończona!"
echo ""
echo "🚀 Spróbuj uruchomić aplikację przez:"
echo "1. Finder -> Applications -> Bibliotekarz (podwójne kliknięcie)"
echo "2. Prawy klik -> Otwórz"
echo "3. Terminal: $APP_PATH/Contents/MacOS/Bibliotekarz"
echo ""
echo "📋 Jeśli nadal nie działa, uruchom w terminalu i skopiuj błędy:"
echo "$APP_PATH/Contents/MacOS/Bibliotekarz"
