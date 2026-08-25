"""
Panel górny - wyszukiwarka, wyjście audio, głośność, autoplay
"""

from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QLineEdit, 
                              QComboBox, QSlider, QCheckBox, QLabel, QPushButton)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QIcon

try:
    import sounddevice as sd
    SOUNDDEVICE_AVAILABLE = True
except ImportError:
    SOUNDDEVICE_AVAILABLE = False
    print("⚠️ sounddevice nie jest zainstalowane - używam podstawowej listy urządzeń")

class TopPanel(QWidget):
    """Panel górny z kontrolami aplikacji"""
    
    search_changed = Signal(str)  # Sygnał zmiany wyszukiwania
    volume_changed = Signal(float)  # Sygnał zmiany głośności
    
    def __init__(self):
        super().__init__()
        self.search_timer = QTimer()
        self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self.emit_search_changed)
        
        self.init_ui()
        
    def init_ui(self):
        """Inicjalizacja interfejsu panelu górnego"""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)
        
        # Wyszukiwarka (po lewej)
        search_layout = QHBoxLayout()
        
        search_label = QLabel("Szukaj:")
        search_label.setStyleSheet("color: #666; font-size: 11px; background: transparent;")
        search_layout.addWidget(search_label)
        
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Pliki i metadane...")
        self.search_input.setMinimumWidth(300)
        self.search_input.setStyleSheet("border: 1px solid #ccc; border-radius: 4px; padding: 4px;")
        self.search_input.textChanged.connect(self.on_search_changed)
        search_layout.addWidget(self.search_input)
        
        layout.addLayout(search_layout)
        
        # Spacer
        layout.addStretch()
        
        # Autoplay checkbox
        self.autoplay_checkbox = QCheckBox("Auto Play")
        self.autoplay_checkbox.setChecked(True)
        self.autoplay_checkbox.setStyleSheet("color: #333; font-size: 11px;")
        layout.addWidget(self.autoplay_checkbox)

        # Separator
        layout.addWidget(self.create_separator())
        
        # Pro Tools: Spot na istniejące ślady
        self.spot_to_existing_checkbox = QCheckBox("Spot→Istniejący ślad")
        self.spot_to_existing_checkbox.setChecked(False)
        self.spot_to_existing_checkbox.setToolTip("Zaznacz aby wrzucać pliki na zaznaczony ślad zamiast tworzyć nowy")
        self.spot_to_existing_checkbox.setStyleSheet("color: #333; font-size: 11px;")
        layout.addWidget(self.spot_to_existing_checkbox)

        # Separator
        layout.addWidget(self.create_separator())        # Kontrola głośności
        volume_layout = QVBoxLayout()
        volume_label = QLabel("Głośność")
        volume_label.setAlignment(Qt.AlignCenter)
        volume_label.setStyleSheet("background: transparent;")
        volume_layout.addWidget(volume_label)
        
        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setMinimum(0)
        self.volume_slider.setMaximum(100)
        self.volume_slider.setValue(70)
        self.volume_slider.setMinimumWidth(100)
        self.volume_slider.valueChanged.connect(self.on_volume_changed)
        volume_layout.addWidget(self.volume_slider)
        
        self.volume_label = QLabel("70%")
        self.volume_label.setAlignment(Qt.AlignCenter)
        self.volume_label.setMinimumWidth(30)
        self.volume_label.setStyleSheet("background: transparent;")
        volume_layout.addWidget(self.volume_label)
        
        layout.addLayout(volume_layout)
        
        # Separator
        layout.addWidget(self.create_separator())
        
        # Wyjście audio
        audio_output_layout = QVBoxLayout()
        output_label = QLabel("Wyjście Audio")
        output_label.setAlignment(Qt.AlignCenter)
        output_label.setStyleSheet("background: transparent;")
        audio_output_layout.addWidget(output_label)
        
        self.audio_output_combo = QComboBox()
        self.audio_output_combo.setMinimumWidth(150)
        self.populate_audio_outputs()
        audio_output_layout.addWidget(self.audio_output_combo)
        
        refresh_button = QPushButton("🔄")
        refresh_button.setMaximumWidth(30)
        refresh_button.clicked.connect(self.populate_audio_outputs)
        refresh_button.setToolTip("Odśwież listę urządzeń audio")
        audio_output_layout.addWidget(refresh_button)
        
        layout.addLayout(audio_output_layout)
        
        # Ustaw wysokość panelu
        self.setMaximumHeight(80)
        self.setMinimumHeight(80)
        
    def create_separator(self):
        """Tworzy separator wizualny"""
        separator = QWidget()
        separator.setFixedWidth(1)
        separator.setStyleSheet("background-color: #ccc;")
        return separator
        
    def on_search_changed(self):
        """Obsługa zmiany tekstu wyszukiwania (z opóźnieniem)"""
        self.search_timer.stop()
        self.search_timer.start(300)  # 300ms opóźnienia
        
    def emit_search_changed(self):
        """Emituj sygnał zmiany wyszukiwania"""
        search_text = self.search_input.text().strip()
        self.search_changed.emit(search_text)
        
    def on_volume_changed(self, value):
        """Obsługa zmiany głośności"""
        self.volume_label.setText(f"{value}%")
        # Emituj sygnał zmiany głośności (0.0 - 1.0)
        volume_ratio = value / 100.0
        self.volume_changed.emit(volume_ratio)
        
    def populate_audio_outputs(self):
        """Wypełnij listę dostępnych wyjść audio na macOS"""
        self.audio_output_combo.clear()
        
        # Dodaj domyślne wyjście systemowe
        self.audio_output_combo.addItem("🔊 Domyślne wyjście systemowe", "default")
        
        try:
            if SOUNDDEVICE_AVAILABLE:
                # Pobierz listę wszystkich urządzeń audio
                devices = sd.query_devices()
                
                # Znajdź domyślne urządzenie wyjściowe
                default_output = sd.default.device[1]  # [input, output]
                
                print("\n🎧 Wykryte urządzenia wyjściowe audio:")
                print("=" * 50)
                
                added_devices = set()  # Unikaj duplikatów
                
                for idx, device in enumerate(devices):
                    # Sprawdź czy to urządzenie wyjściowe (ma kanały wyjściowe)
                    if device['max_output_channels'] > 0:
                        device_name = device['name']
                        
                        # Unikaj duplikatów
                        if device_name in added_devices:
                            continue
                        added_devices.add(device_name)
                        
                        # Formatuj informacje o urządzeniu
                        channels = device['max_output_channels']
                        sample_rate = int(device['default_samplerate'])
                        
                        # Oznacz domyślne urządzenie
                        if idx == default_output:
                            display_name = f"⭐ {device_name} ({channels}ch, {sample_rate}Hz)"
                        else:
                            display_name = f"🔈 {device_name} ({channels}ch, {sample_rate}Hz)"
                        
                        self.audio_output_combo.addItem(display_name, idx)
                        print(f"  [{idx}] {device_name}")
                        print(f"      Kanały: {channels}, Sample Rate: {sample_rate}Hz")
                        
                print("=" * 50)
                print(f"✅ Znaleziono {len(added_devices)} urządzeń wyjściowych\n")
                
            else:
                # Fallback jeśli sounddevice nie jest dostępne
                self.audio_output_combo.addItem("🔈 MacBook Pro Speakers", "builtin")
                self.audio_output_combo.addItem("🎧 Słuchawki", "headphones")
                print("⚠️ sounddevice niedostępne - używam podstawowej listy")
                
        except Exception as e:
            print(f"❌ Błąd podczas wykrywania urządzeń audio: {e}")
            # Dodaj podstawowe opcje w razie błędu
            self.audio_output_combo.addItem("🔈 MacBook Pro Speakers", "builtin")
            self.audio_output_combo.addItem("🎧 Słuchawki", "headphones")
            
    def get_current_volume(self):
        """Zwróć aktualną głośność (0-100)"""
        return self.volume_slider.value()
        
    def get_current_audio_output(self):
        """Zwróć aktualnie wybrane wyjście audio"""
        return self.audio_output_combo.currentData()
        
    def is_autoplay_enabled(self):
        """Sprawdź czy autoplay jest włączony"""
        return self.autoplay_checkbox.isChecked()
        
    def get_search_text(self):
        """Zwróć aktualny tekst wyszukiwania"""
        return self.search_input.text().strip()
        
    def clear_search(self):
        """Wyczyść wyszukiwarkę"""
        self.search_input.clear()
        
    def is_spot_to_existing_enabled(self):
        """Sprawdź czy spot ma iść na istniejące ślady"""
        return self.spot_to_existing_checkbox.isChecked()
