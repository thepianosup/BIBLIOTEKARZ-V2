# Debugging Intel Mac - Bibliotekarz nie uruchamia się

## Kroki debugowania:

### 1. Sprawdź w Terminal na Intel Mac:
```bash
# Przejdź do katalogu z aplikacją
cd /Applications

# Sprawdź uprawnienia
ls -la Bibliotekarz.app

# Spróbuj uruchomić przez terminal
./Bibliotekarz.app/Contents/MacOS/Bibliotekarz

# Sprawdź architekturę
file Bibliotekarz.app/Contents/MacOS/Bibliotekarz
```

### 2. Sprawdź logi systemowe:
```bash
# Console.app -> Device -> Intel Mac -> Log Reports
# Szukaj błędów związanych z "Bibliotekarz"

# Lub w terminalu:
log show --predicate 'subsystem contains "com.apple.quarantine"' --info --last 10m
```

### 3. Usuń quarantine:
```bash
# Usuń kwarantannę
sudo xattr -r -d com.apple.quarantine /Applications/Bibliotekarz.app

# Sprawdź czy zostało usunięte
xattr /Applications/Bibliotekarz.app
```

### 4. Spróbuj podpisać aplikację:
```bash
# Self-sign aplikacji
codesign --force --deep --sign - /Applications/Bibliotekarz.app

# Sprawdź podpis
codesign -dv /Applications/Bibliotekarz.app
```

### 5. Sprawdź System Preferences:
- Security & Privacy -> General
- Czy jest komunikat o blokadzie aplikacji?

## Prawdopodobne przyczyny:
1. **Gatekeeper** blokuje aplikację
2. **Quarantine** na pobranym pliku
3. **Brak podpisu cyfrowego**
4. **Błędne uprawnienia**
5. **Brakujące biblioteki systemowe**

## Rozwiązania:
1. Usuń quarantine: `sudo xattr -r -d com.apple.quarantine`
2. Podpisz aplikację: `codesign --force --deep --sign -`
3. Uruchom przez terminal dla debugowania
4. Sprawdź Console.app dla szczegółowych błędów
