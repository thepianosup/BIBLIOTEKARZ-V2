# BIBLIOTEKARZ V2

Program do zarządzania bibliotekami audio na macOS.

## Do czego służy ten program?

Bibliotekarz to aplikacja, która pomaga uporządkować pliki dźwiękowe (np. odgłosy, efekty dźwiękowe, muzykę) w jednym miejscu. Dzięki niej możesz:

- przeglądać całą swoją bibliotekę audio w jednym oknie,
- szybko znaleźć odpowiedni plik (po nazwie, artyście, albumie lub innych danych),
- tworzyć playlisty i dodawać do nich utwory,
- odtwarzać dźwięki bezpośrednio w programie,
- wysyłać wybrane pliki do Pro Tools.

## Jak uruchomić program?

W katalogu projektu otwórz terminal i wpisz:

```bash
python3 main.py
```

Możesz też użyć gotowego skryptu:

```bash
./run.sh
```

Program działa na systemie macOS z zainstalowanym Pythonem 3.8 lub nowszym.

## Pierwsze kroki

1. **Importuj swoją muzykę** – kliknij przycisk „Import" i wybierz foldery z plikami audio. Program sam przeskanuje je i doda do biblioteki.
2. **Przeglądaj bibliotekę** – korzystaj z listy folderów po lewej stronie, aby poruszać się po utworach.
3. **Szukaj dźwięków** – wpisz nazwę pliku w pole wyszukiwania, a lista od razu się zawęzi.
4. **Odtwarzaj dźwięk** – kliknij utwór na liście i naciśnij Spację, aby go odtworzyć lub zatrzymać.

## Główne funkcje

| Funkcja | Opis |
|---------|------|
| Import folderów | Dodaj wiele folderów z plikami audio naraz |
| Obsługiwane formaty | MP3, WAV, FLAC, AAC, M4A, OGG, WMA, AIFF, AU |
| Wyszukiwanie | Szybkie znajdowanie plików po nazwie i metadanych |
| Playlisty | Tworzenie, edycja i zapisywanie playlist (M3U, JSON) |
| Odtwarzacz | Odtwarzanie plików z regulacją głośności i podglądem fali dźwięku |
| Integracja z Pro Tools | Wysyłanie zaznaczonego pliku do Pro Tools |

## Skróty klawiszowe

| Skrót | Co robi |
|-------|---------|
| Spacja | Odtwórz / zatrzymaj |
| Enter | Odtwórz zaznaczony plik |
| ← / → | Poprzedni / następny utwór |
| ↑ / ↓ | Głośniej / ciszej |
| Cmd+O | Importuj foldery |
| Cmd+N | Nowa playlista |
| Cmd+F | Wyszukiwanie |
| Cmd+Shift+S | Wyślij do Pro Tools |
| Cmd+Q | Zamknij program |

## Wysyłanie dźwięków do Pro Tools

1. Zaznacz plik na liście.
2. Naciśnij **Cmd+Shift+S** (lub skorzystaj z menu „Narzędzia").
3. Ścieżka do pliku zostanie skopiowana do schowka i może być użyta w Pro Tools.

## Struktura projektu

- `main.py` – punkt startowy programu
- `src/` – kod źródłowy (interfejs i logika działania)
- `requirements.txt` – lista bibliotek potrzebnych do uruchomienia
- `run.sh` – skrypt ułatwiający uruchomienie

## Instalacja od zera (dla programistów)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 main.py
```
