# BIBLIOTEKARZ V2

Program do zarządzania bibliotekami audio na macOS: importowanie i porządkowanie dźwięków,
wyszukiwanie, odsłuch, playlisty, praca z Pro Tools (spot / preview) oraz tryb montażu.

**Repozytorium (backup na GitHubie):** <https://github.com/thepianosup/BIBLIOTEKARZ-V2>

Ten plik zawiera wszystkie informacje potrzebne do odtworzenia programu po sklonowaniu
z GitHuba — łącznie z listą rzeczy, których NIE ma w repozytorium i które trzeba zabezpieczyć
samodzielnie przed usunięciem projektu z dysku (patrz sekcja 10).

---

## 1. Do czego służy program

BIBLIOTEKARZ V2 to menedżer bibliotek dźwiękowych (efekty, odgłosy, sample, muzyka).

- Importujesz foldery z plikami audio — program skanuje je i zapamiętuje.
- Przeglądasz bibliotekę, filtrujesz i wyszukujesz dźwięki.
- Odsłuchujesz pliki i widzisz ich falę dźwiękową (waveform).
- Zaznaczasz fragment, wybierasz kanał, odwracasz plik (REVERSE).
- Wrzucasz dźwięki do Pro Tools: spot pod kursorem edycyjnym i preview przez wyjścia Pro Tools.
- Budujesz montaż na timeline (tryb montażu) i wysyłasz go do sesji Pro Tools.

Program działa samodzielnie — Pro Tools jest potrzebny tylko do funkcji spot / preview / sync.

## 2. Funkcje — skrót

| Funkcja | Opis |
|---|---|
| Import folderów | Wiele folderów naraz, skanowanie z paskiem postępu, możliwość anulowania |
| Obsługiwane formaty | MP3, WAV, FLAC, AAC, M4A, M4P, OGG/OPUS, WMA, AIFF, AU, 3GP |
| Metadane | Odczyt danych z plików (m.in. artysta, album); kolumny do konfiguracji |
| Wyszukiwanie | Po nazwie i metadanych, na żywo; filtrowanie po folderze i playliście |
| Filtry zaawansowane | Prawy panel filtrów (zakresy, sekcje) — konfigurowalny |
| Playlisty | Tworzenie, zmiana nazwy, usuwanie, przeciąganie plików |
| Odtwarzacz | Play/Pause/Stop, głośność, autoplay, wybór wyjścia audio |
| Waveform | Klik = skok, przeciągnięcie = zaznaczenie, scroll = zoom, kolory = głośność |
| REVERSE | Odwrócenie całego pliku (odtwarzanie i eksport) |
| Wybór kanału | ALL / L / R / C / Ls / Rs / LFE |
| Drag & drop do DAW | Przycisk DRAG na fali — przeciągnij wybrany kanał/fragment do DAW |
| Pro Tools: Spot | Klawisz `S` — wstawienie pliku na timeline Pro Tools pod kursorem |
| Pro Tools: Preview | Klawisz `P` — odsłuch przez wyjścia Pro Tools; `Shift+P` stop |
| Pro Tools: Wyślij ścieżkę | `Cmd+Shift+S` — ścieżka do schowka + aktywacja okna Pro Tools |
| Tryb montażu | `Cmd+M` — timeline z klipami, markerami i podglądem wideo; wysyłka do Pro Tools |
| Ustawienia biblioteki | `Cmd+,` — wybór kolumn i opcji panelu filtrów |

## 3. Wymagania

- **System:** macOS (Apple Silicon lub Intel)
- **Python:** 3.8 lub nowszy
- **Biblioteki:** z pliku `requirements.txt`
  (PySide6, mutagen, librosa, soundfile, matplotlib, numpy, pygame, grpcio, grpcio-tools)
- **Opcjonalnie:** `sounddevice` — pełna lista urządzeń wyjściowych audio
- **Pro Tools:** tylko do integracji. Program łączy się przez PTSL (gRPC, `localhost:31416`).
  Testowana wersja: Pro Tools 2025.10. Bez uruchomionego Pro Tools program działa normalnie,
  tylko funkcje spot / preview / sync są niedostępne.

## 4. Instalacja od zera (po sklonowaniu z GitHuba)

```bash
git clone https://github.com/thepianosup/BIBLIOTEKARZ-V2.git
cd BIBLIOTEKARZ-V2

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt

# opcjonalnie (pełna lista urządzeń audio):
pip install sounddevice
```

## 5. Uruchomienie

```bash
./run.sh
```

albo bezpośrednio:

```bash
source .venv/bin/activate
python3 main.py
```

- `run.sh` — sprawdza zależności i proponuje ich instalację, a potem uruchamia program.
- `update.sh` — aktualizuje biblioteki do najnowszych wersji.

## 6. Pierwsze kroki

1. **Importuj foldery** — kliknij „Import" w lewym panelu (albo `Cmd+Shift+I`) i wybierz
   foldery z plikami audio. Program przeskanuje je i doda do biblioteki.
2. **Przeglądaj** — klikaj foldery w lewym panelu, aby filtrować listę plików.
3. **Szukaj** — wpisz tekst w polu „Szukaj" u góry (szuka w nazwach i metadanych).
4. **Odsłuchaj** — kliknij plik na liście (autoplay) albo naciśnij `Enter`.
5. **Wrzuć do Pro Tools** — zaznacz plik i naciśnij `S`.

## 7. Obsługa programu

### 7.1 Import i biblioteka

- Przycisk **Import** (lub `Cmd+Shift+I`) — wybierz jeden lub kilka folderów.
- Skanowanie pokazuje okno postępu; można je w każdej chwili anulować.
- Lista zaimportowanych folderów jest zapamiętywana między uruchomieniami.
- Prawy klik na folderze → **Usuń z biblioteki** (usuwa folder z listy, nie z dysku).
- Foldery można też przeciągnąć na lewy panel, aby je zaimportować.

### 7.2 Wyszukiwanie i filtry

- Pole **Szukaj** filtruje listę po nazwie pliku i metadanych (filtr działa po chwili od wpisania).
- Kliknięcie folderu lub playlisty w lewym panelu zawęża listę do nich.
- Prawy panel **filtrów zaawansowanych** pozwala ustawiać zakresy i sekcje filtrowania.
- Prawy klik na pliku → **Znajdź podobne** — wyszukuje pliki o zbliżonych cechach.

### 7.3 Odtwarzacz i fala dźwiękowa

- **Play / Pause / Stop**, suwak głośności oraz wybór **wyjścia audio** (z przyciskiem odświeżania).
- **Auto Play** — gdy zaznaczysz plik na liście, program od razu go odtwarza.
- Podwójne kliknięcie pliku zawsze uruchamia odtwarzanie.
- Na fali dźwiękowej:
  - **klik** — przejście do wybranej pozycji,
  - **przeciągnięcie** — zaznaczenie fragmentu,
  - **scroll** — przybliżenie / oddalenie,
  - **podwójne kliknięcie** — reset przybliżenia,
  - **kolory** — pokazują poziom głośności (głośniejsze fragmenty są cieplejsze kolorystycznie).

### 7.4 Tryb REVERSE

Przycisk **REVERSE** w panelu odtwarzacza odwraca cały plik (działa jak przełącznik).
Odwrócenie obejmuje odsłuch oraz to, co wysyłasz do Pro Tools lub przeciągasz do DAW.

### 7.5 Wybór kanału i przeciąganie do DAW

- Przyciski kanałów: **ALL / L / R / C / Ls / Rs / LFE**.
  Wybrany kanał wpływa na podgląd fali oraz na przygotowanie pliku do eksportu.
  Jeśli plik nie ma danego kanału, zobaczysz o tym komunikat na fali.
- **DRAG** — przycisk w prawym dolnym rogu fali. Przeciągnij go do okna DAW,
  a program przygotuje tymczasowy plik WAV (z wybranym kanałem i / lub zaznaczonym fragmentem).
- Pliki z listy środkowej też można przeciągać bezpośrednio do DAW.

### 7.6 Playlisty

- **Nowa** — tworzy playlistę (podaj nazwę).
- Przeciągnij pliki z listy na playlistę, aby je dodać.
- Kliknięcie playlisty filtruje listę plików.
- Prawy klik: zmiana nazwy, usunięcie playlisty, usunięcie plików z playlisty.
- Playlisty zapisują się w pliku `playlists.json` w katalogu programu.

### 7.7 Ustawienia biblioteki

`Cmd+,` (menu Narzędzia → Ustawienia biblioteki) otwiera okno, w którym można:

- wybrać widoczne **kolumny** tabeli plików,
- włączyć / wyłączyć **prawy panel filtrów** i jego sekcje,
- włączyć podpowiedzi zakresów, kompaktowy układ, zachowanie zakresu przy „Znajdź podobne".

### 7.8 Współpraca z Pro Tools

Program łączy się z Pro Tools przez **PTSL (gRPC)** na `localhost:31416`.
Pro Tools musi być uruchomiony.

- `S` — **Spot**: wstawia zaznaczony plik na timeline Pro Tools pod kursorem edycyjnym.
  Uwzględnia zaznaczony fragment fali, wybrany kanał i tryb REVERSE.
  Program tworzy nową ścieżkę — opcja „Spot→Istniejący ślad" jest widoczna w interfejsie,
  ale PTSL nie obsługuje wstawiania na wskazany istniejący ślad.
- `P` — **Preview**: odsłuch pliku przez wyjścia Pro Tools (np. HD OMNI). `Shift+P` zatrzymuje.
- `Cmd+Shift+S` — **Wyślij do Pro Tools**: kopiuje ścieżkę pliku do schowka i aktywuje okno Pro Tools.
- Program odczytuje też informacje z sesji (markery, wideo, timecode) — używane w trybie montażu.

### 7.9 Tryb montażu (`Cmd+M`)

Otwiera osobne, zmaksymalizowane okno do budowania aranżacji:

- **Biblioteka audio (prawa strona)** — wyszukiwanie, filtry i przeciąganie plików na timeline.
- **Timeline** — ścieżki i klipy; klipy można przesuwać, przycinać, wyciszać, ustawiać głośność
  oraz fade in / fade out.
- **Panel markerów** — znaczniki pobierane z sesji Pro Tools.
- **Okno wideo** — podgląd wideo sesji Pro Tools (przycisk 🎬 Wideo).
- **Pasek narzędzi:** 🔄 Sync z PT, 🔍 Pokaż wszystko, 🎬 Wideo, 📤 Wyślij do Pro Tools, ✕ Zamknij.
- **📤 Wyślij do Pro Tools** — tworzy ścieżki w sesji Pro Tools i wkłada na nie klipy
  z timeline (pliki stereo mogą zostać rozdzielone na dwie ścieżki: L i R).

> Uwaga: tryb montażu nie zapisuje projektu do pliku — po zamknięciu okna aranżacja przepada.
> Do sesji Pro Tools trafiają gotowe klipy, więc efekt pracy zachowasz w Pro Tools.

## 8. Skróty klawiszowe

### Główne okno

| Skrót | Akcja |
|---|---|
| `Cmd+Shift+I` | Import folderów |
| `Enter` | Odtwórz zaznaczony plik |
| `Spacja` | Play / Pause |
| `←` / `→` / `↑` / `↓` | Poprzedni / następny plik na liście |
| `S` | Spot do Pro Tools |
| `P` | Preview w Pro Tools |
| `Shift+P` | Zatrzymaj preview |
| `Cmd+Shift+S` | Wyślij ścieżkę do Pro Tools (schowek + aktywacja okna) |
| `Cmd+M` | Tryb montażu |
| `Cmd+,` | Ustawienia biblioteki |
| `Cmd+Q` | Zamknij program |

### Tryb montażu

| Skrót | Akcja |
|---|---|
| `Cmd+←` | Dodaj zaznaczony plik z biblioteki na timeline |
| `Cmd+Alt+S` | Wstaw zaznaczenie lub cały plik na wybraną ścieżkę |
| `R` / `T` | Zmiana przybliżenia timeline |

## 9. Gdzie program zapisuje dane

| Co | Gdzie |
|---|---|
| Baza biblioteki (cache plików) | `~/Library/Application Support/BibliotekarzV2/audio_library.json` |
| Lista zaimportowanych folderów | `~/Library/Application Support/BibliotekarzV2/imported_folders.json` |
| Playlisty | `playlists.json` w katalogu programu |
| Ustawienia interfejsu (okna, kolumny) | QSettings (macOS: `~/Library/Preferences`) |
| Konfiguracja domyślna | `config.json` w katalogu programu (dołączany do builda) |

Bazę biblioteki można w każdej chwili odbudować — wystarczy ponownie zaimportować foldery.

## 10. Backup na GitHub — co jest w repozytorium, a czego nie ma

### 10.1 Co wchodzi do repozytorium (backup)

Kod źródłowy (`main.py`, `src/`), skrypty budowania (`build_*.py`, `*.spec`), ikony (`icons/`),
`config.json`, `requirements.txt`, `run.sh`, `update.sh`, dokumentacja oraz gotowe moduły
protobuf PTSL (`src/core/ptsl_generated/`) potrzebne do łączności z Pro Tools.

### 10.2 Czego NIE ma w repozytorium (wykluczone przez `.gitignore`)

| Wykluczone | Jak odtworzyć |
|---|---|
| `.venv/` (~2 GB) | `python3 -m venv .venv` + `pip install -r requirements.txt` |
| `build/`, `dist/`, `intel_build/` | `python3 build_arm.py` (wymaga `pip install pyinstaller`) |
| `PTSL_SDK_CPP.../` (81 MB, SDK Avid) | pobrać ze strony Avid dla deweloperów — potrzebne tylko do regeneracji protobuf |
| `PLIKI AUDIO/`, `test*.wav` | pliki testowe — nie są potrzebne; Twoja biblioteka audio leży poza projektem |
| `playlists.json` | **skopiuj go ręcznie, jeśli chcesz zachować playlisty** |
| `imported_folders.json` (w katalogu programu) | lista folderów odtworzy się przy ponownym imporcie |
| skrypty `debug_*.py`, `test_*.py`, `auto_test_*.py`, `*.bak`, logi | niepotrzebne |
| `.DS_Store`, `*.dmg`, pliki tymczasowe | generowane automatycznie |

### 10.3 Ważne: dane poza projektem

Poza katalogiem projektu (i poza GitHubem) znajdują się:

- `~/Library/Application Support/BibliotekarzV2/audio_library.json` — cache biblioteki,
- `~/Library/Application Support/BibliotekarzV2/imported_folders.json` — lista folderów.

Te pliki **nie zostaną usunięte razem z projektem** — siedzą w bibliotece użytkownika.
Po ponownym imporcie folderów biblioteka odbuduje się sama.

### 10.4 Checklista przed usunięciem projektu z dysku

1. **Wypchnij zmiany na GitHub** — w katalogu projektu:
   ```bash
   git status
   git add -A
   git commit -m "Aktualizacja przed backupem"
   git push
   ```
2. **Playlisty:** jeśli `playlists.json` zawiera Twoje playlisty — skopiuj ten plik
   np. na Pulpit (nie ma go w backupie na GitHubie).
3. **Biblioteka (opcjonalnie):** możesz skopiować folder
   `~/Library/Application Support/BibliotekarzV2/` — bez tego biblioteka odbuduje się
   po ponownym imporcie folderów.
4. **SDK Pro Tools (opcjonalnie):** folder `PTSL_SDK_CPP.../` zostanie usunięty razem
   z projektem. Do codziennej pracy nie jest potrzebny; pobierz go ponownie z Avid tylko
   wtedy, gdy będziesz regenerować pliki protobuf.
5. **Pliki audio** — Twoja biblioteka dźwięków nie leży w katalogu projektu,
   więc usunięcie projektu jej nie skasuje.
6. Usuń katalog projektu.

### 10.5 Odtworzenie projektu po sklonowaniu z GitHuba

1. `git clone https://github.com/thepianosup/BIBLIOTEKARZ-V2.git`
2. `cd BIBLIOTEKARZ-V2`
3. `python3 -m venv .venv && source .venv/bin/activate`
4. `pip install -r requirements.txt`
5. (opcjonalnie) wklej z powrotem skopiowany `playlists.json`
6. `./run.sh` lub `python3 main.py`
7. Kliknij **Import** i wybierz swoje foldery audio — biblioteka się odbuduje.
8. Do pracy z Pro Tools: uruchom Pro Tools przed użyciem klawiszy `S` / `P`.

## 11. Budowanie aplikacji .app (opcjonalnie)

```bash
pip install pyinstaller
python3 build_arm.py
```

- Efekt: `dist/Bibliotekarz.app` (Apple Silicon). Skrypt pokazuje rozmiar aplikacji,
  a na końcu proponuje utworzenie pliku DMG.
- Aplikacja nie jest podpisana certyfikatem — przy pierwszym uruchomieniu macOS może
  zablokować start; wtedy kliknij prawym przyciskiem → **Otwórz**.
- Dla innych architektur w katalogu są starsze skrypty: `build_mac.py`, `build_intel.py`,
  `build_intel_complete.py`, `build_rosetta.py`, `build_universal.py` oraz `package_intel.py`
  i `fix_intel_mac.sh`.
- Ikony aplikacji: katalog `icons/`. Plik spec dla ARM: `Bibliotekarz_ARM.spec`.

## 12. Rozwiązywanie problemów

| Problem | Rozwiązanie |
|---|---|
| Brak dźwięku | Sprawdź wybór wyjścia audio i głośność. Test: `python3 -c "import pygame; pygame.mixer.init(); print('Audio OK')"` |
| Brakujące biblioteki | `./update.sh` lub `pip install -r requirements.txt` |
| Pro Tools się nie łączy | Uruchom Pro Tools; sprawdź, czy wersja obsługuje PTSL; port `31416`. Sprawdź, czy istnieją pliki `src/core/ptsl_generated/PTSL_pb2.py` i `PTSL_pb2_grpc.py` |
| AppleScript / automatyzacja | System Settings → Privacy & Security → Automation → zezwól Terminalowi / Pythonowi sterować Pro Tools |
| Import nie widzi plików | Sprawdź uprawnienia dostępu do folderów (Privacy & Security → Files and Folders / Full Disk Access) |
| Lista urządzeń audio uboga | `pip install sounddevice` i kliknij 🔄 przy liście wyjść |
| Wolny import dużych folderów | Poczekaj lub anuluj w oknie postępu; import można wznowić później |

## 13. Struktura projektu

```
BIBLIOTEKARZ V2/
├── main.py                     # punkt startowy programu
├── config.json                 # konfiguracja domyślna
├── requirements.txt            # biblioteki potrzebne do działania
├── run.sh / update.sh          # uruchamianie i aktualizacja zależności
├── build_arm.py (+ build_*.py) # skrypty budowania aplikacji .app
├── Bibliotekarz_ARM.spec       # spec PyInstallera (Apple Silicon)
├── icons/                      # ikony aplikacji
└── src/
    ├── main_window.py          # główne okno
    ├── widgets/                # interfejs: panele, tabela, waveform, tryb montażu
    └── core/                   # logika: biblioteka, playlisty, odtwarzacz, Pro Tools
        └── ptsl_generated/     # moduły protobuf do łączności z Pro Tools
```

---

Projekt użytku własnego. Wersja aplikacji: 2.0.0.
