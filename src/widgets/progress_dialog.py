"""
Dialog paska postępu dla importu plików audio
"""

from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
                              QProgressBar, QPushButton, QTextEdit)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QFont

class ProgressDialog(QDialog):
    """Dialog pokazujący postęp importu plików"""
    
    cancel_requested = Signal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import plików audio")
        self.setModal(True)
        self.setMinimumSize(500, 350)
        self.resize(600, 400)
        
        # Dane postępu
        self.total_files = 0
        self.processed_files = 0
        self.current_folder = ""
        
        self.init_ui()
        
    def init_ui(self):
        """Inicjalizacja interfejsu dialogu postępu"""
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Styl ciemny
        self.setStyleSheet("""
            QDialog {
                background-color: #2b2b2b;
                color: #e0e0e0;
            }
            QLabel {
                color: #e0e0e0;
                font-size: 13px;
            }
            QProgressBar {
                border: 2px solid #555;
                border-radius: 6px;
                background-color: #404040;
                text-align: center;
                font-weight: bold;
                color: #e0e0e0;
            }
            QProgressBar::chunk {
                background-color: #4a90e2;
                border-radius: 4px;
            }
            QPushButton {
                background-color: #404040;
                border: 1px solid #555;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 12px;
                color: #e0e0e0;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #4a4a4a;
                border-color: #666;
            }
            QPushButton:pressed {
                background-color: #505050;
            }
            QTextEdit {
                background-color: #1e1e1e;
                border: 1px solid #555;
                border-radius: 6px;
                color: #e0e0e0;
                font-family: 'SF Mono', 'Monaco', 'Consolas', monospace;
                font-size: 11px;
            }
        """)
        
        # Nagłówek
        title_label = QLabel("Importowanie plików audio...")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setWeight(QFont.Weight.Bold)
        title_label.setFont(title_font)
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)
        
        # Status aktualnego folderu
        self.folder_label = QLabel("Przygotowywanie...")
        self.folder_label.setWordWrap(True)
        layout.addWidget(self.folder_label)
        
        # Pasek postępu główny
        progress_layout = QVBoxLayout()
        
        self.overall_label = QLabel("Postęp ogólny: 0 / 0 plików")
        progress_layout.addWidget(self.overall_label)
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        progress_layout.addWidget(self.progress_bar)
        
        layout.addLayout(progress_layout)
        
        # Informacje szczegółowe
        details_label = QLabel("Szczegóły:")
        layout.addWidget(details_label)
        
        self.details_text = QTextEdit()
        self.details_text.setMaximumHeight(120)
        self.details_text.setReadOnly(True)
        layout.addWidget(self.details_text)
        
        # Statystyki
        stats_layout = QHBoxLayout()
        
        self.stats_label = QLabel("Znalezione pliki: 0 | Błędy: 0")
        stats_layout.addWidget(self.stats_label)
        
        stats_layout.addStretch()
        
        # Przycisk anuluj
        self.cancel_button = QPushButton("Anuluj")
        self.cancel_button.clicked.connect(self.cancel_requested.emit)
        stats_layout.addWidget(self.cancel_button)
        
        layout.addLayout(stats_layout)
        
        # Timer do odświeżania interfejsu
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.update_display)
        self.update_timer.start(100)  # Odświeżaj co 100ms
        
    def set_total_files(self, total):
        """Ustaw całkowitą liczbę plików do przetworzenia"""
        self.total_files = total
        self.progress_bar.setMaximum(total if total > 0 else 1)
        self.progress_bar.setFormat(f"%v / {total} (%p%)")
        self.update_display()
        
    def set_current_folder(self, folder_path):
        """Ustaw aktualnie przetwarzany folder"""
        self.current_folder = folder_path
        self.folder_label.setText(f"Skanowanie: {folder_path}")
        
    def set_progress(self, current_files):
        """Ustaw aktualny postęp przetwarzania"""
        self.processed_files = current_files
        self.update_display()
        
    def add_processed_file(self, file_info):
        """Dodaj przetworzony plik"""
        self.processed_files += 1
        
        # Dodaj do logu szczegółów
        file_name = file_info.get('name', 'Nieznany')
        file_format = file_info.get('format', 'unknown')
        duration = file_info.get('duration', 0)
        
        duration_str = f"{int(duration//60):02d}:{int(duration%60):02d}" if duration > 0 else "00:00"
        
        log_entry = f"✓ {file_name}.{file_format} ({duration_str})"
        self.details_text.append(log_entry)
        
        # Przewiń na dół
        scrollbar = self.details_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        
        self.update_display()
        
    def add_error(self, file_path, error_msg):
        """Dodaj błąd do logu"""
        log_entry = f"✗ Błąd: {file_path} - {error_msg}"
        self.details_text.append(log_entry)
        
        # Przewiń na dół
        scrollbar = self.details_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        
    def update_display(self):
        """Odśwież wyświetlane informacje"""
        # Aktualizuj pasek postępu - ustawiamy wartość na liczbę przetworzonych plików
        # (maximum jest ustawiony na total_files w set_total_files)
        if self.total_files > 0:
            self.progress_bar.setValue(self.processed_files)
        else:
            self.progress_bar.setValue(0)
            
        # Aktualizuj etykiety
        self.overall_label.setText(f"Postęp ogólny: {self.processed_files} / {self.total_files} plików")
        
        # Liczba błędów z logu
        log_text = self.details_text.toPlainText()
        error_count = log_text.count("✗ Błąd:")
        success_count = log_text.count("✓")
        
        self.stats_label.setText(f"Znalezione pliki: {success_count} | Błędy: {error_count}")
        
    def set_completed(self):
        """Oznacz import jako zakończony"""
        self.folder_label.setText("Import zakończony!")
        self.cancel_button.setText("Zamknij")
        self.cancel_button.clicked.disconnect()
        self.cancel_button.clicked.connect(self.accept)
        
        # Ustaw pasek na 100%
        if self.total_files > 0:
            self.progress_bar.setValue(self.total_files)
        
        # Zatrzymaj timer
        self.update_timer.stop()
        
    def closeEvent(self, event):
        """Obsługa zamknięcia okna"""
        self.cancel_requested.emit()
        super().closeEvent(event)
