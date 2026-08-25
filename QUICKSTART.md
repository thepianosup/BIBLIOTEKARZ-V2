# 🎵 BIBLIOTEKARZ V2 - Quick Start Guide

## ✨ Zmiany w najnowszej wersji:

### 🎨 **1. Minimalistyczny Design**
- ❌ Usunięto emotikony i ikony
- ✅ Prosty, czytelny interfejs w stylu modułowym
- ✅ Subtelne kolory i cienie
- ✅ Jednolite przyciski z hover effects

### 🎧 **2. Prawdziwy Odtwarzacz Audio**
- ✅ Dodano pygame dla rzeczywistego odtwarzania
- ✅ Obsługa formatów: MP3, WAV, OGG, FLAC
- ✅ Kontrola głośności działa
- ✅ Play/Pause/Stop z prawdziwym audio
- ✅ Automatyczne wykrywanie końca utworu

### 📁 **3. Lepszy Import Folderów**
- ✅ Import wielu folderów na raz (przez AppleScript)
- ✅ Intuicyjny dialog wyboru
- ✅ Fallback do standardowego dialogu

### 🔗 **4. Naprawiona Integracja z Pro Tools**
- ✅ Pro Tools staje się aktywne okno
- ✅ Ścieżka kopiowana do schowka
- ✅ Powiadomienie systemowe
- ✅ Fallback gdy Pro Tools nie jest zainstalowany

## 🚀 Szybki Start:

```bash
# Aktualizuj zależności
./update.sh

# Uruchom aplikację
./run.sh
```

## 🎯 Jak Używać:

### **Import Muzyki:**
1. Kliknij "Import" w panelu folderów
2. Wybieraj foldery (jeden po drugim, Anuluj aby skończyć)
3. Aplikacja przeskanuje pliki automatycznie

### **Odtwarzanie:**
1. Wybierz plik z listy środkowej
2. Naciśnij ▶ lub Enter
3. Używaj strzałek ← → do nawigacji
4. Ustaw głośność suwakiem u góry

### **Playlisty:**
1. Kliknij "Nowa" w sekcji playlist
2. Przeciągnij pliki z listy środkowej
3. Kliknij na playlistę aby filtrować

### **Pro Tools:**
1. Wybierz plik audio
2. Naciśnij **Cmd+Shift+S**
3. Pro Tools stanie się aktywne
4. Ścieżka będzie w schowku

## ⌨️ Skróty:

| Klawisz | Akcja |
|---------|-------|
| **Spacja** | Play/Pause |
| **Enter** | Odtwórz wybrany |
| **← →** | Poprzedni/Następny |
| **Cmd+Shift+S** | Do Pro Tools |
| **Cmd+O** | Import folderów |

## 🐛 Rozwiązywanie Problemów:

### **Brak dźwięku:**
```bash
# Sprawdź pygame
python3 -c "import pygame; pygame.mixer.init(); print('Audio OK')"
```

### **Błędy Pro Tools:**
- Upewnij się że Pro Tools jest zainstalowany
- Sprawdź uprawnienia AppleScript w System Preferences

### **Błędy importu:**
- Sprawdź uprawnienia dostępu do folderów
- Uruchom z Terminal dla debugowania

## 📝 Zmiany Techniczne:

- **Dodano:** `pygame` dla audio
- **Dodano:** `RealAudioPlayer` klasa
- **Zmieniono:** Minimalistyczne style CSS
- **Naprawiono:** AppleScript dla Pro Tools
- **Ulepszono:** Import wielu folderów

---

**Wszystko działa!** 🎉 Ciesz się zarządzaniem biblioteką audio!
