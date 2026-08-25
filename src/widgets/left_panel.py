"""
Panel lewy - import folderów i zarządzanie playlistami
"""

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, 
                              QTreeWidget, QTreeWidgetItem, QFileDialog, QSplitter,
                              QLabel, QMenu, QMessageBox, QInputDialog)
from PySide6.QtCore import Qt, Signal, QMimeData, QTimer, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QAction
from pathlib import Path
import json
import subprocess

class PlaylistTreeWidget(QTreeWidget):
    """QTreeWidget z obsługą drag&drop dla playlist"""
    
    files_dropped = Signal(str, list)  # Sygnał: (playlist_name, file_paths)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragDropMode(QTreeWidget.DropOnly)
        
    def dragEnterEvent(self, event: QDragEnterEvent):
        """Sprawdź czy można przyjąć przeciągane pliki"""
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()
            
    def dragMoveEvent(self, event):
        """Sprawdź pozycję podczas przeciągania"""
        item = self.itemAt(event.pos())
        if item and item.parent() is None:  # To jest playlista (nie plik w playliście)
            event.acceptProposedAction()
        else:
            event.ignore()
            
    def dropEvent(self, event: QDropEvent):
        """Obsługa upuszczenia plików na playlistę"""
        item = self.itemAt(event.pos())
        if item and item.parent() is None:  # To jest playlista
            playlist_name = item.data(0, Qt.UserRole)
            if playlist_name:
                file_paths = []
                for url in event.mimeData().urls():
                    file_path = url.toLocalFile()
                    if file_path:
                        file_paths.append(file_path)
                
                if file_paths:
                    self.files_dropped.emit(playlist_name, file_paths)
                    event.acceptProposedAction()
                    return
        
        event.ignore()

class LeftPanel(QWidget):
    """Panel lewy z folderami i playlistami"""
    
    folder_selected = Signal(str)  # Sygnał wyboru folderu
    playlist_selected = Signal(str)  # Sygnał wyboru playlisty
    folders_imported = Signal(list)  # Sygnał importu folderów (z dialogiem postępu)
    library_refresh_requested = Signal(list)  # Sygnał odświeżenia biblioteki (bez dialogu)
    
    def __init__(self):
        super().__init__()
        self.imported_folders = []
        self.playlists = {}  # {'playlist_name': ['file_path1', 'file_path2', ...]}
        
        # Zmienne do śledzenia aktualnie wybranych elementów
        self.currently_selected_folder = None
        self.currently_selected_playlist = None
        self.last_clicked_playlist = None  # Do obsługi double-click
        self.click_timer = QTimer()
        self.click_timer.setSingleShot(True)
        self.click_timer.timeout.connect(self.handle_single_click)
        self.pending_click_item = None
        
        self.init_ui()
        self.load_playlists()
        self.load_folders()
        
    def populate_folders_from_library(self, audio_files):
        """Obsłuż sygnał z biblioteki audio"""
        if not audio_files:
            # Biblioteka jest pusta - wyczyść foldery
            print("🗑️ Biblioteka pusta - czyszczenie folderów")
            self.clear_folders()
            return
            
        # NIE dodajemy automatycznie folderów z biblioteki!
        # Tylko wyświetlamy foldery z imported_folders.json
        print(f"📚 Biblioteka załadowana z {len(audio_files)} plikami")
        
        # Sprawdź czy mamy jakieś zapisane foldery do wyświetlenia
        if self.imported_folders:
            print(f"� Wyświetlanie {len(self.imported_folders)} zapisanych folderów")
            # Wyczyść drzewo i przebuduj z saved folderami
            self.folders_tree.clear()
            for folder_path in self.imported_folders:
                if Path(folder_path).exists():
                    self.add_folder_to_tree(folder_path)
                else:
                    print(f"⚠️ Folder {folder_path} już nie istnieje")
        else:
            print("📁 Brak zapisanych folderów do wyświetlenia")
        
    def init_ui(self):
        """Inicjalizacja interfejsu panelu lewego"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        
        # Styl główny panelu - ciemny, nowoczesny
        self.setStyleSheet("""
            QWidget {
                background-color: #2a2a2a;
                border: none;
                color: #e0e0e0;
            }
            QLabel#section_header {
                font-weight: 700;
                font-size: 11px;
                color: #999;
                letter-spacing: 1px;
                text-transform: uppercase;
                padding: 6px 4px 2px 4px;
                margin: 0px;
            }
            QTreeWidget {
                background-color: #1e1e1e;
                border: 1px solid #3a3a3a;
                border-radius: 6px;
                padding: 4px 2px;
                font-size: 13px;
                outline: none;
                color: #e0e0e0;
            }
            QTreeWidget::item {
                padding: 5px 6px;
                border: none;
                border-radius: 4px;
                margin: 1px 2px;
                color: #e0e0e0;
            }
            QTreeWidget::item:hover {
                background-color: #353535;
            }
            QTreeWidget::item:selected {
                background-color: #4a90e2;
                color: white;
                font-weight: bold;
            }
            QPushButton {
                background-color: #3a3a3a;
                border: 1px solid #4a4a4a;
                border-radius: 4px;
                padding: 5px 12px;
                font-size: 11px;
                font-weight: 600;
                color: #ccc;
            }
            QPushButton:hover {
                background-color: #454545;
                border-color: #5a5a5a;
                color: #fff;
            }
            QPushButton:pressed {
                background-color: #4a90e2;
                border-color: #4a90e2;
                color: #fff;
            }
            QScrollBar:vertical {
                background-color: #1e1e1e;
                width: 6px;
                border: none;
            }
            QScrollBar::handle:vertical {
                background-color: #555;
                border-radius: 3px;
                min-height: 20px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)
        
        # === SEKCJA FOLDERÓW ===
        # Nagłówek folderów
        folders_header = QHBoxLayout()
        folders_header.setContentsMargins(4, 0, 4, 0)
        folders_label = QLabel("📁  FOLDERY")
        folders_label.setObjectName("section_header")
        folders_header.addWidget(folders_label)
        folders_header.addStretch()
        
        # Przycisk importu
        import_button = QPushButton("Import")
        import_button.setMaximumWidth(70)
        import_button.clicked.connect(self.import_folders)
        folders_header.addWidget(import_button)
        
        layout.addLayout(folders_header)
        
        # Drzewo folderów
        self.folders_tree = QTreeWidget()
        self.folders_tree.setHeaderHidden(True)
        self.folders_tree.setRootIsDecorated(True)  # Pokaż minimalistyczne wskaźniki rozwijania
        self.folders_tree.itemClicked.connect(self.on_folder_selected)
        self.folders_tree.itemExpanded.connect(self.on_folder_expanded)
        self.folders_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.folders_tree.customContextMenuRequested.connect(self.show_folder_context_menu)
        self.folders_tree.setMinimumHeight(200)
        layout.addWidget(self.folders_tree)
        
        # === SEKCJA PLAYLIST ===
        # Nagłówek playlist
        playlists_header = QHBoxLayout()
        playlists_header.setContentsMargins(4, 0, 4, 0)
        playlists_label = QLabel("🎵  PLAYLISTY")
        playlists_label.setObjectName("section_header")
        playlists_header.addWidget(playlists_label)
        playlists_header.addStretch()
        
        # Przycisk nowej playlisty
        new_playlist_button = QPushButton("Nowa")
        new_playlist_button.setMaximumWidth(60)
        new_playlist_button.clicked.connect(self.create_new_playlist)
        playlists_header.addWidget(new_playlist_button)
        
        layout.addLayout(playlists_header)
        
        # Drzewo playlist
        self.playlists_tree = PlaylistTreeWidget()
        self.playlists_tree.setHeaderHidden(True)
        self.playlists_tree.setRootIsDecorated(True)
        # Umożliw wielokrotne zaznaczanie plików w playlistach (Shift, Cmd)
        self.playlists_tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.playlists_tree.itemClicked.connect(self.on_playlist_selected)
        self.playlists_tree.itemExpanded.connect(self.on_playlist_expanded)
        self.playlists_tree.files_dropped.connect(self.add_files_to_playlist)
        self.playlists_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.playlists_tree.customContextMenuRequested.connect(self.show_playlist_context_menu)
        self.playlists_tree.setMinimumHeight(200)
        layout.addWidget(self.playlists_tree)
        
        # Ustaw minimalną szerokość panelu
        self.setMinimumWidth(250)
        self.setMaximumWidth(400)
    
    def _handle_authorization_error(self):
        """Obsługa błędu autoryzacji Apple Events - wyświetl instrukcje i otwórz ustawienia"""
        print("🔐 Wykryto brak autoryzacji Apple Events")
        
        # Wyświetl dialog z instrukcjami
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("Wymagana autoryzacja")
        msg.setText("Bibliotekarz potrzebuje uprawnień do sterowania Finderem.")
        msg.setInformativeText(
            "Aby móc wybierać wiele folderów naraz, aplikacja musi mieć dostęp do Apple Events.\n\n"
            "Kliknij 'Otwórz Ustawienia' aby przejść do:\n"
            "Prywatność i ochrona → Automatyzacja\n\n"
            "Następnie zaznacz checkbox przy 'Finder' dla aplikacji Bibliotekarz.\n\n"
            "Możesz też kliknąć 'Użyj standardowego dialogu' aby wybrać jeden folder (bez autoryzacji)."
        )
        
        open_settings_btn = msg.addButton("Otwórz Ustawienia", QMessageBox.ActionRole)
        use_standard_btn = msg.addButton("Użyj standardowego dialogu", QMessageBox.AcceptRole)
        cancel_btn = msg.addButton("Anuluj", QMessageBox.RejectRole)
        
        msg.exec()
        
        clicked = msg.clickedButton()
        
        if clicked == open_settings_btn:
            # Otwórz System Preferences → Security & Privacy → Privacy → Automation
            print("🔧 Otwieram ustawienia Prywatności...")
            try:
                # Na macOS Ventura i nowszych (13+)
                subprocess.run([
                    'open', 
                    'x-apple.systempreferences:com.apple.preference.security?Privacy_Automation'
                ], check=False)
            except:
                # Fallback dla starszych wersji
                try:
                    subprocess.run([
                        'open',
                        '/System/Library/PreferencePanes/Security.prefPane'
                    ], check=False)
                except Exception as e:
                    print(f"Nie udało się otworzyć ustawień: {e}")
                    QMessageBox.information(
                        self, 
                        "Instrukcja", 
                        "Otwórz ręcznie:\nUstawienia systemowe → Prywatność i ochrona → Automatyzacja\n\n"
                        "Następnie zaznacz 'Finder' przy aplikacji Bibliotekarz."
                    )
        elif clicked == use_standard_btn:
            # Użyj standardowego dialogu Qt
            self._use_standard_folder_dialog()
    
    def _use_standard_folder_dialog(self):
        """Użyj standardowego dialogu Qt do wyboru folderów"""
        print("📁 Używam standardowego dialogu Qt...")
        try:
            dialog = QFileDialog(self)
            dialog.setFileMode(QFileDialog.Directory)
            dialog.setOption(QFileDialog.ShowDirsOnly, True)
            dialog.setWindowTitle("Wybierz folder z muzyką")
            
            folder = dialog.getExistingDirectory(
                self, 
                "Wybierz folder z muzyką",
                "",
                QFileDialog.ShowDirsOnly
            )
            
            if folder:
                if folder not in self.imported_folders:
                    self.imported_folders.append(folder)
                    self.add_folder_to_tree(folder)
                    self.save_folders()
                    print(f"✅ Zaimportowano folder: {folder}")
                    self.folders_imported.emit([folder])
                else:
                    QMessageBox.information(self, "Import", "Ten folder jest już w bibliotece.")
        except Exception as e:
            print(f"Błąd standardowego dialogu: {e}")
            QMessageBox.warning(self, "Błąd", f"Nie udało się otworzyć dialogu: {e}")

    def import_folders(self):
        """Import folderów z muzyką - wybór wielu folderów jednocześnie"""
        debug_msg = "📂 DEBUG: import_folders() wywołane"
        print(debug_msg)
        # Loguj również do pliku
        try:
            with open("debug_log.txt", "a", encoding="utf-8") as f:
                f.write(f"{debug_msg}\n")
        except:
            pass
        try:
            # Nowy AppleScript który pozwala na zaznaczenie wielu folderów jednocześnie
            applescript = '''
            on run
                try
                    -- Użyj Finder do wyboru wielu folderów
                    tell application "Finder"
                        activate
                        set selectedItems to (choose folder with prompt "Wybierz foldery z muzyką (przytrzymaj Cmd żeby wybrać wiele)" with multiple selections allowed)
                        
                        set folderPaths to {}
                        repeat with thisItem in selectedItems
                            set folderPath to POSIX path of thisItem
                            set end of folderPaths to folderPath
                        end repeat
                        
                        -- Zwróć listę folderów oddzielonych "|"
                        if (count of folderPaths) > 0 then
                            set AppleScript's text item delimiters to "|"
                            set folderString to folderPaths as string
                            set AppleScript's text item delimiters to ""
                            return folderString
                        else
                            return ""
                        end if
                    end tell
                on error errorMessage number errorNumber
                    if errorNumber is -128 then
                        -- Użytkownik anulował
                        return "CANCELLED"
                    else if errorNumber is -1743 then
                        -- Brak autoryzacji Apple Events
                        return "AUTH_REQUIRED"
                    else
                        return "ERROR:" & errorMessage
                    end if
                end try
            end run
            '''
            
            print("Uruchamianie dialogu wyboru folderów...")
            result = subprocess.run(['osascript', '-e', applescript], 
                                  capture_output=True, text=True, timeout=300)
            
            if result.returncode == 0:
                output = result.stdout.strip()
                
                # Sprawdź czy użytkownik anulował
                if output == "CANCELLED":
                    print("Użytkownik anulował wybór folderów")
                    return
                
                # Sprawdź czy wymagana autoryzacja
                if output == "AUTH_REQUIRED" or "Brak autoryzacji" in output or "not authorized" in output.lower() or "-1743" in output:
                    self._handle_authorization_error()
                    return
                
                # Sprawdź czy wystąpił błąd
                if output.startswith("ERROR:"):
                    error_msg = output[6:]  # Usuń "ERROR:"
                    # Sprawdź czy to błąd autoryzacji
                    if "autoryz" in error_msg.lower() or "authorized" in error_msg.lower() or "1743" in error_msg:
                        self._handle_authorization_error()
                        return
                    print(f"Błąd AppleScript: {output}")
                    QMessageBox.warning(self, "Błąd", f"Nie udało się otworzyć dialogu wyboru folderów: {output}")
                    return
                
                # Sprawdź czy wybrano jakieś foldery
                if output:  # Jeśli mamy jakieś foldery
                    folder_paths = output.split('|')
                    folder_paths = [path.strip() for path in folder_paths if path.strip()]
                    
                    if folder_paths:
                        print(f"✅ Wybrano {len(folder_paths)} folderów do importu")
                        for path in folder_paths:
                            print(f"  📁 {path}")
                        
                        # Filtruj tylko nowe foldery
                        new_folders = []
                        existing_folders = []
                        
                        for folder_path in folder_paths:
                            if folder_path not in self.imported_folders:
                                new_folders.append(folder_path)
                                self.imported_folders.append(folder_path)
                                self.add_folder_to_tree(folder_path)
                            else:
                                existing_folders.append(folder_path)
                        
                        # Zapisz listę folderów
                        if new_folders:
                            self.save_folders()
                        
                        # Pokaż podsumowanie
                        if new_folders and existing_folders:
                            message = f"Zaimportowano {len(new_folders)} nowych folderów.\n"
                            message += f"{len(existing_folders)} folderów było już w bibliotece."
                            QMessageBox.information(self, "Import zakończony", message)
                        elif existing_folders:
                            message = f"Wszystkie {len(existing_folders)} wybrane foldery są już w bibliotece."
                            QMessageBox.information(self, "Import", message)
                        
                        if new_folders:
                            print(f"🚀 Rozpoczynam import {len(new_folders)} nowych folderów...")
                            self.folders_imported.emit(new_folders)
                        return
                else:
                    print("Nie wybrano żadnych folderów")
                    return
            else:
                error_output = result.stderr.strip() if result.stderr else ""
                print(f"AppleScript zwrócił błąd (kod: {result.returncode}): {error_output}")
                
                # Sprawdź czy to błąd autoryzacji
                if "autoryz" in error_output.lower() or "authorized" in error_output.lower() or "1743" in error_output or "not allowed" in error_output.lower():
                    self._handle_authorization_error()
                    return
                # Tylko w przypadku rzeczywistego błędu przejdź do fallback
                        
        except subprocess.TimeoutExpired:
            print("Timeout podczas wyboru folderów")
        except Exception as e:
            error_str = str(e).lower()
            print(f"Błąd AppleScript dialogu: {e}")
            # Sprawdź czy to błąd autoryzacji
            if "autoryz" in error_str or "authorized" in error_str or "1743" in error_str:
                self._handle_authorization_error()
                return
        
        # Fallback: Standardowy dialog Qt
        print("AppleScript nie działa - używam standardowego dialogu Qt...")
        self._use_standard_folder_dialog()
        
    def add_folder_to_tree(self, folder_path):
        """Dodaj folder do drzewa"""
        folder_name = Path(folder_path).name
        folder_item = QTreeWidgetItem(self.folders_tree)
        folder_item.setText(0, folder_name)
        folder_item.setData(0, Qt.UserRole, folder_path)
        folder_item.setToolTip(0, folder_path)
        
        # Dodaj podfoldery
        has_subfolders = self.add_subfolders_to_item(folder_item, folder_path)
        
    def add_subfolders_to_item(self, parent_item, parent_path):
        """Dodaj podfoldery do elementu drzewa"""
        try:
            path = Path(parent_path)
            subfolder_count = 0
            for subfolder in path.iterdir():
                if subfolder.is_dir() and not subfolder.name.startswith('.'):
                    subfolder_item = QTreeWidgetItem(parent_item)
                    subfolder_item.setText(0, subfolder.name)
                    subfolder_item.setData(0, Qt.UserRole, str(subfolder))
                    subfolder_item.setToolTip(0, str(subfolder))
                    
                    subfolder_count += 1
                    
                    # Sprawdź czy ten podfolder też ma dzieci i dodaj wskaźnik
                    has_children = any(child.is_dir() and not child.name.startswith('.') for child in subfolder.iterdir() if child.is_dir())
                    if has_children:
                        # Dodaj dummy child żeby pokazać wskaźnik rozwijania
                        dummy_item = QTreeWidgetItem(subfolder_item)
                        dummy_item.setText(0, "Loading...")
                    
                    # Rekurencyjnie dodaj podfoldery (tylko jeden poziom dla wydajności)
                    # self.add_subfolders_to_item(subfolder_item, str(subfolder))
            
            print(f"📁 Dodano {subfolder_count} podfolderów do {Path(parent_path).name}")
            return subfolder_count > 0
                    
        except PermissionError:
            return False  # Ignoruj foldery bez dostępu
        except Exception as e:
            print(f"Błąd podczas dodawania podfolderów: {e}")
            return False
            
    def on_folder_selected(self, item):
        """Obsługa wyboru folderu"""
        folder_path = item.data(0, Qt.UserRole)
        if folder_path:
            # Sprawdź czy to jest ten sam folder
            if self.currently_selected_folder == folder_path:
                # Drugi klik na ten sam folder - odznacz
                self.currently_selected_folder = None
                self.clear_all_selections()
                self.folder_selected.emit("")  # Wyczyść filtr
            else:
                # Zaznacz nowy folder i wyczyść playlistę
                self.currently_selected_folder = folder_path
                self.currently_selected_playlist = None
                self.update_visual_selection()
                self.folder_selected.emit(folder_path)
            
    def on_folder_expanded(self, item):
        """Obsługa rozwijania folderu - usuń dummy i dodaj prawdziwe podfoldery"""
        # Sprawdź czy ma dummy child
        if item.childCount() == 1:
            child = item.child(0)
            if child.text(0) == "Loading...":
                # Usuń dummy
                item.removeChild(child)
                
                # Dodaj prawdziwe podfoldery głębiej
                folder_path = item.data(0, Qt.UserRole)
                if folder_path:
                    self.add_deeper_subfolders(item, folder_path)
                    
    def add_deeper_subfolders(self, parent_item, parent_path):
        """Dodaj głębsze podfoldery do roziniętego elementu"""
        try:
            path = Path(parent_path)
            for subfolder in path.iterdir():
                if subfolder.is_dir() and not subfolder.name.startswith('.'):
                    subfolder_item = QTreeWidgetItem(parent_item)
                    subfolder_item.setText(0, subfolder.name)
                    subfolder_item.setData(0, Qt.UserRole, str(subfolder))
                    subfolder_item.setToolTip(0, str(subfolder))
                    
                    # Sprawdź czy ten podfolder ma dzieci
                    has_children = any(child.is_dir() and not child.name.startswith('.') for child in subfolder.iterdir() if child.is_dir())
                    if has_children:
                        # Dodaj dummy child żeby pokazać wskaźnik
                        dummy_item = QTreeWidgetItem(subfolder_item)
                        dummy_item.setText(0, "Loading...")
        except Exception as e:
            print(f"Błąd podczas dodawania głębszych podfolderów: {e}")
            
    def show_folder_context_menu(self, position):
        """Pokaż menu kontekstowe dla folderów"""
        item = self.folders_tree.itemAt(position)
        if item:
            menu = QMenu(self)
            
            remove_action = QAction("Usuń z biblioteki", self)
            remove_action.triggered.connect(lambda: self.remove_folder(item))
            menu.addAction(remove_action)
            
            menu.exec_(self.folders_tree.mapToGlobal(position))
            
    def remove_folder(self, item):
        """Usuń folder z biblioteki"""
        folder_path = item.data(0, Qt.UserRole)
        if folder_path in self.imported_folders:
            self.imported_folders.remove(folder_path)
            self.save_folders()  # Zapisz po usunięciu folderu
            
            # Wyczyść bibliotekę audio i przeładuj tylko pozostałe foldery
            self.refresh_library()
            
        # Usuń z drzewa
        parent = item.parent()
        if parent:
            parent.removeChild(item)
        else:
            self.folders_tree.takeTopLevelItem(self.folders_tree.indexOfTopLevelItem(item))
            
    def clear_folders(self):
        """Wyczyść listę folderów i drzewo folderów"""
        print("Czyszczenie folderów w left_panel")
        # Wyczyść drzewo folderów
        self.folders_tree.clear()
        # Wyczyść listę zaimportowanych folderów
        self.imported_folders.clear()
        # Zapisz pusty stan folderów
        self.save_folders()
            
    def refresh_library(self):
        """Odśwież bibliotekę audio - przeładuj z pozostałych folderów (bez dialogu)"""
        print(f"🔄 Odświeżanie biblioteki z {len(self.imported_folders)} folderami")
        
        # Emituj sygnał z flagą refresh=True (używamy pustej listy z markerem)
        # Zamiast emitować folders_imported, użyj dedykowanego sygnału
        self.library_refresh_requested.emit(self.imported_folders.copy())
            
    def create_new_playlist(self):
        """Utwórz nową playlistę"""
        name, ok = QInputDialog.getText(self, "Nowa playlista", "Nazwa playlisty:")
        if ok and name.strip():
            playlist_name = name.strip()
            if playlist_name not in self.playlists:
                self.playlists[playlist_name] = []
                self.add_playlist_to_tree(playlist_name)
                self.save_playlists()
            else:
                QMessageBox.warning(self, "Błąd", "Playlista o tej nazwie już istnieje!")
                
    def add_playlist_to_tree(self, playlist_name):
        """Dodaj playlistę do drzewa"""
        playlist_item = QTreeWidgetItem(self.playlists_tree)
        
        # Ustaw nazwę z licznikiem plików
        file_count = len(self.playlists.get(playlist_name, []))
        display_name = f"{playlist_name} ({file_count})"
        playlist_item.setText(0, display_name)
        playlist_item.setData(0, Qt.UserRole, playlist_name)
        playlist_item.setFlags(playlist_item.flags() | Qt.ItemIsDropEnabled)
        
        # Dodaj dummy item jeśli playlista ma pliki (żeby pokazać strzałkę rozwijania)
        if self.playlists.get(playlist_name, []):
            dummy_item = QTreeWidgetItem(playlist_item)
            dummy_item.setText(0, "Loading...")
            dummy_item.setFlags(dummy_item.flags() & ~Qt.ItemIsSelectable)
        
    def refresh_playlist_files(self, playlist_item, playlist_name):
        """Odśwież pliki w playliście"""
        # Usuń istniejące pliki
        playlist_item.takeChildren()
        
        # Dodaj pliki z playlisty
        for file_path in self.playlists.get(playlist_name, []):
            file_item = QTreeWidgetItem(playlist_item)
            file_name = Path(file_path).name
            file_item.setText(0, file_name)
            file_item.setData(0, Qt.UserRole, file_path)
            file_item.setToolTip(0, file_path)
            
    def update_playlist_display(self, playlist_name):
        """Zaktualizuj wyświetlaną nazwę playlisty z licznikiem plików"""
        for i in range(self.playlists_tree.topLevelItemCount()):
            item = self.playlists_tree.topLevelItem(i)
            if item.data(0, Qt.UserRole) == playlist_name:
                file_count = len(self.playlists.get(playlist_name, []))
                display_name = f"{playlist_name} ({file_count})"
                item.setText(0, display_name)
                break
            
    def on_playlist_selected(self, item):
        """Obsługa wyboru playlisty"""
        playlist_name = item.data(0, Qt.UserRole)
        if playlist_name and playlist_name in self.playlists:
            # Sprawdź czy to jest ta sama playlista
            if self.currently_selected_playlist == playlist_name:
                # Drugi klik na tę samą playlistę
                if self.click_timer.isActive():
                    # To jest szybki drugi klik (double-click) - rozwiń/zwiń
                    self.click_timer.stop()
                    if item.isExpanded():
                        item.setExpanded(False)
                    else:
                        item.setExpanded(True)
                        # Załaduj pliki jeśli jeszcze nie zostały załadowane
                        if item.childCount() == 0 or (item.childCount() == 1 and item.child(0).text(0) == "Loading..."):
                            # Usuń dummy jeśli istnieje
                            if item.childCount() == 1 and item.child(0).text(0) == "Loading...":
                                item.removeChild(item.child(0))
                            self.refresh_playlist_files(item, playlist_name)
                else:
                    # Opóźniony drugi klik - odznacz
                    self.pending_click_item = item
                    self.click_timer.start(250)  # 250ms opóźnienie
            else:
                # Zaznacz nową playlistę
                self.currently_selected_playlist = playlist_name
                self.currently_selected_folder = None
                self.update_visual_selection()
                self.playlist_selected.emit(playlist_name)
                
    def handle_single_click(self):
        """Obsługa opóźnionego pojedynczego kliknięcia - odznacz playlistę"""
        if self.pending_click_item:
            self.currently_selected_playlist = None
            self.clear_all_selections()
            self.playlist_selected.emit("")  # Wyczyść filtr
            self.pending_click_item = None
                
    def clear_all_selections(self):
        """Wyczyść wszystkie wizualne zaznaczenia"""
        # Wyczyść zaznaczenia w folderach
        for i in range(self.folders_tree.topLevelItemCount()):
            item = self.folders_tree.topLevelItem(i)
            self.clear_item_selection_recursive(item)
            
        # Wyczyść zaznaczenia w playlistach
        for i in range(self.playlists_tree.topLevelItemCount()):
            item = self.playlists_tree.topLevelItem(i)
            self.clear_item_selection_recursive(item)
            
    def clear_item_selection_recursive(self, item):
        """Rekurencyjnie wyczyść zaznaczenie elementu i jego dzieci"""
        item.setSelected(False)
        for i in range(item.childCount()):
            self.clear_item_selection_recursive(item.child(i))
            
    def update_visual_selection(self):
        """Zaktualizuj wizualne zaznaczenia"""
        self.clear_all_selections()
        
        # Zaznacz aktualnie wybrany folder
        if self.currently_selected_folder:
            self.select_folder_item(self.currently_selected_folder)
            
        # Zaznacz aktualnie wybraną playlistę
        if self.currently_selected_playlist:
            self.select_playlist_item(self.currently_selected_playlist)
            
    def select_folder_item(self, folder_path):
        """Znajdź i zaznacz element folderu (rekurencyjnie)"""
        def _find_and_select(parent_item):
            if parent_item.data(0, Qt.UserRole) == folder_path:
                parent_item.setSelected(True)
                self.folders_tree.scrollToItem(parent_item)
                return True
            for i in range(parent_item.childCount()):
                if _find_and_select(parent_item.child(i)):
                    return True
            return False
        for i in range(self.folders_tree.topLevelItemCount()):
            if _find_and_select(self.folders_tree.topLevelItem(i)):
                break
                
    def select_playlist_item(self, playlist_name):
        """Znajdź i zaznacz element playlisty"""
        for i in range(self.playlists_tree.topLevelItemCount()):
            item = self.playlists_tree.topLevelItem(i)
            if item.data(0, Qt.UserRole) == playlist_name:
                item.setSelected(True)
                break
                
    def on_playlist_expanded(self, item):
        """Obsługa rozwijania playlisty - załaduj pliki"""
        playlist_name = item.data(0, Qt.UserRole)
        if playlist_name and playlist_name in self.playlists:
            # Sprawdź czy ma dummy child
            if item.childCount() == 1:
                child = item.child(0)
                if child.text(0) == "Loading...":
                    # Usuń dummy
                    item.removeChild(child)
                    
                    # Dodaj prawdziwe pliki
                    self.refresh_playlist_files(item, playlist_name)
            
    def show_playlist_context_menu(self, position):
        """Pokaż menu kontekstowe dla playlist"""
        item = self.playlists_tree.itemAt(position)
        if item:
            menu = QMenu(self)
            
            # Sprawdź czy to playlista czy plik
            playlist_name = item.data(0, Qt.UserRole)
            if playlist_name in self.playlists:
                # To jest playlista
                rename_action = QAction("Zmień nazwę", self)
                rename_action.triggered.connect(lambda: self.rename_playlist(item))
                menu.addAction(rename_action)
                
                delete_action = QAction("Usuń playlistę", self)
                delete_action.triggered.connect(lambda: self.delete_playlist(item))
                menu.addAction(delete_action)
            else:
                # To jest plik w playliście - sprawdź ile plików jest zaznaczonych
                selected_items = self.playlists_tree.selectedItems()
                selected_files = [item for item in selected_items if item.data(0, Qt.UserRole) not in self.playlists]
                
                if len(selected_files) > 1:
                    # Wiele plików zaznaczonych
                    remove_action = QAction(f"Usuń {len(selected_files)} plików z playlisty", self)
                    remove_action.triggered.connect(lambda: self.remove_multiple_from_playlist(selected_files))
                    menu.addAction(remove_action)
                else:
                    # Jeden plik
                    remove_action = QAction("Usuń z playlisty", self)
                    remove_action.triggered.connect(lambda: self.remove_from_playlist(item))
                    menu.addAction(remove_action)
                
            menu.exec_(self.playlists_tree.mapToGlobal(position))
            
    def rename_playlist(self, item):
        """Zmień nazwę playlisty"""
        old_name = item.data(0, Qt.UserRole)
        new_name, ok = QInputDialog.getText(self, "Zmień nazwę", "Nowa nazwa:", text=old_name)
        
        if ok and new_name.strip() and new_name != old_name:
            new_name = new_name.strip()
            if new_name not in self.playlists:
                self.playlists[new_name] = self.playlists.pop(old_name)
                item.setData(0, Qt.UserRole, new_name)
                
                # Zaktualizuj wyświetlaną nazwę z licznikiem
                self.update_playlist_display(new_name)
                self.save_playlists()
            else:
                QMessageBox.warning(self, "Błąd", "Playlista o tej nazwie już istnieje!")
                
    def delete_playlist(self, item):
        """Usuń playlistę"""
        playlist_name = item.data(0, Qt.UserRole)
        reply = QMessageBox.question(self, "Usuń playlistę", 
                                   f"Czy na pewno chcesz usunąć playlistę '{playlist_name}'?",
                                   QMessageBox.Yes | QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            del self.playlists[playlist_name]
            self.playlists_tree.takeTopLevelItem(self.playlists_tree.indexOfTopLevelItem(item))
            self.save_playlists()
            
    def remove_from_playlist(self, item):
        """Usuń plik z playlisty"""
        file_path = item.data(0, Qt.UserRole)
        parent = item.parent()
        if parent:
            playlist_name = parent.data(0, Qt.UserRole)
            if file_path in self.playlists[playlist_name]:
                self.playlists[playlist_name].remove(file_path)
                parent.removeChild(item)
                
                # Jeśli playlista jest teraz pusta, usuń wszystkie dzieci i nie pokazuj strzałki
                if not self.playlists[playlist_name]:
                    parent.takeChildren()
                
                # Zaktualizuj licznik plików w nazwie
                self.update_playlist_display(playlist_name)
                    
                self.save_playlists()
                
    def remove_multiple_from_playlist(self, selected_items):
        """Usuń wiele plików z playlisty naraz"""
        if not selected_items:
            return
            
        # Grupuj pliki według playlist
        playlist_files = {}
        items_to_remove = []
        
        for item in selected_items:
            file_path = item.data(0, Qt.UserRole)
            parent = item.parent()
            if parent and file_path not in self.playlists:  # To jest plik, nie playlista
                playlist_name = parent.data(0, Qt.UserRole)
                if playlist_name not in playlist_files:
                    playlist_files[playlist_name] = []
                playlist_files[playlist_name].append((file_path, item))
                items_to_remove.append(item)
        
        if not playlist_files:
            return
            
        # Usuń pliki z każdej playlisty
        for playlist_name, files in playlist_files.items():
            for file_path, item in files:
                if file_path in self.playlists[playlist_name]:
                    self.playlists[playlist_name].remove(file_path)
                    item.parent().removeChild(item)
            
            # Jeśli playlista jest teraz pusta, usuń wszystkie dzieci
            if not self.playlists[playlist_name]:
                # Znajdź item playlisty
                for i in range(self.playlists_tree.topLevelItemCount()):
                    playlist_item = self.playlists_tree.topLevelItem(i)
                    if playlist_item.data(0, Qt.UserRole) == playlist_name:
                        playlist_item.takeChildren()
                        break
            
            # Zaktualizuj licznik
            self.update_playlist_display(playlist_name)
        
        self.save_playlists()
                
    def add_files_to_playlist(self, playlist_name, file_paths):
        """Dodaj pliki do playlisty"""
        if playlist_name in self.playlists:
            was_empty = len(self.playlists[playlist_name]) == 0
            
            for file_path in file_paths:
                if file_path not in self.playlists[playlist_name]:
                    self.playlists[playlist_name].append(file_path)
                    
            # Znajdź item playlisty
            for i in range(self.playlists_tree.topLevelItemCount()):
                item = self.playlists_tree.topLevelItem(i)
                if item.data(0, Qt.UserRole) == playlist_name:
                    if was_empty and self.playlists[playlist_name]:
                        # Playlista była pusta, dodaj dummy item
                        dummy_item = QTreeWidgetItem(item)
                        dummy_item.setText(0, "Loading...")
                        dummy_item.setFlags(dummy_item.flags() & ~Qt.ItemIsSelectable)
                    elif item.isExpanded():
                        # Jeśli playlista jest rozwinięta, odśwież pliki
                        self.refresh_playlist_files(item, playlist_name)
                    
                    # Zaktualizuj licznik plików w nazwie
                    self.update_playlist_display(playlist_name)
                    break
                    
            self.save_playlists()
            
    def save_playlists(self):
        """Zapisz playlisty do pliku"""
        try:
            playlists_file = Path("playlists.json")
            with open(playlists_file, 'w', encoding='utf-8') as f:
                json.dump(self.playlists, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Błąd podczas zapisywania playlist: {e}")
            
    def load_playlists(self):
        """Wczytaj playlisty z pliku"""
        try:
            playlists_file = Path("playlists.json")
            if playlists_file.exists():
                with open(playlists_file, 'r', encoding='utf-8') as f:
                    self.playlists = json.load(f)
                    
                # Dodaj playlisty do drzewa
                for playlist_name in self.playlists:
                    self.add_playlist_to_tree(playlist_name)
        except Exception as e:
            print(f"Błąd podczas wczytywania playlist: {e}")
            self.playlists = {}
            
    def save_folders(self):
        """Zapisz listę zaimportowanych folderów do pliku"""
        debug_msg = f"💾 DEBUG: save_folders() wywołane dla {len(self.imported_folders)} folderów"
        print(debug_msg)
        # Loguj również do pliku
        try:
            with open("debug_log.txt", "a", encoding="utf-8") as f:
                f.write(f"{debug_msg}\n")
                f.write(f"💾 DEBUG: Lista folderów: {self.imported_folders}\n")
        except:
            pass
        print(f"💾 DEBUG: Lista folderów: {self.imported_folders}")
        try:
            # Użyj Application Support directory (tak jak audio_library.json)
            import os
            from pathlib import Path
            
            # Utwórz katalog Application Support dla BibliotekarzV2
            app_support_dir = Path.home() / "Library" / "Application Support" / "BibliotekarzV2"
            app_support_dir.mkdir(parents=True, exist_ok=True)
            
            folders_file = app_support_dir / "imported_folders.json"
            print(f"💾 DEBUG: Zapisywanie do {folders_file}")
            with open(folders_file, 'w', encoding='utf-8') as f:
                json.dump(self.imported_folders, f, ensure_ascii=False, indent=2)
            print(f"✅ DEBUG: Zapisano {len(self.imported_folders)} folderów")
            
            # Sprawdź czy plik rzeczywiście został zapisany
            if os.path.exists(folders_file):
                size = os.path.getsize(folders_file)
                print(f"✅ DEBUG: Plik został zapisany, rozmiar: {size} bajtów")
            else:
                print(f"❌ DEBUG: BŁĄD - plik nie został utworzony!")
        except Exception as e:
            print(f"❌ DEBUG: Błąd podczas zapisywania folderów: {e}")
            import traceback
            traceback.print_exc()
            
    def load_folders(self):
        """Wczytaj listę zaimportowanych folderów z pliku"""
        debug_msg = "🔍 DEBUG: load_folders() wywołane"
        print(debug_msg)
        # Loguj również do pliku
        try:
            with open("debug_log.txt", "a", encoding="utf-8") as f:
                f.write(f"{debug_msg}\n")
        except:
            pass
        try:
            # Użyj Application Support directory (tak jak audio_library.json)
            import os
            from pathlib import Path
            
            # Utwórz katalog Application Support dla BibliotekarzV2
            app_support_dir = Path.home() / "Library" / "Application Support" / "BibliotekarzV2"
            app_support_dir.mkdir(parents=True, exist_ok=True)
            
            folders_file = app_support_dir / "imported_folders.json"
            print(f"🔍 DEBUG: Sprawdzanie pliku {folders_file}")
            # Loguj również do pliku
            try:
                with open("debug_log.txt", "a", encoding="utf-8") as f:
                    f.write(f"🔍 DEBUG: Sprawdzanie pliku {folders_file}\n")
            except:
                pass
            if folders_file.exists():
                print(f"🔍 DEBUG: Plik istnieje, wczytywanie...")
                with open(folders_file, 'r', encoding='utf-8') as f:
                    loaded_folders = json.load(f)
                    print(f"🔍 DEBUG: Wczytano z JSON: {loaded_folders}")
            else:
                print(f"⚠️ DEBUG: Plik {folders_file} nie istnieje")
                
                # Sprawdź czy istnieje stary plik w dist/ lub głównym folderze
                old_locations = [
                    Path("/Users/bartosz/Documents/SKRYPTY/BIBLIOTEKARZ V2/dist/imported_folders.json"),
                    Path("/Users/bartosz/Documents/SKRYPTY/BIBLIOTEKARZ V2/imported_folders.json")
                ]
                
                migrated = False
                for old_file in old_locations:
                    if old_file.exists():
                        print(f"🔄 DEBUG: Znaleziono stary plik: {old_file}")
                        try:
                            # Migruj dane ze starego pliku
                            with open(old_file, 'r', encoding='utf-8') as f:
                                loaded_folders = json.load(f)
                                print(f"� DEBUG: Migracja danych: {loaded_folders}")
                                
                            # Zapisz do nowej lokalizacji
                            with open(folders_file, 'w', encoding='utf-8') as f:
                                json.dump(loaded_folders, f, ensure_ascii=False, indent=2)
                                print(f"✅ DEBUG: Dane zmigrowane do: {folders_file}")
                                
                            migrated = True
                            break
                        except Exception as e:
                            print(f"❌ DEBUG: Błąd migracji: {e}")
                
                if not migrated:
                    loaded_folders = []
                    print(f"🔍 DEBUG: Brak danych do migracji, używam pustej listy")
            
            if folders_file.exists():
                # Sprawdź które foldery nadal istnieją
                existing_folders = []
                for folder_path in loaded_folders:
                    print(f"🔍 DEBUG: Sprawdzanie folderu: {folder_path}")
                    if os.path.exists(folder_path):  # Sprawdź czy folder nadal istnieje
                        existing_folders.append(folder_path)
                        self.imported_folders.append(folder_path)
                        self.add_folder_to_tree(folder_path)
                        print(f"✅ DEBUG: Folder dodany: {folder_path}")
                    else:
                        print(f"⚠️ Folder {folder_path} już nie istnieje, pomijam")
                        
                # NIE emituj sygnału tutaj - sygnały nie są jeszcze podłączone!
                # Sygnał będzie emitowany później z audio_manager.load_library()
                
                # Aktualizuj listę folderów - usuń nieistniejące
                if len(existing_folders) != len(loaded_folders):
                    print(f"🔄 Aktualizuję listę folderów - usuwam {len(loaded_folders) - len(existing_folders)} nieistniejących")
                    self.save_folders()
                        
                print(f"📁 DEBUG: Wczytano {len(existing_folders)} folderów (bez emitowania sygnału)")
            else:
                print(f"⚠️ DEBUG: Plik {folders_file} nie istnieje")
        except Exception as e:
            print(f"❌ DEBUG: Błąd podczas wczytywania folderów: {e}")
            import traceback
            traceback.print_exc()
            self.imported_folders = []
