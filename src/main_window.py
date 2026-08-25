#!/usr/bin/env python3
"""
MainWindow - główne okno aplikacji
"""

import json
import time
from datetime import datetime
from pathlib import Path
from PySide6.QtWidgets import (QMainWindow, QVBoxLayout, QHBoxLayout, QWidget, QSplitter,
                              QMenuBar, QStatusBar, QFileDialog, QPushButton)
from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QAction, QShortcut

from src.widgets.left_panel import LeftPanel
from src.widgets.center_panel import CenterPanel
from src.widgets.bottom_panel import BottomPanel
from src.widgets.progress_dialog import ProgressDialog
from src.core.audio_manager import AudioManager
from src.core.playlist_manager import PlaylistManager
from src.core.protools_manager import get_protools_manager

class MainWindow(QMainWindow):
    """Główne okno aplikacji"""
    
    def __init__(self):
        super().__init__()
        self.settings = QSettings()
        self.audio_manager = AudioManager()
        self.playlist_manager = PlaylistManager()
        self.protools_manager = get_protools_manager()  # Pro Tools integration
        self.left_panel_visible = True
        self._left_panel_last_width = 300
        self.progress_dialog = None  # Dialog postępu importu
        
        self.init_ui()
        self.setup_menu()
        self.setup_shortcuts()
        self.load_settings()
        
    def init_ui(self):
        """Inicjalizacja interfejsu użytkownika"""
        self.setWindowTitle("BIBLIOTEKARZ V2 - Audio Library Manager")
        self.setMinimumSize(1200, 800)
        
        # Styl głównego okna - ciemny minimalistyczny
        self.setStyleSheet("""
            QMainWindow {
                background-color: #2b2b2b;
                border: none;
                color: #e0e0e0;
            }
            QSplitter::handle {
                background-color: #404040;
                border: none;
            }
            QSplitter::handle:horizontal {
                width: 2px;
                margin: 0px;
            }
            QSplitter::handle:vertical {
                height: 2px;
                margin: 0px;
            }
            QStatusBar {
                background-color: #2b2b2b;
                border-top: 1px solid #404040;
                color: #888;
                font-size: 11px;
                padding: 4px;
            }
            QMenuBar {
                background-color: #2b2b2b;
                color: #e0e0e0;
                border-bottom: 1px solid #404040;
            }
            QMenuBar::item {
                background-color: transparent;
                padding: 4px 8px;
            }
            QMenuBar::item:selected {
                background-color: #404040;
            }
            QMenu {
                background-color: #353535;
                color: #e0e0e0;
                border: 1px solid #555;
            }
            QMenu::item {
                padding: 6px 20px;
            }
            QMenu::item:selected {
                background-color: #4a4a4a;
            }
            QPushButton#leftPanelToggleButton {
                background-color: #343434;
                color: #cfcfcf;
                border: 1px solid #4a4a4a;
                border-radius: 8px;
                font-size: 11px;
                font-weight: 700;
                padding: 0;
            }
            QPushButton#leftPanelToggleButton:hover {
                background-color: #404040;
                border-color: #5a5a5a;
                color: #ffffff;
            }
        """)
        
        # Główny widget centralny
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Główny layout
        main_layout = QHBoxLayout(central_widget)
        main_layout.setSpacing(0)
        main_layout.setContentsMargins(0, 0, 0, 0)

        left_toggle_container = QWidget()
        left_toggle_layout = QVBoxLayout(left_toggle_container)
        left_toggle_layout.setContentsMargins(4, 10, 2, 10)
        left_toggle_layout.setSpacing(0)

        self.left_panel_toggle_button = QPushButton("◂")
        self.left_panel_toggle_button.setObjectName("leftPanelToggleButton")
        self.left_panel_toggle_button.setFixedSize(18, 48)
        self.left_panel_toggle_button.clicked.connect(self.toggle_left_panel)
        left_toggle_layout.addWidget(self.left_panel_toggle_button, 0, Qt.AlignTop)
        left_toggle_layout.addStretch()
        main_layout.addWidget(left_toggle_container)
        
        # Główny splitter (poziomy)
        self.main_splitter = QSplitter(Qt.Horizontal)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.splitterMoved.connect(self.on_main_splitter_moved)
        main_layout.addWidget(self.main_splitter, 1)
        
        # Panel lewy (import folderów + playlisty)
        self.left_panel = LeftPanel()
        self.main_splitter.addWidget(self.left_panel)
        
        # Panel środkowy z dolnym (pionowy splitter)
        right_splitter = QSplitter(Qt.Vertical)
        right_splitter.setChildrenCollapsible(False)
        self.main_splitter.addWidget(right_splitter)
        
        # Panel środkowy (lista plików z metadanymi)
        self.center_panel = CenterPanel()
        right_splitter.addWidget(self.center_panel)
        
        # Panel dolny (odtwarzacz + waveform)
        self.bottom_panel = BottomPanel()
        right_splitter.addWidget(self.bottom_panel)
        
        # Ustaw proporcje splitterów
        self.main_splitter.setSizes([300, 900])  # lewy panel 300px, reszta dla środka
        right_splitter.setSizes([500, 200])  # środek 500px, dół 200px

        self.update_left_panel_toggle_button()
        
        # Statusbar
        self.statusBar().showMessage("Gotowy")
        
        # Połącz sygnały między komponentami
        self.connect_signals()
        
    def setup_menu(self):
        """Konfiguracja menu"""
        menubar = self.menuBar()
        
        # Menu File
        file_menu = menubar.addMenu("&Plik")
        
        import_action = QAction("&Import folderów...", self)
        import_action.setShortcut(QKeySequence("Cmd+Shift+I"))  # Zmieniony skrót
        import_action.triggered.connect(self.left_panel.import_folders)
        file_menu.addAction(import_action)
        
        file_menu.addSeparator()
        
        exit_action = QAction("&Wyjście", self)
        exit_action.setShortcut(QKeySequence.Quit)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        # Menu Playback
        playback_menu = menubar.addMenu("&Odtwarzanie")
        
        play_pause_action = QAction("&Play/Pause", self)
        play_pause_action.setShortcut(Qt.Key_Space)
        play_pause_action.triggered.connect(self.bottom_panel.toggle_playback)
        playback_menu.addAction(play_pause_action)
        
        # Menu Tools
        tools_menu = menubar.addMenu("&Narzędzia")
        
        pro_tools_action = QAction("Wyślij do &Pro Tools", self)
        pro_tools_action.setShortcut(QKeySequence("Cmd+Shift+S"))
        pro_tools_action.triggered.connect(self.send_to_pro_tools)
        tools_menu.addAction(pro_tools_action)
        
        tools_menu.addSeparator()
        
        montage_action = QAction("🎬 &Tryb Montażu", self)
        montage_action.setShortcut(QKeySequence("Cmd+M"))
        montage_action.triggered.connect(self.open_montage_mode)
        tools_menu.addAction(montage_action)

        tools_menu.addSeparator()

        library_settings_action = QAction("Ustawienia &biblioteki...", self)
        library_settings_action.setShortcut(QKeySequence("Cmd+,"))
        library_settings_action.triggered.connect(self.center_panel.open_library_settings_dialog)
        tools_menu.addAction(library_settings_action)
        
    def setup_shortcuts(self):
        """Konfiguracja skrótów klawiszowych"""
        # Strzałki do nawigacji między plikami
        
        # Lewo/Prawo dla kompatybilności
        next_track_right = QShortcut(QKeySequence(Qt.Key_Right), self)
        next_track_right.activated.connect(self.on_next_track)
        
        prev_track_left = QShortcut(QKeySequence(Qt.Key_Left), self)
        prev_track_left.activated.connect(self.on_previous_track)
        
        # Góra/Dół - główna nawigacja w tabeli
        next_track_down = QShortcut(QKeySequence(Qt.Key_Down), self)
        next_track_down.activated.connect(self.on_next_track)
        
        prev_track_up = QShortcut(QKeySequence(Qt.Key_Up), self)
        prev_track_up.activated.connect(self.on_previous_track)
        
        # Enter do odtwarzania
        play_shortcut = QShortcut(QKeySequence(Qt.Key_Return), self)
        play_shortcut.activated.connect(self.play_selected_file)
        
        # === SKRÓT "S" - SPOT DO PRO TOOLS ===
        # Główny skrót - klawisz S (jak w Soundminer)
        spot_shortcut = QShortcut(QKeySequence(Qt.Key_S), self)
        spot_shortcut.activated.connect(self.spot_to_pro_tools)
        print("✅ Zarejestrowano skrót 'S' dla Spot do Pro Tools")
        
        # === SKRÓT "P" - PREVIEW W PRO TOOLS ===
        # Odtwarzanie przez Pro Tools (wyjście na HD OMNI itp.)
        preview_shortcut = QShortcut(QKeySequence(Qt.Key_P), self)
        preview_shortcut.activated.connect(self.preview_in_pro_tools)
        print("✅ Zarejestrowano skrót 'P' dla Preview w Pro Tools")
        
        # === SKRÓT "Shift+P" - ZATRZYMAJ PREVIEW W PRO TOOLS ===
        stop_preview_shortcut = QShortcut(QKeySequence(Qt.SHIFT | Qt.Key_P), self)
        stop_preview_shortcut.activated.connect(self.stop_pro_tools_preview)
        print("✅ Zarejestrowano skrót 'Shift+P' dla Stop Preview")
        
        # Cmd+Shift+S do Pro Tools - Spróbuj alternatywnie definicje
        print("REJESTRUJĘ SKRÓT Cmd+Shift+S dla Pro Tools...")
        
        # Metoda 1: StandardKey
        pro_tools_shortcut1 = QShortcut(QKeySequence("Ctrl+Shift+S"), self)
        pro_tools_shortcut1.activated.connect(self.on_pro_tools_shortcut)
        
        # Metoda 2: Różne warianty
        pro_tools_shortcut2 = QShortcut(QKeySequence(Qt.CTRL | Qt.SHIFT | Qt.Key_S), self)
        pro_tools_shortcut2.activated.connect(self.on_pro_tools_shortcut)
        
        # Metoda 3: String macOS-style
        pro_tools_shortcut3 = QShortcut(QKeySequence("Meta+Shift+S"), self)
        pro_tools_shortcut3.activated.connect(self.on_pro_tools_shortcut)
        
    def on_pro_tools_shortcut(self):
        """Metoda pomocnicza do debugowania skrótu Pro Tools"""
        print("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!")
        print("! SKRÓT PRO TOOLS WYWOŁANY!")
        print("! Czas:", datetime.now().strftime("%H:%M:%S.%f"))
        print("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!")
        self.send_to_pro_tools()
        
    def connect_signals(self):
        """Połącz sygnały między komponentami"""
        # Folder/playlista wybrana w lewym panelu -> filtruj środkowy panel
        self.left_panel.folder_selected.connect(self.center_panel.filter_by_folder)
        self.left_panel.playlist_selected.connect(self.center_panel.filter_by_playlist)
        
        # Plik wybrany w środkowym panelu -> obsługa z autoplay
        self.center_panel.file_selected.connect(self.on_file_selected)
        
        # Podwójne kliknięcie -> zawsze odtwarzaj
        self.center_panel.file_double_clicked.connect(self.on_file_double_clicked)
        
        # Informacja o liczbie zaznaczonych plików
        self.center_panel.files_selected.connect(self.update_selection_status)
        
        # Wyszukiwarka -> filtruj środkowy panel
        self.center_panel.search_changed.connect(self.center_panel.filter_by_search)
        
        # Głośność -> odtwarzacz
        self.center_panel.volume_changed.connect(self.bottom_panel.set_volume)
        
        # Import folderów -> pokazuj dialog postępu
        self.left_panel.folders_imported.connect(self.on_folders_imported)
        
        # Odświeżenie biblioteki (bez dialogu postępu) - np. po usunięciu folderu
        self.left_panel.library_refresh_requested.connect(self.on_library_refresh)
        
        # AudioManager sygnały postępu
        self.audio_manager.files_added.connect(self.center_panel.refresh_file_list)
        self.audio_manager.files_added.connect(self.left_panel.populate_folders_from_library)
        self.audio_manager.scanning_progress.connect(self.update_status)
        self.audio_manager.file_processed.connect(self.on_file_processed)
        self.audio_manager.scanning_folder_changed.connect(self.on_scanning_folder_changed)
        self.audio_manager.progress_update.connect(self.on_progress_update)
        self.audio_manager.scanning_finished.connect(self.on_scanning_finished)
        
        # Wczytaj bibliotekę po podłączeniu sygnałów
        self.audio_manager.load_library()
        QTimer.singleShot(0, self.sync_library_with_imported_folders)

    def sync_library_with_imported_folders(self):
        """Doskanuj foldery zapisane w UI, których nie ma jeszcze w cache biblioteki."""
        imported_folders = [
            folder
            for folder in getattr(self.left_panel, 'imported_folders', [])
            if folder and Path(folder).exists()
        ]

        missing_folders = [
            folder for folder in imported_folders
            if not self.audio_manager.get_files_in_folder(folder)
        ]

        if not missing_folders:
            return

        print(f"🔄 Doskanowuję brakujące foldery z zapisanych ustawień: {missing_folders}")
        self.update_status(f"Doskanowuję {len(missing_folders)} brakujących folderów...")
        self.audio_manager.add_folders(missing_folders)
        
    def on_folders_imported(self, folders):
        """Obsługa importu folderów - pokaż dialog postępu"""
        if not folders:
            # Jeśli nie ma folderów, wyczyść bibliotekę
            print("🗑️ Nie ma folderów - czyszczenie biblioteki...")
            self.audio_manager.clear_library()
            # Wyczyść waveform
            self.bottom_panel.clear_waveform()
            return
            
        # Stwórz dialog postępu
        self.progress_dialog = ProgressDialog(self)
        
        # Połącz sygnał anulowania
        self.progress_dialog.cancel_requested.connect(self.cancel_import)
        
        # Pokaż dialog
        self.progress_dialog.show()
        
        # Rozpocznij import
        self.audio_manager.add_folders(folders)
    
    def on_library_refresh(self, folders):
        """Obsługa odświeżenia biblioteki - BEZ dialogu postępu (np. po usunięciu folderu)"""
        if not folders:
            # Jeśli nie ma folderów, wyczyść bibliotekę
            print("🗑️ Nie ma folderów - czyszczenie biblioteki...")
            self.audio_manager.clear_library()
            # Wyczyść waveform
            self.bottom_panel.clear_waveform()
            return
        
        # Odśwież bibliotekę bez dialogu - cicho w tle
        print(f"🔄 Odświeżanie biblioteki z {len(folders)} folderami (bez dialogu)...")
        self.audio_manager.add_folders(folders)
        
    def on_file_processed(self, file_info):
        """Obsługa przetworzenia pojedynczego pliku"""
        if self.progress_dialog:
            self.progress_dialog.add_processed_file(file_info)
            
    def on_scanning_folder_changed(self, folder_path):
        """Obsługa zmiany skanowanego folderu"""
        if self.progress_dialog:
            self.progress_dialog.set_current_folder(folder_path)
            
    def on_progress_update(self, current, total):
        """Obsługa aktualizacji postępu"""
        if self.progress_dialog:
            if self.progress_dialog.total_files == 0:
                self.progress_dialog.set_total_files(total)
            
    def on_scanning_finished(self):
        """Obsługa zakończenia skanowania"""
        if self.progress_dialog:
            self.progress_dialog.set_completed()
            
    def cancel_import(self):
        """Anuluj import"""
        if self.audio_manager:
            self.audio_manager.stop_scanning()
        if self.progress_dialog:
            self.progress_dialog.close()
            self.progress_dialog = None
        
    def open_montage_mode(self):
        """Otwórz tryb montażu w nowym oknie"""
        # Close existing montage window if open
        if hasattr(self, '_montage_window') and self._montage_window is not None:
            try:
                self._montage_window.close()
                self._montage_window.deleteLater()
            except Exception:
                pass
            self._montage_window = None

        from src.widgets.montage_window import MontageWindow
        
        # Przekaż pliki z biblioteki
        library_files = self.audio_manager.get_all_files() if hasattr(self.audio_manager, 'get_all_files') else self.center_panel.all_files
        
        # Przekaż foldery i playlisty
        folders_data = list(self.left_panel.imported_folders) if hasattr(self.left_panel, 'imported_folders') else []
        
        # Use left_panel.playlists directly (playlists.json in CWD)
        # playlist_manager uses Application Support path which may be empty
        playlists_data = {}
        if hasattr(self.left_panel, 'playlists') and self.left_panel.playlists:
            playlists_data = dict(self.left_panel.playlists)
        elif hasattr(self, 'playlist_manager'):
            for pl_name in self.playlist_manager.get_all_playlists():
                playlists_data[pl_name] = self.playlist_manager.get_playlist_files(pl_name)
        
        self._montage_window = MontageWindow(
            library_files=library_files,
            folders_data=folders_data,
            playlists_data=playlists_data,
            parent=None)
        self._montage_window.showMaximized()
        print("🎬 Otwarto Tryb Montażu")
        
    def send_to_pro_tools(self):
        """Wyślij wybrany plik do Pro Tools"""
        print("========== SEND_TO_PRO_TOOLS WYWOŁANA! ==========")
        print("CZASSTEMPLA:", datetime.now().strftime("%H:%M:%S.%f"))
        
        # Sprawdź, czy w ogóle mamy pliki
        print(f"LICZBA PLIKÓW W TABELI: {len(self.center_panel.current_files)}")
        
        selected_file = self.center_panel.get_selected_file()
        print(f"WYBRANY PLIK: {selected_file}")
        
        if selected_file:
            print("WYSYŁANIE DO PRO TOOLS...")
            result = self.audio_manager.send_to_pro_tools(selected_file)
            print(f"REZULTAT WYSYŁANIA: {result}")
            
            # Sprawdź zawartość schowka po operacji
            try:
                import subprocess
                clipboard_content = subprocess.run(['pbpaste'], capture_output=True, text=True, check=True)
                print(f"📋 ZAWARTOŚĆ SCHOWKA PO OPERACJI: {clipboard_content.stdout}")
            except:
                print("❌ Nie można sprawdzić zawartości schowka")
            
            self.statusBar().showMessage(f"Wysłano do Pro Tools: {selected_file.get('name', 'Unknown')}", 5000)
        else:
            print("BRAK WYBRANEGO PLIKU!")
            self.statusBar().showMessage("Najpierw wybierz plik", 3000)
        print("=================================================")
        
    def spot_to_pro_tools(self):
        """
        Spot wybranego pliku/zaznaczenia do Pro Tools timeline (skrót S)
        Jak w Soundminer - wrzuca plik w miejsce edit cursor
        Uwzględnia: wybrany kanał, zaznaczenie, reverse - tak jak drag
        """
        print("========== SPOT TO PRO TOOLS (S) ==========")
        print("Czas:", datetime.now().strftime("%H:%M:%S.%f"))
        
        # Pobierz wybrany plik
        selected_file = self.center_panel.get_selected_file()
        
        if not selected_file:
            print("❌ Brak wybranego pliku!")
            self.statusBar().showMessage("Najpierw wybierz plik do spot", 3000)
            return
            
        print(f"📁 Wybrany plik: {selected_file.get('name', 'Unknown')}")
        
        # Pobierz aktualny plik (może być reverse) i wybrany kanał
        current_file = None
        selected_channel = "ALL"
        
        if hasattr(self.bottom_panel, 'player') and self.bottom_panel.player.current_file:
            current_file = self.bottom_panel.player.current_file
        
        if hasattr(self.bottom_panel, 'waveform_widget'):
            selected_channel = self.bottom_panel.waveform_widget.selected_channel
            
        print(f"🔊 Wybrany kanał: {selected_channel}")
        if current_file:
            print(f"📄 Aktualny plik: {current_file}")
        
        # Sprawdź czy mamy zaznaczenie w waveform
        selection_bounds = None
        is_reversed = False
        
        if hasattr(self.bottom_panel, 'waveform_widget'):
            waveform = self.bottom_panel.waveform_widget
            
            # Sprawdź zaznaczenie
            if waveform.has_selection():
                selection_bounds = waveform.get_selection_bounds()
                is_reversed = waveform.selection_reversed
                print(f"📐 Zaznaczenie: {selection_bounds[0]:.2f}s - {selection_bounds[1]:.2f}s")
                if is_reversed:
                    print("🔄 Zaznaczenie odwrócone")
            elif hasattr(waveform, 'file_reversed') and waveform.file_reversed:
                # Cały plik odwrócony
                is_reversed = True
                print("🔄 Cały plik odwrócony")
        
        # Sprawdź opcję spot na istniejące ślady
        spot_to_existing = self.center_panel.is_spot_to_existing_enabled()
        if spot_to_existing:
            print("📍 Spot na istniejący ślad (zaznaczony w Pro Tools)")
        
        # Wykonaj spot przez ProToolsManager
        success, message = self.protools_manager.spot_file(
            file_info=selected_file,
            current_file=current_file,
            selected_channel=selected_channel,
            selection_bounds=selection_bounds,
            is_reversed=is_reversed,
            to_existing_track=spot_to_existing
        )
        
        if success:
            print(f"✅ {message}")
            self.statusBar().showMessage(f"🎵 Spot: {message}", 5000)
        else:
            print(f"❌ {message}")
            self.statusBar().showMessage(f"❌ Spot błąd: {message}", 5000)
            
        print("============================================")
        
    def preview_in_pro_tools(self):
        """
        Preview wybranego pliku przez Pro Tools (skrót P)
        Pozwala na odsłuch przez wyjścia audio Pro Tools (HD OMNI, HDX itp.)
        """
        print("========== PREVIEW IN PRO TOOLS (P) ==========")
        print("Czas:", datetime.now().strftime("%H:%M:%S.%f"))
        
        # Pobierz wybrany plik
        selected_file = self.center_panel.get_selected_file()
        
        if not selected_file:
            print("❌ Brak wybranego pliku!")
            self.statusBar().showMessage("Najpierw wybierz plik do preview", 3000)
            return
            
        file_path = selected_file.get('path', '')
        print(f"📁 Wybrany plik: {selected_file.get('name', 'Unknown')}")
        print(f"📄 Ścieżka: {file_path}")
        
        if not file_path:
            self.statusBar().showMessage("❌ Brak ścieżki do pliku", 3000)
            return
        
        # Wykonaj preview przez ProToolsManager
        success, message = self.protools_manager.preview_in_protools(file_path)
        
        if success:
            print(f"✅ {message}")
            self.statusBar().showMessage(f"🎧 Preview: {message}", 5000)
        else:
            print(f"❌ {message}")
            self.statusBar().showMessage(f"❌ Preview błąd: {message}", 5000)
            
        print("===============================================")
        
    def stop_pro_tools_preview(self):
        """
        Zatrzymaj preview w Pro Tools (skrót Shift+P)
        """
        print("========== STOP PRO TOOLS PREVIEW (Shift+P) ==========")
        
        success, message = self.protools_manager.stop_protools_preview()
        
        if success:
            print(f"✅ {message}")
            self.statusBar().showMessage(f"⏹️ {message}", 3000)
        else:
            print(f"❌ {message}")
            self.statusBar().showMessage(f"❌ Stop błąd: {message}", 3000)
            
        print("======================================================")
        
    def play_selected_file(self):
        """Odtwórz wybrany plik"""
        selected_file = self.center_panel.get_selected_file()
        if selected_file:
            file_path = selected_file.get('path', '') if isinstance(selected_file, dict) else selected_file
            if file_path:
                self.bottom_panel.load_and_play_file(file_path)
            
    def update_selection_status(self, selected_count):
        """Aktualizuj status bar z informacją o zaznaczonych plikach"""
        if selected_count == 0:
            self.statusBar().showMessage("Gotowy")
        elif selected_count == 1:
            self.statusBar().showMessage("Zaznaczono 1 plik")
        else:
            self.statusBar().showMessage(f"Zaznaczono {selected_count} plików")
            
    def update_status(self, message):
        """Aktualizuj status bar"""
        self.statusBar().showMessage(message)

    def update_left_panel_toggle_button(self):
        """Zaktualizuj wygląd przycisku zwijania lewego panelu."""
        if not hasattr(self, 'left_panel_toggle_button'):
            return

        if self.left_panel_visible:
            self.left_panel_toggle_button.setText('◂')
            self.left_panel_toggle_button.setToolTip('Ukryj lewy panel')
        else:
            self.left_panel_toggle_button.setText('▸')
            self.left_panel_toggle_button.setToolTip('Pokaż lewy panel')

    def apply_left_panel_visibility(self):
        """Pokaż lub ukryj lewy panel i odtwórz jego szerokość."""
        total_width = sum(self.main_splitter.sizes()) or 1200

        if self.left_panel_visible:
            self.left_panel.show()
            left_width = max(220, self._left_panel_last_width)
            self.main_splitter.setSizes([left_width, max(600, total_width - left_width)])
        else:
            sizes = self.main_splitter.sizes()
            if sizes and sizes[0] > 0:
                self._left_panel_last_width = sizes[0]
            self.left_panel.hide()
            self.main_splitter.setSizes([0, total_width])

        self.update_left_panel_toggle_button()

    def toggle_left_panel(self):
        """Przełącz widoczność lewego panelu."""
        self.left_panel_visible = not self.left_panel_visible
        self.settings.setValue('left_panel_visible', self.left_panel_visible)
        self.apply_left_panel_visibility()

    def on_main_splitter_moved(self, *_args):
        """Zapamiętaj szerokość lewego panelu po zmianie splitterem."""
        if not self.left_panel_visible:
            return

        sizes = self.main_splitter.sizes()
        if len(sizes) >= 2 and sizes[0] > 0:
            self._left_panel_last_width = sizes[0]
            self.settings.setValue('left_panel_width', self._left_panel_last_width)
        
    def load_settings(self):
        """Wczytaj ustawienia aplikacji"""
        # Przywróć geometrię okna
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

        self._left_panel_last_width = int(self.settings.value('left_panel_width', 300, type=int) or 300)
        self.left_panel_visible = self.settings.value('left_panel_visible', True, type=bool)
            
        # Przywróć stan splitterów
        main_splitter_state = self.settings.value("main_splitter")
        if main_splitter_state:
            self.main_splitter.restoreState(main_splitter_state)

        self.apply_left_panel_visibility()
            
    def closeEvent(self, event):
        """Zapisz ustawienia przy zamykaniu"""
        # Zapisz geometrię okna
        self.settings.setValue("geometry", self.saveGeometry())
        
        # Zapisz stan splitterów
        self.settings.setValue("main_splitter", self.main_splitter.saveState())
        self.settings.setValue('left_panel_visible', self.left_panel_visible)
        self.settings.setValue('left_panel_width', self._left_panel_last_width)
        
        # Zatrzymaj odtwarzanie
        self.bottom_panel.stop_playback()
        
        # Zapisz bibliotekę audio
        if hasattr(self, 'audio_manager') and self.audio_manager:
            self.audio_manager.save_library()
            # Zatrzymaj skanowanie, jeśli trwa
            self.audio_manager.stop_scanning()
        
        event.accept()
        
    def on_file_selected(self, file_path):
        """Obsługa wyboru pliku z autoplay"""
        if not file_path:
            return
            
        # Jeśli autoplay jest włączony, zatrzymaj obecne odtwarzanie
        if self.bottom_panel.is_autoplay_enabled():
            self.bottom_panel.stop_playback()
        
        # Zawsze załaduj plik
        self.bottom_panel.load_file(file_path)
        
        # Jeśli autoplay jest włączony, rozpocznij odtwarzanie z małym opóźnieniem
        if self.bottom_panel.is_autoplay_enabled():
            print(f"🎵 Autoplay: Odtwarzam {Path(file_path).name}")
            # Użyj QTimer.singleShot dla małego opóźnienia
            QTimer.singleShot(150, self.bottom_panel.play)
            
    def on_file_double_clicked(self, file_path):
        """Obsługa podwójnego kliknięcia - zawsze odtwarza"""
        if not file_path:
            return
            
        print(f"🎵 Podwójne kliknięcie: Odtwarzam {Path(file_path).name}")
        self.bottom_panel.load_file(file_path)
        # Małe opóźnienie dla podwójnego kliknięcia też
        QTimer.singleShot(100, self.bottom_panel.play)
        
    def on_next_track(self):
        """Obsługa strzałki w prawo z autoplay"""
        self.center_panel.select_next_file()
        # on_file_selected zostanie wywołane automatycznie przez sygnał
            
    def on_previous_track(self):
        """Obsługa strzałki w lewo z autoplay"""
        self.center_panel.select_previous_file()
        # on_file_selected zostanie wywołane automatycznie przez sygnał
