"""
Panel środkowy - lista plików z metadanymi
"""

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget,
                              QTableWidgetItem, QHeaderView, QAbstractItemView,
                              QSplitter, QTextEdit, QLabel, QLineEdit, QSlider, QComboBox,
                              QCheckBox, QPushButton, QFrame, QScrollArea, QGroupBox,
                              QFormLayout, QGridLayout, QDialog, QDialogButtonBox,
                              QTabWidget, QMessageBox, QSizePolicy, QMenu)
from PySide6.QtCore import Qt, Signal, QTimer, QMimeData, QUrl, QEvent, QSettings
from PySide6.QtGui import QFont, QPixmap, QPainter, QFontMetrics, QDrag, QColor, QDoubleValidator
from pathlib import Path
from datetime import datetime
import json
import os
try:
    from mutagen import File as MutagenFile
except ImportError:
    MutagenFile = None

try:
    import sounddevice as sd
    SOUNDDEVICE_AVAILABLE = True
except ImportError:
    SOUNDDEVICE_AVAILABLE = False


COLUMN_DEFINITIONS = [
    {'id': 'name', 'label': 'Name', 'default_visible': True, 'default_width': 260},
    {'id': 'description', 'label': 'Description', 'default_visible': True, 'default_width': 420},
    {'id': 'sound_type', 'label': 'Kategoria', 'default_visible': True, 'default_width': 110},
    {'id': 'sound_types', 'label': 'Tagi', 'default_visible': False, 'default_width': 220},
    {'id': 'power_label', 'label': 'Moc', 'default_visible': True, 'default_width': 90},
    {'id': 'power_level', 'label': 'Moc lvl', 'default_visible': False, 'default_width': 80},
    {'id': 'space_label', 'label': 'Przestrzeń', 'default_visible': True, 'default_width': 100},
    {'id': 'space_level', 'label': 'Pogłos lvl', 'default_visible': False, 'default_width': 90},
    {'id': 'estimated_reverb_sec', 'label': 'Pogłos [s]', 'default_visible': False, 'default_width': 95},
    {'id': 'duration', 'label': 'Duration', 'default_visible': True, 'default_width': 90},
    {'id': 'duration_bucket', 'label': 'Długość', 'default_visible': False, 'default_width': 100},
    {'id': 'channels', 'label': 'Channels', 'default_visible': True, 'default_width': 80},
    {'id': 'sample_rate', 'label': 'Sample Rate', 'default_visible': False, 'default_width': 100},
    {'id': 'bit_depth', 'label': 'Bit Depth', 'default_visible': False, 'default_width': 90},
    {'id': 'peak_db', 'label': 'Peak dBFS', 'default_visible': False, 'default_width': 95},
    {'id': 'rms_db', 'label': 'RMS dB', 'default_visible': False, 'default_width': 90},
    {'id': 'lufs_integrated', 'label': 'LUFS', 'default_visible': False, 'default_width': 85},
    {'id': 'dynamic_range_db', 'label': 'Dyn Range', 'default_visible': False, 'default_width': 95},
    {'id': 'transient_density', 'label': 'Transjenty/s', 'default_visible': False, 'default_width': 105},
    {'id': 'spectral_centroid_hz', 'label': 'Centroid Hz', 'default_visible': False, 'default_width': 105},
    {'id': 'spectral_bandwidth_hz', 'label': 'Bandwidth Hz', 'default_visible': False, 'default_width': 115},
    {'id': 'spectral_rolloff_hz', 'label': 'Rolloff Hz', 'default_visible': False, 'default_width': 105},
    {'id': 'zero_crossing_rate', 'label': 'ZeroCross', 'default_visible': False, 'default_width': 95},
    {'id': 'name_pl', 'label': 'Nazwa PL', 'default_visible': False, 'default_width': 160},
    {'id': 'name_en', 'label': 'Nazwa EN', 'default_visible': False, 'default_width': 160},
    {'id': 'source_file', 'label': 'Source File', 'default_visible': False, 'default_width': 280},
    {'id': 'export_date', 'label': 'Export Date', 'default_visible': False, 'default_width': 160},
    {'id': 'folder', 'label': 'Folder', 'default_visible': False, 'default_width': 240},
    {'id': 'format', 'label': 'Format', 'default_visible': True, 'default_width': 80},
    {'id': 'size', 'label': 'Size', 'default_visible': True, 'default_width': 90},
]

COLUMN_DEFINITION_MAP = {definition['id']: definition for definition in COLUMN_DEFINITIONS}

FILTER_SECTION_DEFINITIONS = [
    {'id': 'categories', 'label': 'Kategorie i tagi', 'default_visible': True},
    {'id': 'time_reverb', 'label': 'Czas i pogłos', 'default_visible': True},
    {'id': 'loudness', 'label': 'Głośność i dynamika', 'default_visible': False},
    {'id': 'spectral', 'label': 'Spektrum i transjenty', 'default_visible': False},
    {'id': 'technical', 'label': 'Techniczne', 'default_visible': False},
]

FILTER_SECTION_MAP = {definition['id']: definition for definition in FILTER_SECTION_DEFINITIONS}

RANGE_FILTER_DEFINITIONS = [
    {'id': 'duration', 'label': 'Czas [s]', 'section': 'time_reverb', 'minimum': 0.0, 'maximum': 36000.0, 'decimals': 2},
    {'id': 'estimated_reverb_sec', 'label': 'Pogłos [s]', 'section': 'time_reverb', 'minimum': 0.0, 'maximum': 36000.0, 'decimals': 2},
    {'id': 'peak_db', 'label': 'Peak [dBFS]', 'section': 'loudness', 'minimum': -120.0, 'maximum': 12.0, 'decimals': 2},
    {'id': 'rms_db', 'label': 'RMS [dB]', 'section': 'loudness', 'minimum': -120.0, 'maximum': 12.0, 'decimals': 2},
    {'id': 'lufs_integrated', 'label': 'LUFS', 'section': 'loudness', 'minimum': -120.0, 'maximum': 12.0, 'decimals': 2},
    {'id': 'dynamic_range_db', 'label': 'Dynamic range', 'section': 'loudness', 'minimum': 0.0, 'maximum': 200.0, 'decimals': 2},
    {'id': 'transient_density', 'label': 'Transj./s', 'section': 'spectral', 'minimum': 0.0, 'maximum': 1000.0, 'decimals': 2},
    {'id': 'spectral_centroid_hz', 'label': 'Centroid', 'section': 'spectral', 'minimum': 0.0, 'maximum': 50000.0, 'decimals': 2},
    {'id': 'spectral_bandwidth_hz', 'label': 'Bandwidth', 'section': 'spectral', 'minimum': 0.0, 'maximum': 50000.0, 'decimals': 2},
    {'id': 'spectral_rolloff_hz', 'label': 'Rolloff', 'section': 'spectral', 'minimum': 0.0, 'maximum': 50000.0, 'decimals': 2},
    {'id': 'zero_crossing_rate', 'label': 'Zero-cross', 'section': 'spectral', 'minimum': 0.0, 'maximum': 100000.0, 'decimals': 2},
    {'id': 'sample_rate', 'label': 'Sample rate', 'section': 'technical', 'minimum': 0.0, 'maximum': 384000.0, 'decimals': 0},
    {'id': 'bit_depth', 'label': 'Bit depth', 'section': 'technical', 'minimum': 0.0, 'maximum': 128.0, 'decimals': 0},
    {'id': 'channels', 'label': 'Channels', 'section': 'technical', 'minimum': 0.0, 'maximum': 128.0, 'decimals': 0},
]

RANGE_FILTER_DEFINITION_MAP = {definition['id']: definition for definition in RANGE_FILTER_DEFINITIONS}
FILTER_SETTINGS_VERSION = 2

# Klasa wspierająca drag&drop dla plików audio
class DragTableWidget(QTableWidget):
    def __init__(self, center_panel=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.center_panel = center_panel
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragOnly)
        self.last_clicked_row = -1

    def mousePressEvent(self, event):
        """Uproszczona obsługa kliknięć - używamy standardowego Qt"""
        # Niech Qt obsługuje Shift i Ctrl automatycznie - jest zoptymalizowane
        super().mousePressEvent(event)
        
        # Tylko zapamiętujemy ostatnio kliknięty wiersz dla ewentualnych przyszłych funkcji
        item = self.itemAt(event.pos())
        if item:
            self.last_clicked_row = item.row()

    def startDrag(self, supportedActions):
        """Niestandardowy drag z mniejszym preview"""
        indexes = self.selectedIndexes()
        if not indexes:
            return
            
        # Oblicz liczbę zaznaczonych wierszy
        rows = sorted({idx.row() for idx in indexes})
        file_count = len(rows)
        
        # Stwórz mały pixmap z informacją o liczbie plików
        if file_count == 1:
            text = "1 plik"
        else:
            text = f"{file_count} plików"
            
        # Stwórz małą ikonę z tekstem
        font = QFont()
        font.setPointSize(12)
        font.setBold(True)
        
        metrics = QFontMetrics(font)
        text_width = metrics.horizontalAdvance(text)
        text_height = metrics.height()
        
        # Pixmap o rozmiarze tekstu + padding
        pixmap = QPixmap(text_width + 20, text_height + 10)
        pixmap.fill(Qt.transparent)
        
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(font)
        
        # Narysuj niebieską ramkę z zaokrąglonymi rogami
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(74, 144, 226, 200))  # Półprzezroczyste niebieskie tło
        painter.drawRoundedRect(0, 0, pixmap.width(), pixmap.height(), 8, 8)
        
        # Narysuj tekst
        painter.setPen(Qt.white)
        painter.drawText(10, text_height - 2, text)
        painter.end()
        
        # Stwórz drag z małym pixmapem
        drag = QDrag(self)
        drag.setMimeData(self.mimeData(indexes))
        drag.setPixmap(pixmap)
        drag.setHotSpot(pixmap.rect().center())
        
        # Wykonaj drag
        drag.exec_(supportedActions)

    def mimeTypes(self):
        return ["text/uri-list"]

    def mimeData(self, indexes):
        mime = QMimeData()
        # zbierz wszystkie unikalne wiersze
        rows = sorted({idx.row() for idx in indexes})
        urls = []
        for row in rows:
            # Używamy referencji do center_panel, aby uzyskać dostęp do current_files
            if self.center_panel and row < len(self.center_panel.current_files):
                file_path = self.center_panel.current_files[row].get('path')
                if file_path:
                    urls.append(QUrl.fromLocalFile(file_path))
        mime.setUrls(urls)
        return mime


class MultiSelectComboBox(QComboBox):
    """Combo z wielokrotnym zaznaczaniem bez zamykania popup po każdym kliknięciu."""

    selection_changed = Signal()

    def __init__(self, placeholder_text, width):
        super().__init__()
        self.placeholder_text = placeholder_text
        self.setMinimumWidth(0)
        self.setMaximumWidth(width)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setMaxVisibleItems(12)

        line_edit = self.lineEdit()
        line_edit.setReadOnly(True)
        line_edit.installEventFilter(self)

        self.view().viewport().installEventFilter(self)

        self.setStyleSheet("""
            QComboBox {
                background-color: #2b2b2b;
                border: 1px solid #555;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
                color: #e0e0e0;
            }
            QComboBox:focus {
                border: 2px solid #4a90e2;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #bbb;
                margin-right: 5px;
            }
            QComboBox QAbstractItemView {
                background-color: #2b2b2b;
                color: #e0e0e0;
                border: 1px solid #555;
                selection-background-color: #404040;
                outline: none;
            }
            QComboBox QLineEdit {
                border: none;
                background: transparent;
                color: #e0e0e0;
                padding: 0;
            }
        """)

        self.update_display_text()

    def eventFilter(self, obj, event):
        if obj == self.lineEdit() and event.type() == QEvent.MouseButtonRelease:
            if self.view().isVisible():
                self.hidePopup()
            else:
                self.showPopup()
            return True

        if obj == self.view().viewport() and event.type() == QEvent.MouseButtonRelease:
            index = self.view().indexAt(event.pos())
            if index.isValid():
                item = self.model().item(index.row())
                if item is not None:
                    next_state = Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked
                    item.setCheckState(next_state)
                    self.update_display_text()
                    self.selection_changed.emit()
                return True

        return super().eventFilter(obj, event)

    def selected_values(self):
        values = []
        for index in range(self.count()):
            item = self.model().item(index)
            if item is not None and item.checkState() == Qt.Checked:
                values.append(self.itemData(index))
        return values

    def set_items(self, values, selected_values=None):
        selected_set = set(selected_values or [])

        self.blockSignals(True)
        self.clear()

        for value in values:
            self.addItem(value, value)
            item = self.model().item(self.count() - 1)
            if item is not None:
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
                item.setData(Qt.Checked if value in selected_set else Qt.Unchecked, Qt.CheckStateRole)

        self.blockSignals(False)
        self.update_display_text()

    def update_display_text(self):
        selected_values = self.selected_values()
        if not selected_values:
            text = self.placeholder_text
        elif len(selected_values) == 1:
            text = selected_values[0]
        else:
            text = f"{self.placeholder_text} ({len(selected_values)})"

        self.lineEdit().setText(text)


class LibrarySettingsDialog(QDialog):
    """Dialog ustawień biblioteki dla widocznych kolumn i sekcji filtrów."""

    def __init__(
        self,
        visible_columns,
        visible_filter_sections,
        show_filter_panel,
        show_range_hints,
        compact_filter_panel,
        keep_scope_when_finding_similar,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Ustawienia biblioteki")
        self.resize(760, 620)

        self.column_checkboxes = {}
        self.filter_checkboxes = {}

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        tabs = QTabWidget()
        layout.addWidget(tabs)

        columns_tab = QWidget()
        columns_layout = QVBoxLayout(columns_tab)
        columns_layout.setSpacing(12)
        columns_info = QLabel(
            "Wybierz kolumny widoczne w tabeli. Szerokość kolumn zmieniasz przeciągając nagłówki; "
            "program zapamięta te szerokości."
        )
        columns_info.setWordWrap(True)
        columns_info.setStyleSheet("color: #bbb;")
        columns_layout.addWidget(columns_info)

        columns_grid = QGridLayout()
        columns_grid.setHorizontalSpacing(20)
        columns_grid.setVerticalSpacing(8)
        for index, definition in enumerate(COLUMN_DEFINITIONS):
            checkbox = QCheckBox(definition['label'])
            checkbox.setChecked(definition['id'] in visible_columns)
            self.column_checkboxes[definition['id']] = checkbox
            columns_grid.addWidget(checkbox, index // 2, index % 2)
        columns_layout.addLayout(columns_grid)

        self.reset_widths_checkbox = QCheckBox("Przywróć domyślne szerokości kolumn po zapisaniu")
        columns_layout.addWidget(self.reset_widths_checkbox)
        columns_layout.addStretch()
        tabs.addTab(columns_tab, "Kolumny")

        filters_tab = QWidget()
        filters_layout = QVBoxLayout(filters_tab)
        filters_layout.setSpacing(12)
        filters_info = QLabel(
            "Steruj widocznością prawego panelu filtrów i poszczególnych sekcji zaawansowanego filtrowania."
        )
        filters_info.setWordWrap(True)
        filters_info.setStyleSheet("color: #bbb;")
        filters_layout.addWidget(filters_info)

        self.show_filter_panel_checkbox = QCheckBox("Pokaż prawy panel zaawansowanych filtrów")
        self.show_filter_panel_checkbox.setChecked(show_filter_panel)
        filters_layout.addWidget(self.show_filter_panel_checkbox)

        self.show_range_hints_checkbox = QCheckBox("Pokaż podpowiedzi min/max z danych w polach zakresów")
        self.show_range_hints_checkbox.setChecked(show_range_hints)
        filters_layout.addWidget(self.show_range_hints_checkbox)

        self.compact_filter_panel_checkbox = QCheckBox("Używaj kompaktowego układu prawego panelu")
        self.compact_filter_panel_checkbox.setChecked(compact_filter_panel)
        filters_layout.addWidget(self.compact_filter_panel_checkbox)

        self.keep_scope_when_finding_similar_checkbox = QCheckBox("Przy 'Znajdź podobne' zachowaj aktualny folder lub playlistę")
        self.keep_scope_when_finding_similar_checkbox.setChecked(keep_scope_when_finding_similar)
        filters_layout.addWidget(self.keep_scope_when_finding_similar_checkbox)

        self.reset_filter_sections_checkbox = QCheckBox("Przywróć domyślnie widoczne sekcje filtrów po zapisaniu")
        filters_layout.addWidget(self.reset_filter_sections_checkbox)

        for definition in FILTER_SECTION_DEFINITIONS:
            checkbox = QCheckBox(definition['label'])
            checkbox.setChecked(definition['id'] in visible_filter_sections)
            self.filter_checkboxes[definition['id']] = checkbox
            filters_layout.addWidget(checkbox)

        filters_layout.addStretch()
        tabs.addTab(filters_tab, "Filtry")

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        self.setStyleSheet("""
            QDialog {
                background-color: #2f2f2f;
                color: #e0e0e0;
            }
            QTabWidget::pane {
                border: 1px solid #555;
                background-color: #353535;
            }
            QTabBar::tab {
                background-color: #2b2b2b;
                color: #e0e0e0;
                padding: 8px 16px;
                border: 1px solid #555;
            }
            QTabBar::tab:selected {
                background-color: #404040;
            }
            QCheckBox {
                spacing: 8px;
            }
            QDialogButtonBox QPushButton {
                background-color: #404040;
                color: #e0e0e0;
                border: 1px solid #555;
                padding: 8px 14px;
                border-radius: 6px;
            }
            QDialogButtonBox QPushButton:hover {
                background-color: #4a4a4a;
            }
        """)

    def selected_columns(self):
        return [column_id for column_id, checkbox in self.column_checkboxes.items() if checkbox.isChecked()]

    def selected_filter_sections(self):
        return [section_id for section_id, checkbox in self.filter_checkboxes.items() if checkbox.isChecked()]

    def should_show_filter_panel(self):
        return self.show_filter_panel_checkbox.isChecked()

    def should_show_range_hints(self):
        return self.show_range_hints_checkbox.isChecked()

    def should_use_compact_filter_panel(self):
        return self.compact_filter_panel_checkbox.isChecked()

    def should_keep_scope_when_finding_similar(self):
        return self.keep_scope_when_finding_similar_checkbox.isChecked()

    def should_reset_filter_sections(self):
        return self.reset_filter_sections_checkbox.isChecked()

    def should_reset_widths(self):
        return self.reset_widths_checkbox.isChecked()

class CenterPanel(QWidget):
    """Panel środkowy z listą plików i metadanymi"""
    
    file_selected = Signal(str)  # Sygnał wyboru pliku
    file_double_clicked = Signal(str)  # Sygnał podwójnego kliknięcia (zawsze odtwarza)
    files_selected = Signal(int)  # Sygnał liczby zaznaczonych plików
    search_changed = Signal(str)  # Sygnał zmiany wyszukiwania
    volume_changed = Signal(float)  # Sygnał zmiany głośności
    
    def __init__(self):
        super().__init__()
        self.settings = QSettings()
        self._is_updating_filter_controls = False
        self.current_files = []  # Lista aktualnie wyświetlanych plików
        self.all_files = []      # Wszystkie pliki w bibliotece
        self.current_filter = ""  # Aktualny filtr wyszukiwania
        self.current_folder = ""  # Aktualnie wybrany folder
        self.current_playlist = ""  # Aktualnie wybrana playlista
        self.current_sound_type_filter = set()
        self.current_power_filter = set()
        self.current_space_filter = set()
        self.current_duration_filter = set()
        self.range_filter_values = {
            definition['id']: {'min': None, 'max': None}
            for definition in RANGE_FILTER_DEFINITIONS
        }
        self.range_filter_inputs = {}
        self.filter_section_widgets = {}
        self.column_widths = self.load_json_setting('library/column_widths', {})
        self.visible_column_ids = self.load_json_setting('library/visible_columns', self.get_default_visible_columns())
        stored_filter_settings_version = int(self.settings.value('library/filter_settings_version', 0) or 0)
        default_filter_sections = self.get_default_visible_filter_sections()
        if stored_filter_settings_version < FILTER_SETTINGS_VERSION:
            self.visible_filter_sections = set(default_filter_sections)
        else:
            self.visible_filter_sections = set(
                self.load_json_setting('library/visible_filter_sections', default_filter_sections)
            )
        self.show_filter_panel = self.settings.value('library/show_filter_panel', True, type=bool)
        self.show_range_hints = self.settings.value('library/show_range_hints', False, type=bool)
        self.compact_filter_panel = self.settings.value('library/compact_filter_panel', True, type=bool)
        self.keep_scope_when_finding_similar = self.settings.value('library/keep_scope_when_finding_similar', True, type=bool)
        default_filter_panel_width = 360 if self.compact_filter_panel else 420
        self.filter_panel_width = int(self.settings.value('library/filter_panel_width', default_filter_panel_width) or default_filter_panel_width)
        self.active_column_ids = []
        
        # Timer dla wyszukiwania
        self.search_timer = QTimer()
        self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self.emit_search_changed)
        
        self.init_ui()

        if stored_filter_settings_version < FILTER_SETTINGS_VERSION:
            self.settings.setValue('library/filter_settings_version', FILTER_SETTINGS_VERSION)
            self.save_json_setting('library/visible_filter_sections', list(self.visible_filter_sections))
            self.settings.setValue('library/show_range_hints', self.show_range_hints)
            self.settings.setValue('library/compact_filter_panel', self.compact_filter_panel)
            self.settings.setValue('library/keep_scope_when_finding_similar', self.keep_scope_when_finding_similar)
            self.settings.setValue('library/filter_panel_width', self.filter_panel_width)
        
    def init_ui(self):
        """Inicjalizacja interfejsu panelu środkowego"""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        
        # Styl główny panelu - ciemny
        self.setStyleSheet("""
            QWidget {
                background-color: #353535;
                color: #e0e0e0;
            }
            QPushButton#filterPanelToggleButton {
                background-color: #343434;
                color: #cfcfcf;
                border: 1px solid #4a4a4a;
                border-radius: 8px;
                font-size: 11px;
                font-weight: 700;
                padding: 0;
            }
            QPushButton#filterPanelToggleButton:hover {
                background-color: #404040;
                border-color: #5a5a5a;
                color: #ffffff;
            }
        """)
        
        self.content_splitter = QSplitter(Qt.Horizontal)
        self.content_splitter.setChildrenCollapsible(False)
        self.content_splitter.splitterMoved.connect(self.on_content_splitter_moved)
        layout.addWidget(self.content_splitter, 1)

        filter_toggle_container = QWidget()
        filter_toggle_layout = QVBoxLayout(filter_toggle_container)
        filter_toggle_layout.setContentsMargins(2, 4, 0, 4)
        filter_toggle_layout.setSpacing(0)

        self.filter_panel_toggle_button = QPushButton('◂')
        self.filter_panel_toggle_button.setObjectName('filterPanelToggleButton')
        self.filter_panel_toggle_button.setFixedSize(18, 48)
        self.filter_panel_toggle_button.clicked.connect(self.toggle_filter_panel)
        filter_toggle_layout.addWidget(self.filter_panel_toggle_button, 0, Qt.AlignTop)
        filter_toggle_layout.addStretch()
        layout.addWidget(filter_toggle_container)

        library_widget = QWidget()
        library_layout = QVBoxLayout(library_widget)
        library_layout.setContentsMargins(0, 0, 0, 0)
        library_layout.setSpacing(10)

        # === GÓRNY BAR - WYSZUKIWANIE + KONTROLKI AUDIO ===
        top_bar = QVBoxLayout()
        top_bar.setSpacing(10)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(15)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Szukaj plików...")
        self.search_input.setMinimumWidth(250)
        self.search_input.setStyleSheet("""
            QLineEdit {
                background-color: #2b2b2b;
                border: 2px solid #555;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
                color: #e0e0e0;
                selection-background-color: #4a90e2;
            }
            QLineEdit:focus {
                border-color: #4a90e2;
                background-color: #323232;
                outline: none;
            }
        """)
        self.search_input.textChanged.connect(self.on_search_changed)
        filter_row.addWidget(self.search_input, 1)

        settings_button = QPushButton("Ustawienia")
        settings_button.setStyleSheet("""
            QPushButton {
                background-color: #404040;
                color: #e0e0e0;
                border: 1px solid #555;
                border-radius: 6px;
                padding: 8px 14px;
            }
            QPushButton:hover {
                background-color: #4a4a4a;
            }
        """)
        settings_button.clicked.connect(self.open_library_settings_dialog)
        filter_row.addWidget(settings_button)

        top_bar.addLayout(filter_row)

        audio_row = QHBoxLayout()
        audio_row.setSpacing(15)
        audio_row.addStretch()

        volume_container = QHBoxLayout()
        volume_container.setSpacing(8)

        volume_label = QLabel("Volume")
        volume_label.setStyleSheet("color: #bbb; font-size: 12px; font-weight: 500; background: transparent;")
        volume_container.addWidget(volume_label)

        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setMinimum(0)
        self.volume_slider.setMaximum(100)
        self.volume_slider.setValue(70)
        self.volume_slider.setFixedWidth(100)
        self.volume_slider.setStyleSheet("""
            QSlider::groove:horizontal {
                height: 4px;
                background: #555;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #4a90e2;
                border: none;
                width: 16px;
                height: 16px;
                border-radius: 8px;
                margin-top: -6px;
                margin-bottom: -6px;
            }
            QSlider::sub-page:horizontal {
                background: #4a90e2;
                border-radius: 2px;
            }
        """)
        self.volume_slider.valueChanged.connect(self.on_volume_changed)
        volume_container.addWidget(self.volume_slider)

        self.volume_label = QLabel("70%")
        self.volume_label.setMinimumWidth(30)
        self.volume_label.setStyleSheet("color: #bbb; font-size: 12px; background: transparent;")
        volume_container.addWidget(self.volume_label)

        audio_row.addLayout(volume_container)

        output_container = QHBoxLayout()
        output_container.setSpacing(8)

        output_label = QLabel("Output")
        output_label.setStyleSheet("color: #bbb; font-size: 12px; font-weight: 500; background: transparent;")
        output_container.addWidget(output_label)

        self.audio_output_combo = QComboBox()
        self.audio_output_combo.setFixedWidth(140)
        self.audio_output_combo.setStyleSheet("""
            QComboBox {
                background-color: #2b2b2b;
                border: 1px solid #555;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
                color: #e0e0e0;
            }
            QComboBox:focus {
                border: 2px solid #4a90e2;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #bbb;
                margin-right: 5px;
            }
            QComboBox QAbstractItemView {
                background-color: #2b2b2b;
                color: #e0e0e0;
                border: 1px solid #555;
                selection-background-color: #4a90e2;
            }
        """)
        self.populate_audio_outputs()
        output_container.addWidget(self.audio_output_combo)

        audio_row.addLayout(output_container)
        top_bar.addLayout(audio_row)
        library_layout.addLayout(top_bar)

        self.files_table = DragTableWidget(center_panel=self)
        self.setup_files_table()
        library_layout.addWidget(self.files_table)

        self.content_splitter.addWidget(library_widget)

        self.filter_panel = self.create_advanced_filter_panel()
        self.content_splitter.addWidget(self.filter_panel)
        self.content_splitter.setSizes([960, self.filter_panel_width])
        self.apply_filter_panel_visibility()
        
        # Połącz sygnały
        self.files_table.itemSelectionChanged.connect(self.on_file_selection_changed)
        self.files_table.itemDoubleClicked.connect(self.on_file_double_clicked)
        
    def setup_files_table(self):
        """Konfiguracja tabeli plików"""
        # Minimalistyczny styl tabeli - ciemny
        self.files_table.setStyleSheet("""
            QTableWidget {
                background-color: #2b2b2b;
                border: 1px solid #555;
                border-radius: 6px;
                gridline-color: transparent;
                font-size: 13px;
                selection-background-color: #4a90e2;
                selection-color: white;
                color: #e0e0e0;
                show-decoration-selected: 1;
            }
            QTableWidget::item {
                padding: 12px 8px;
                border-bottom: 1px solid #404040;
                color: #e0e0e0;
                outline: none;
            }
            QTableWidget::item:selected {
                background-color: #4a90e2;
                color: white;
            }
            QHeaderView::section {
                background-color: #404040;
                padding: 10px 8px;
                border: none;
                border-bottom: 2px solid #555;
                border-right: 1px solid #555;
                font-weight: 600;
                font-size: 12px;
                color: #e0e0e0;
            }
            QHeaderView::section:hover {
                background-color: #4a4a4a;
            }
            QScrollBar:vertical {
                background-color: #404040;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #666;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #777;
            }
            QScrollBar:horizontal {
                background-color: #404040;
                height: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:horizontal {
                background-color: #666;
                border-radius: 6px;
                min-width: 20px;
            }
            QScrollBar::handle:horizontal:hover {
                background-color: #777;
            }
            QScrollBar::add-line, QScrollBar::sub-line {
                border: none;
                background: none;
            }
        """)
        self.files_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.files_table.customContextMenuRequested.connect(self.show_files_table_context_menu)
        
        # Konfiguracja tabeli
        self.files_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.files_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.files_table.setAlternatingRowColors(False)
        self.files_table.setSortingEnabled(True)
        self.files_table.setShowGrid(False)
        self.files_table.verticalHeader().setVisible(False)
        
        # Wyłącz edycję komórek (kliknięcie nie pozwala na zmianę tekstu)
        self.files_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        
        # Włącz śledzenie myszy dla efektu hover na całym wierszu
        self.files_table.setMouseTracking(True)
        self.files_table.viewport().installEventFilter(self)
        self._hovered_row = -1

        header = self.files_table.horizontalHeader()
        header.setSectionsMovable(False)
        header.setStretchLastSection(False)
        header.sectionResized.connect(self.on_column_resized)
        self.configure_files_table_columns()
        
        # Włącz drag and drop
        self.files_table.setDragEnabled(True)
        self.files_table.setDragDropMode(QAbstractItemView.DragOnly)

    def load_json_setting(self, key, default):
        """Wczytaj listę lub słownik z QSettings."""
        value = self.settings.value(key)
        if value in (None, ''):
            return default

        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return default

        return value

    def save_json_setting(self, key, value):
        """Zapisz listę lub słownik do QSettings jako JSON."""
        self.settings.setValue(key, json.dumps(value, ensure_ascii=False))

    def get_default_visible_columns(self):
        return [definition['id'] for definition in COLUMN_DEFINITIONS if definition['default_visible']]

    def get_default_visible_filter_sections(self):
        return [definition['id'] for definition in FILTER_SECTION_DEFINITIONS if definition['default_visible']]

    def configure_files_table_columns(self):
        """Zastosuj aktualną konfigurację widocznych kolumn i ich szerokości."""
        requested_columns = [
            column_id for column_id in self.visible_column_ids
            if column_id in COLUMN_DEFINITION_MAP
        ]
        self.active_column_ids = requested_columns or ['name']

        self.files_table.setColumnCount(len(self.active_column_ids))
        self.files_table.setHorizontalHeaderLabels([
            COLUMN_DEFINITION_MAP[column_id]['label']
            for column_id in self.active_column_ids
        ])

        header = self.files_table.horizontalHeader()
        for index, column_id in enumerate(self.active_column_ids):
            header.setSectionResizeMode(index, QHeaderView.Interactive)
            width = int(self.column_widths.get(
                column_id,
                COLUMN_DEFINITION_MAP[column_id]['default_width'],
            ))
            header.resizeSection(index, width)

    def create_advanced_filter_panel(self):
        """Utwórz prawy panel zaawansowanych filtrów biblioteki."""
        panel = QFrame()
        panel.setMinimumWidth(300)
        panel.setObjectName('advancedFilterPanel')
        panel.setStyleSheet("""
            QFrame#advancedFilterPanel {
                background-color: #303030;
                border: 1px solid #555;
                border-radius: 10px;
            }
            QGroupBox {
                border: 1px solid #555;
                border-radius: 8px;
                margin-top: 8px;
                padding-top: 12px;
                font-weight: 600;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
            QLineEdit {
                background-color: #2b2b2b;
                border: 1px solid #555;
                border-radius: 6px;
                padding: 5px 8px;
                color: #e0e0e0;
                min-height: 18px;
            }
            QLabel {
                color: #e0e0e0;
            }
            QPushButton {
                background-color: #404040;
                color: #e0e0e0;
                border: 1px solid #555;
                border-radius: 6px;
                padding: 6px 10px;
            }
            QPushButton:hover {
                background-color: #4a4a4a;
            }
            QScrollArea {
                border: none;
                background: transparent;
            }
        """)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header_row = QVBoxLayout()
        header_row.setSpacing(8)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_label = QLabel('Zaawansowane filtry')
        title_label.setStyleSheet('font-size: 15px; font-weight: 700; color: #f0f0f0;')
        title_row.addWidget(title_label)
        title_row.addStretch()

        collapse_button = QPushButton('Ukryj panel')
        collapse_button.clicked.connect(self.toggle_filter_panel)
        title_row.addWidget(collapse_button)
        header_row.addLayout(title_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        settings_button = QPushButton('Ustawienia')
        settings_button.clicked.connect(self.open_library_settings_dialog)
        action_row.addWidget(settings_button)

        clear_button = QPushButton('Wyczyść')
        clear_button.clicked.connect(self.clear_advanced_filters)
        action_row.addWidget(clear_button)
        action_row.addStretch()

        layout.addLayout(header_row)
        header_row.addLayout(action_row)

        helper_label = QLabel(
            'Tagi, czas, pogłos i analiza audio.'
        )
        helper_label.setWordWrap(True)
        helper_label.setStyleSheet('color: #bbb; font-size: 12px;')
        layout.addWidget(helper_label)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_content = QWidget()
        scroll_content.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        scroll_layout.setSpacing(10)

        categories_group = QGroupBox(FILTER_SECTION_MAP['categories']['label'])
        categories_layout = QFormLayout(categories_group)
        categories_layout.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        categories_layout.setRowWrapPolicy(QFormLayout.WrapAllRows)
        categories_layout.setHorizontalSpacing(8)
        categories_layout.setVerticalSpacing(6)
        categories_layout.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        combo_width = 220 if self.compact_filter_panel else 280
        self.sound_type_combo = self.create_filter_combo('Rodzaj', combo_width)
        self.power_combo = self.create_filter_combo('Moc', combo_width)
        self.space_combo = self.create_filter_combo('Przestrzeń', combo_width)
        self.duration_combo = self.create_filter_combo('Długość', combo_width)

        self.sound_type_combo.selection_changed.connect(self.on_metadata_filter_changed)
        self.power_combo.selection_changed.connect(self.on_metadata_filter_changed)
        self.space_combo.selection_changed.connect(self.on_metadata_filter_changed)
        self.duration_combo.selection_changed.connect(self.on_metadata_filter_changed)

        categories_layout.addRow('Rodzaj', self.sound_type_combo)
        categories_layout.addRow('Moc', self.power_combo)
        categories_layout.addRow('Przestrzeń', self.space_combo)
        categories_layout.addRow('Długość', self.duration_combo)
        self.filter_section_widgets['categories'] = categories_group
        scroll_layout.addWidget(categories_group)

        for section_definition in FILTER_SECTION_DEFINITIONS:
            if section_definition['id'] == 'categories':
                continue

            group = QGroupBox(section_definition['label'])
            group_layout = QFormLayout(group)
            group_layout.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            group_layout.setRowWrapPolicy(QFormLayout.WrapAllRows)
            group_layout.setHorizontalSpacing(8)
            group_layout.setVerticalSpacing(6)
            group_layout.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

            for definition in RANGE_FILTER_DEFINITIONS:
                if definition['section'] != section_definition['id']:
                    continue

                row_widget = QWidget()
                row_layout = QHBoxLayout(row_widget)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.setSpacing(6)

                min_input = QLineEdit()
                min_input.setPlaceholderText('od')
                min_input.setMaximumWidth(112 if self.compact_filter_panel else 130)
                min_validator = QDoubleValidator(definition['minimum'], definition['maximum'], definition['decimals'], min_input)
                min_validator.setNotation(QDoubleValidator.StandardNotation)
                min_input.setValidator(min_validator)
                min_input.textChanged.connect(self.on_numeric_filter_changed)

                max_input = QLineEdit()
                max_input.setPlaceholderText('do')
                max_input.setMaximumWidth(112 if self.compact_filter_panel else 130)
                max_validator = QDoubleValidator(definition['minimum'], definition['maximum'], definition['decimals'], max_input)
                max_validator.setNotation(QDoubleValidator.StandardNotation)
                max_input.setValidator(max_validator)
                max_input.textChanged.connect(self.on_numeric_filter_changed)

                row_layout.addWidget(min_input, 1)
                row_layout.addWidget(QLabel('do'))
                row_layout.addWidget(max_input, 1)

                self.range_filter_inputs[definition['id']] = {
                    'min': min_input,
                    'max': max_input,
                }
                group_layout.addRow(definition['label'], row_widget)

            self.filter_section_widgets[section_definition['id']] = group
            scroll_layout.addWidget(group)

        scroll_layout.addStretch()
        scroll_area.setWidget(scroll_content)
        layout.addWidget(scroll_area)

        self.populate_metadata_filters()
        self.sync_range_inputs_from_values()
        self.apply_filter_section_visibility()
        return panel

    def apply_filter_section_visibility(self):
        """Pokaż tylko sekcje filtrów wybrane w ustawieniach."""
        for section_id, widget in self.filter_section_widgets.items():
            widget.setVisible(section_id in self.visible_filter_sections)

    def apply_filter_panel_visibility(self):
        """Pokaż lub ukryj prawy panel filtrów."""
        if not hasattr(self, 'filter_panel'):
            return

        self.filter_panel.setVisible(self.show_filter_panel)
        if self.show_filter_panel:
            self.content_splitter.setSizes([960, max(300, self.filter_panel_width)])
        else:
            self.content_splitter.setSizes([1, 0])

        self.update_filter_panel_toggle_button()

    def update_filter_panel_toggle_button(self):
        """Zaktualizuj wygląd przycisku rozwijania panelu filtrów."""
        if not hasattr(self, 'filter_panel_toggle_button'):
            return

        if self.show_filter_panel:
            self.filter_panel_toggle_button.setText('◂')
            self.filter_panel_toggle_button.setToolTip('Ukryj prawy panel filtrów')
        else:
            self.filter_panel_toggle_button.setText('▸')
            self.filter_panel_toggle_button.setToolTip('Pokaż prawy panel filtrów')

    def toggle_filter_panel(self):
        """Przełącz widoczność prawego panelu filtrów."""
        self.show_filter_panel = not self.show_filter_panel
        self.settings.setValue('library/show_filter_panel', self.show_filter_panel)
        self.apply_filter_panel_visibility()

    def on_content_splitter_moved(self, *_args):
        """Zapamiętaj szerokość prawego panelu filtrów."""
        if not self.show_filter_panel:
            return

        sizes = self.content_splitter.sizes()
        if len(sizes) >= 2 and sizes[1] > 0:
            self.filter_panel_width = sizes[1]
            self.settings.setValue('library/filter_panel_width', self.filter_panel_width)

    def open_library_settings_dialog(self):
        """Pokaż dialog ustawień biblioteki."""
        dialog = LibrarySettingsDialog(
            visible_columns=self.visible_column_ids,
            visible_filter_sections=list(self.visible_filter_sections),
            show_filter_panel=self.show_filter_panel,
            show_range_hints=self.show_range_hints,
            compact_filter_panel=self.compact_filter_panel,
            keep_scope_when_finding_similar=self.keep_scope_when_finding_similar,
            parent=self,
        )

        if dialog.exec() != QDialog.Accepted:
            return

        selected_columns = dialog.selected_columns()
        if not selected_columns:
            QMessageBox.warning(self, 'Ustawienia biblioteki', 'Musisz zostawić przynajmniej jedną widoczną kolumnę.')
            return

        self.visible_column_ids = selected_columns
        self.visible_filter_sections = set(dialog.selected_filter_sections())
        if dialog.should_reset_filter_sections():
            self.visible_filter_sections = set(self.get_default_visible_filter_sections())
        self.show_filter_panel = dialog.should_show_filter_panel()
        self.show_range_hints = dialog.should_show_range_hints()
        self.compact_filter_panel = dialog.should_use_compact_filter_panel()
        self.keep_scope_when_finding_similar = dialog.should_keep_scope_when_finding_similar()

        if dialog.should_reset_widths():
            self.column_widths = {}
            self.save_json_setting('library/column_widths', self.column_widths)

        self.save_json_setting('library/visible_columns', self.visible_column_ids)
        self.save_json_setting('library/visible_filter_sections', list(self.visible_filter_sections))
        self.settings.setValue('library/show_filter_panel', self.show_filter_panel)
        self.settings.setValue('library/show_range_hints', self.show_range_hints)
        self.settings.setValue('library/compact_filter_panel', self.compact_filter_panel)
        self.settings.setValue('library/keep_scope_when_finding_similar', self.keep_scope_when_finding_similar)
        self.settings.setValue('library/filter_settings_version', FILTER_SETTINGS_VERSION)

        self.configure_files_table_columns()
        self.apply_filter_section_visibility()
        self.apply_filter_panel_visibility()
        self.rebuild_advanced_filter_panel()
        self.populate_table()

    def clear_advanced_filters(self):
        """Wyczyść ustawione filtry metadanych i zakresów."""
        self.search_input.clear()
        self.current_filter = ''
        self.reset_advanced_filter_values()
        self.populate_metadata_filters()
        self.apply_filters()

    def rebuild_advanced_filter_panel(self):
        """Przebuduj prawy panel filtrów po zmianie ustawień układu."""
        if not hasattr(self, 'filter_panel'):
            return

        index = self.content_splitter.indexOf(self.filter_panel)
        current_panel = self.filter_panel
        self.filter_panel = self.create_advanced_filter_panel()
        self.content_splitter.insertWidget(index, self.filter_panel)
        current_panel.setParent(None)
        current_panel.deleteLater()
        self.apply_filter_panel_visibility()

    def on_column_resized(self, logical_index, _old_size, new_size):
        """Zapamiętaj szerokość zmienionej kolumny."""
        if logical_index >= len(self.active_column_ids):
            return

        column_id = self.active_column_ids[logical_index]
        self.column_widths[column_id] = int(new_size)
        self.save_json_setting('library/column_widths', self.column_widths)

    def update_numeric_filter_placeholders(self):
        """Ustaw placeholdery min/max na podstawie bieżącej biblioteki."""
        for definition in RANGE_FILTER_DEFINITIONS:
            inputs = self.range_filter_inputs.get(definition['id'])
            if not inputs:
                continue

            if not self.show_range_hints:
                inputs['min'].setPlaceholderText('od')
                inputs['max'].setPlaceholderText('do')
                inputs['min'].setToolTip(definition['label'])
                inputs['max'].setToolTip(definition['label'])
                continue

            values = [
                value for value in (
                    self.get_numeric_field_value(file_info, definition['id'])
                    for file_info in self.all_files
                )
                if value is not None
            ]

            if not values:
                inputs['min'].setPlaceholderText('od')
                inputs['max'].setPlaceholderText('do')
                continue

            min_value = self.format_filter_numeric_value(min(values), definition['decimals'])
            max_value = self.format_filter_numeric_value(max(values), definition['decimals'])
            inputs['min'].setPlaceholderText(f"od {min_value}")
            inputs['max'].setPlaceholderText(f"do {max_value}")
            inputs['min'].setToolTip(f"Zakres w bibliotece: {min_value} - {max_value}")
            inputs['max'].setToolTip(f"Zakres w bibliotece: {min_value} - {max_value}")

    def on_numeric_filter_changed(self):
        """Zastosuj zmianę filtrów liczbowych."""
        if self._is_updating_filter_controls:
            return

        for definition in RANGE_FILTER_DEFINITIONS:
            inputs = self.range_filter_inputs.get(definition['id'])
            if not inputs:
                continue

            self.range_filter_values[definition['id']] = {
                'min': self.parse_float_filter_value(inputs['min'].text()),
                'max': self.parse_float_filter_value(inputs['max'].text()),
            }

        self.apply_filters()

    def parse_float_filter_value(self, value):
        """Zamień tekst z pola filtra na float lub None."""
        if not value:
            return None

        try:
            return float(value.replace(',', '.'))
        except ValueError:
            return None

    def format_filter_numeric_value(self, value, decimals):
        """Sformatuj wartość liczbową do pola filtra."""
        if value is None:
            return ''

        if decimals <= 0:
            return str(int(round(value)))

        formatted = f"{float(value):.{decimals}f}".rstrip('0').rstrip('.')
        return formatted or '0'

    def get_numeric_field_value(self, file_info, field_id):
        """Pobierz wartość liczbową z rekordu biblioteki."""
        value = file_info.get(field_id)
        if value in ('', None):
            return None

        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def record_matches_numeric_filters(self, file_info):
        """Sprawdź, czy rekord przechodzi przez wszystkie aktywne filtry zakresowe."""
        for field_id, value_range in self.range_filter_values.items():
            lower_bound = value_range.get('min')
            upper_bound = value_range.get('max')

            if lower_bound is None and upper_bound is None:
                continue

            numeric_value = self.get_numeric_field_value(file_info, field_id)
            if numeric_value is None:
                return False

            if lower_bound is not None and numeric_value < lower_bound:
                return False

            if upper_bound is not None and numeric_value > upper_bound:
                return False

        return True

    def get_description_text(self, file_info):
        """Zwróć opis używany w kolumnie Description."""
        if file_info.get('description'):
            return file_info.get('description', '')

        if file_info.get('comment'):
            return file_info.get('comment', '')

        filename = file_info.get('name', '')
        import re

        bpm_match = re.search(r'(\d+)\s*BPM', filename, re.IGNORECASE)
        key_match = re.search(r'([A-G][#b]?\s*(maj|min|major|minor))', filename, re.IGNORECASE)

        desc_parts = []
        if bpm_match:
            desc_parts.append(f"{bpm_match.group(1)} BPM")
        if key_match:
            desc_parts.append(key_match.group(1))
        return ', '.join(desc_parts)

    def get_column_display_value(self, file_info, column_id):
        """Sformatuj wartość wybranej kolumny."""
        if column_id == 'name':
            return file_info.get('title', '') or file_info.get('name', '')
        if column_id == 'description':
            return self.get_description_text(file_info)
        if column_id == 'channels':
            channels = file_info.get('channels', 0)
            if channels == 1:
                return 'Mono'
            if channels == 2:
                return 'Stereo'
            if channels > 2:
                return f'{channels}ch'
            return ''
        if column_id == 'duration':
            duration = file_info.get('duration', 0)
            return self.format_duration(duration) if duration > 0 else ''
        if column_id == 'duration_bucket':
            return self.get_duration_bucket(file_info)
        if column_id == 'format':
            return file_info.get('format', '').upper()
        if column_id == 'size':
            return self.format_file_size(file_info.get('size', 0))
        if column_id == 'sound_types':
            return ', '.join(self.get_sound_type_values(file_info))
        if column_id == 'export_date':
            value = file_info.get('export_date', '')
            if not value:
                return ''
            try:
                return datetime.fromisoformat(value).strftime('%Y-%m-%d %H:%M')
            except ValueError:
                return str(value)

        value = file_info.get(column_id, '')
        if value in (None, ''):
            return ''

        if isinstance(value, float):
            return f'{value:.2f}'

        return str(value)
        
    def refresh_file_list(self, audio_files=None):
        """Odśwież listę plików"""
        if audio_files is not None:
            self.all_files = audio_files
            self.populate_metadata_filters()
            
        # Zastosuj aktualne filtry
        self.apply_filters()
        
        # Po odświeżeniu listy, powiadom left_panel żeby zaktualizował foldery
        if hasattr(self.parent(), 'left_panel') and audio_files is not None:
            self.parent().left_panel.populate_folders_from_library(audio_files)
        
    def apply_filters(self):
        """Zastosuj aktualne filtry do listy plików"""
        filtered_files = self.all_files.copy()
        
        # Filtr folderu
        if self.current_folder:
            # Normalizuj ścieżkę folderu (usuń końcowy slash jeśli istnieje)
            normalized_folder = self.current_folder.rstrip('/')
            
            # Filtruj używając znormalizowanej ścieżki
            filtered_files = [f for f in filtered_files if f.get('folder', '').startswith(normalized_folder)]
            
        # Filtr playlisty
        if self.current_playlist:
            # Znajdź główne okno aplikacji w hierarchii widgetów
            main_window = self
            while main_window.parent():
                main_window = main_window.parent()
                # Sprawdź czy to jest MainWindow z left_panel
                if hasattr(main_window, 'left_panel'):
                    break
            
            # Pobierz pliki z playlisty z left_panel
            if hasattr(main_window, 'left_panel'):
                playlist_files = main_window.left_panel.playlists.get(self.current_playlist, [])
                # Filtruj pliki według ścieżek z playlisty
                filtered_files = [f for f in filtered_files if f.get('path', '') in playlist_files]

        if self.current_sound_type_filter:
            filtered_files = [
                f for f in filtered_files
                if any(value in self.get_sound_type_values(f) for value in self.current_sound_type_filter)
            ]

        if self.current_power_filter:
            filtered_files = [
                f for f in filtered_files
                if f.get('power_label', '') in self.current_power_filter
            ]

        if self.current_space_filter:
            filtered_files = [
                f for f in filtered_files
                if f.get('space_label', '') in self.current_space_filter
            ]

        if self.current_duration_filter:
            filtered_files = [
                f for f in filtered_files
                if self.get_duration_bucket(f) in self.current_duration_filter
            ]

        filtered_files = [
            file_info for file_info in filtered_files
            if self.record_matches_numeric_filters(file_info)
        ]
            
        # Filtr wyszukiwania - tylko jeśli jest aktywny
        if self.current_filter:
            search_terms = self.current_filter.lower().split()
            search_filtered = []
            
            for file_info in filtered_files:  # Używamy już przefiltrowanych plików!
                searchable_text = ' '.join([
                    file_info.get('name', '').lower(),
                    file_info.get('title', '').lower(),
                    file_info.get('description', '').lower(),
                    file_info.get('comment', '').lower(),
                ]).lower()
                
                if all(term in searchable_text for term in search_terms):
                    search_filtered.append(file_info)
            
            filtered_files = search_filtered
                    
        self.current_files = filtered_files
        self.populate_table()
        
    def populate_table(self):
        """Wypełnij tabelę plikami z rozszerzonymi metadanymi"""
        self.files_table.setRowCount(len(self.current_files))
        
        for row, file_info in enumerate(self.current_files):
            for column_index, column_id in enumerate(self.active_column_ids):
                display_value = self.get_column_display_value(file_info, column_id)
                item = QTableWidgetItem(display_value)

                if column_id == 'name':
                    item.setToolTip(file_info.get('path', ''))
                    item.setData(Qt.UserRole, file_info.get('path', ''))
                elif column_id in {'description', 'source_file', 'folder'}:
                    item.setToolTip(display_value)

                if column_id in {
                    'duration', 'channels', 'sample_rate', 'bit_depth', 'peak_db', 'rms_db',
                    'lufs_integrated', 'dynamic_range_db', 'estimated_reverb_sec',
                    'transient_density', 'spectral_centroid_hz', 'spectral_bandwidth_hz',
                    'spectral_rolloff_hz', 'zero_crossing_rate', 'size', 'power_level', 'space_level'
                }:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

                self.files_table.setItem(row, column_index, item)
            
        # Odśwież metadane dla pierwszego pliku
        if self.current_files:
            self.files_table.selectRow(0)
            
        # Wymuś odświeżenie interfejsu
        self.files_table.viewport().update()
        self.update()
            
    def format_duration(self, duration_seconds):
        """Formatuj czas trwania w sekundach na MM:SS"""
        if not duration_seconds or duration_seconds <= 0:
            return "00:00"
            
        minutes = int(duration_seconds // 60)
        seconds = int(duration_seconds % 60)
        return f"{minutes:02d}:{seconds:02d}"
        
    def on_file_selection_changed(self):
        """Obsługa zmiany wyboru pliku"""
        # Emituj sygnał dla głównego wybranego pliku (dla prawego panelu)
        current_row = self.files_table.currentRow()
        if 0 <= current_row < len(self.current_files):
            file_info = self.current_files[current_row]
            self.file_selected.emit(file_info.get('path', ''))
        
        # Emituj sygnał z liczbą zaznaczonych plików
        selected_count = len(self.files_table.selectedItems())
        # Każdy wiersz ma kilka kolumn, więc dzielimy przez liczbę kolumn
        selected_rows = selected_count // self.files_table.columnCount() if selected_count > 0 else 0
        self.files_selected.emit(selected_rows)
            
    def on_file_double_clicked(self, item):
        """Obsługa podwójnego kliknięcia na plik"""
        current_row = self.files_table.currentRow()
        if 0 <= current_row < len(self.current_files):
            file_info = self.current_files[current_row]
            # Podwójne kliknięcie zawsze uruchamia odtwarzanie
            self.file_double_clicked.emit(file_info.get('path', ''))
            
    def format_file_size(self, size_bytes):
        """Formatuj rozmiar pliku"""
        if size_bytes == 0:
            return "0 B"
            
        size_names = ["B", "KB", "MB", "GB"]
        import math
        i = int(math.floor(math.log(size_bytes, 1024)))
        p = math.pow(1024, i)
        s = round(size_bytes / p, 2)
        return f"{s} {size_names[i]}"

    def create_filter_combo(self, label, width):
        """Utwórz combo do filtrowania metadanych."""
        return MultiSelectComboBox(label, width)

    def populate_metadata_filters(self):
        """Wypełnij filtry na podstawie aktualnej biblioteki."""
        sound_types = sorted({
            sound_type
            for file_info in self.all_files
            for sound_type in self.get_sound_type_values(file_info)
            if sound_type
        }, key=str.lower)

        power_values = []
        for file_info in self.all_files:
            label = file_info.get('power_label', '').strip()
            if not label:
                continue
            try:
                level = int(file_info.get('power_level', 999) or 999)
            except (TypeError, ValueError):
                level = 999
            power_values.append((level, label))
        power_labels = [label for _, label in sorted(set(power_values), key=lambda item: (item[0], item[1].lower()))]

        space_values = []
        for file_info in self.all_files:
            label = file_info.get('space_label', '').strip()
            if not label:
                continue
            try:
                level = int(file_info.get('space_level', 999) or 999)
            except (TypeError, ValueError):
                level = 999
            space_values.append((level, label))
        space_labels = [label for _, label in sorted(set(space_values), key=lambda item: (item[0], item[1].lower()))]

        duration_order = ['Impuls', 'Krótki', 'Średni', 'Długi', 'Bardzo długi']
        duration_labels = [
            label for label in duration_order
            if any(self.get_duration_bucket(file_info) == label for file_info in self.all_files)
        ]

        self.set_filter_items(self.sound_type_combo, sound_types, self.current_sound_type_filter)
        self.set_filter_items(self.power_combo, power_labels, self.current_power_filter)
        self.set_filter_items(self.space_combo, space_labels, self.current_space_filter)
        self.set_filter_items(self.duration_combo, duration_labels, self.current_duration_filter)

        self.current_sound_type_filter = set(self.sound_type_combo.selected_values())
        self.current_power_filter = set(self.power_combo.selected_values())
        self.current_space_filter = set(self.space_combo.selected_values())
        self.current_duration_filter = set(self.duration_combo.selected_values())
        self.update_numeric_filter_placeholders()

    def set_filter_items(self, combo, values, selected_values):
        """Ustaw wartości combo i zachowaj wybór jeśli nadal istnieje."""
        available_values = set(values)
        preserved_values = [value for value in selected_values if value in available_values]
        combo.set_items(values, preserved_values)

    def on_metadata_filter_changed(self):
        """Obsłuż zmianę filtrów metadanych."""
        if self._is_updating_filter_controls:
            return

        self.current_sound_type_filter = set(self.sound_type_combo.selected_values())
        self.current_power_filter = set(self.power_combo.selected_values())
        self.current_space_filter = set(self.space_combo.selected_values())
        self.current_duration_filter = set(self.duration_combo.selected_values())
        self.apply_filters()

    def set_combo_selected_values(self, combo, selected_values):
        """Ustaw zaznaczone wartości w combo na podstawie obecnie dostępnych opcji."""
        values = []
        for index in range(combo.count()):
            value = combo.itemData(index)
            if value is None:
                value = combo.itemText(index)
            values.append(value)
        combo.set_items(values, [value for value in selected_values if value in set(values)])

    def sync_range_inputs_from_values(self):
        """Przepisz aktualne zakresy do pól tekstowych po przebudowie panelu."""
        self._is_updating_filter_controls = True
        try:
            for definition in RANGE_FILTER_DEFINITIONS:
                inputs = self.range_filter_inputs.get(definition['id'])
                if not inputs:
                    continue

                values = self.range_filter_values.get(definition['id'], {})
                min_value = self.format_filter_numeric_value(values.get('min'), definition['decimals'])
                max_value = self.format_filter_numeric_value(values.get('max'), definition['decimals'])
                inputs['min'].setText(min_value)
                inputs['max'].setText(max_value)
        finally:
            self._is_updating_filter_controls = False

    def reset_advanced_filter_values(self):
        """Wyczyść wartości filtrów bez wywoływania filtrowania po każdym polu."""
        self.current_sound_type_filter.clear()
        self.current_power_filter.clear()
        self.current_space_filter.clear()
        self.current_duration_filter.clear()

        self._is_updating_filter_controls = True
        try:
            for combo in (self.sound_type_combo, self.power_combo, self.space_combo, self.duration_combo):
                self.set_combo_selected_values(combo, [])

            for definition in RANGE_FILTER_DEFINITIONS:
                self.range_filter_values[definition['id']] = {'min': None, 'max': None}
                inputs = self.range_filter_inputs.get(definition['id'])
                if not inputs:
                    continue
                inputs['min'].clear()
                inputs['max'].clear()
        finally:
            self._is_updating_filter_controls = False

    def show_files_table_context_menu(self, position):
        """Pokaż menu kontekstowe tabeli plików."""
        item = self.files_table.itemAt(position)
        if item is None:
            return

        row = item.row()
        if not (0 <= row < len(self.current_files)):
            return

        if self.files_table.currentRow() != row:
            self.files_table.selectRow(row)

        file_info = self.current_files[row]
        menu = QMenu(self)
        similar_action = menu.addAction('Znajdź podobne')

        chosen_action = menu.exec(self.files_table.viewport().mapToGlobal(position))
        if chosen_action == similar_action:
            self.apply_similar_filters(file_info)

    def build_similar_numeric_range(self, field_id, raw_value, ratio, minimum_margin):
        """Zbuduj tolerancję zakresu dla funkcji 'Znajdź podobne'."""
        definition = RANGE_FILTER_DEFINITION_MAP[field_id]
        value = self.parse_float_filter_value(str(raw_value))
        if value is None:
            return {'min': None, 'max': None}

        margin = max(minimum_margin, abs(value) * ratio)
        lower = max(definition['minimum'], value - margin)
        upper = min(definition['maximum'], value + margin)
        return {'min': lower, 'max': upper}

    def apply_similar_filters(self, file_info):
        """Ustaw podstawowe filtry podobieństwa dla wybranego pliku."""
        if not self.keep_scope_when_finding_similar:
            self.current_folder = ''
            self.current_playlist = ''

        self.current_filter = ''
        self.search_input.clear()
        self.reset_advanced_filter_values()

        sound_types = self.get_sound_type_values(file_info)
        selected_sound_type = sound_types[:1]
        power_label = file_info.get('power_label', '').strip()
        space_label = file_info.get('space_label', '').strip()
        selected_power = [power_label] if power_label else []
        selected_space = [space_label] if space_label else []

        self._is_updating_filter_controls = True
        try:
            self.set_combo_selected_values(self.sound_type_combo, selected_sound_type)
            self.set_combo_selected_values(self.power_combo, selected_power)
            self.set_combo_selected_values(self.space_combo, selected_space)
            self.set_combo_selected_values(self.duration_combo, [])

            self.range_filter_values['duration'] = self.build_similar_numeric_range(
                'duration', file_info.get('duration'), ratio=0.25, minimum_margin=0.15
            )
            self.range_filter_values['estimated_reverb_sec'] = self.build_similar_numeric_range(
                'estimated_reverb_sec', file_info.get('estimated_reverb_sec'), ratio=0.35, minimum_margin=0.10
            )
            self.sync_range_inputs_from_values()
        finally:
            self._is_updating_filter_controls = False

        self.current_sound_type_filter = set(self.sound_type_combo.selected_values())
        self.current_power_filter = set(self.power_combo.selected_values())
        self.current_space_filter = set(self.space_combo.selected_values())
        self.current_duration_filter = set(self.duration_combo.selected_values())
        self.apply_filters()

    def get_duration_bucket(self, file_info):
        """Zwróć bucket długości pliku z rekordu biblioteki."""
        bucket = file_info.get('duration_bucket', '')
        if bucket:
            return bucket

        duration = float(file_info.get('duration', 0) or 0)
        if duration <= 0:
            return ''
        if duration <= 0.1:
            return 'Impuls'
        if duration <= 1.0:
            return 'Krótki'
        if duration <= 10.0:
            return 'Średni'
        if duration <= 60.0:
            return 'Długi'
        return 'Bardzo długi'

    def get_sound_type_values(self, file_info):
        """Zwróć listę wszystkich typów dźwięku przypisanych do pliku."""
        values = []

        primary = file_info.get('sound_type', '').strip().lower()
        if primary:
            values.append(primary)

        sound_types = file_info.get('sound_types', '')
        if sound_types:
            values.extend([
                value.strip().lower()
                for value in sound_types.split(',')
                if value.strip()
            ])

        deduplicated = []
        for value in values:
            if value not in deduplicated:
                deduplicated.append(value)
        return deduplicated
        
    def filter_by_search(self, search_text):
        """Filtruj pliki według tekstu wyszukiwania"""
        self.current_filter = search_text
        self.apply_filters()
        
    def filter_by_folder(self, folder_path):
        """Filtruj pliki według folderu"""
        self.current_folder = folder_path
        self.current_playlist = ""  # Wyczyść filtr playlisty
        self.apply_filters()
        
    def filter_by_playlist(self, playlist_name):
        """Filtruj pliki według playlisty"""
        self.current_playlist = playlist_name
        self.current_folder = ""  # Wyczyść filtr folderu
        self.apply_filters()
        
    def get_selected_file(self):
        """Zwróć aktualnie wybrany plik"""
        current_row = self.files_table.currentRow()
        if 0 <= current_row < len(self.current_files):
            return self.current_files[current_row]
        return None
        
    def get_selected_files(self):
        """Zwróć wszystkie wybrane pliki (dla drag&drop)"""
        selected_files = []
        for item in self.files_table.selectedItems():
            row = item.row()
            if 0 <= row < len(self.current_files):
                file_info = self.current_files[row]
                if file_info not in selected_files:
                    selected_files.append(file_info)
        return selected_files
        
    def select_next_file(self):
        """Wybierz następny plik"""
        current_row = self.files_table.currentRow()
        if current_row < self.files_table.rowCount() - 1:
            self.files_table.selectRow(current_row + 1)
            
    def select_previous_file(self):
        """Wybierz poprzedni plik"""
        current_row = self.files_table.currentRow()
        if current_row > 0:
            self.files_table.selectRow(current_row - 1)
            
    def on_search_changed(self):
        """Obsługa zmiany wyszukiwania (z opóźnieniem)"""
        self.search_timer.stop()
        self.search_timer.start(300)  # 300ms opóźnienia
        
    def emit_search_changed(self):
        """Emituj sygnał zmiany wyszukiwania"""
        search_text = self.search_input.text().strip()
        self.filter_by_search(search_text)
        
    def on_volume_changed(self, value):
        """Obsługa zmiany głośności"""
        self.volume_label.setText(f"{value}%")
        volume_ratio = value / 100.0
        self.volume_changed.emit(volume_ratio)
    
    def is_spot_to_existing_enabled(self):
        """
        Spot na istniejący ślad nie jest wspierany przez PTSL API.
        Import zawsze tworzy nowy ślad.
        """
        return False
        
    def populate_audio_outputs(self):
        """Wypełnij listę dostępnych wyjść audio na macOS"""
        self.audio_output_combo.clear()
        
        # Dodaj domyślne wyjście systemowe
        self.audio_output_combo.addItem("🔊 Domyślne", "default")
        
        try:
            if SOUNDDEVICE_AVAILABLE:
                devices = sd.query_devices()
                default_output = sd.default.device[1]
                
                added_devices = set()
                
                for idx, device in enumerate(devices):
                    if device['max_output_channels'] > 0:
                        device_name = device['name']
                        
                        if device_name in added_devices:
                            continue
                        added_devices.add(device_name)
                        
                        channels = device['max_output_channels']
                        
                        # Krótka nazwa dla combo (ograniczona szerokość)
                        short_name = device_name[:25] + "..." if len(device_name) > 25 else device_name
                        
                        if idx == default_output:
                            display_name = f"⭐ {short_name}"
                        else:
                            display_name = f"🔈 {short_name}"
                        
                        self.audio_output_combo.addItem(display_name, idx)
            else:
                self.audio_output_combo.addItem("🔈 MacBook Speakers", "builtin")
                self.audio_output_combo.addItem("🎧 Słuchawki", "headphones")
                
        except Exception as e:
            print(f"Błąd wykrywania urządzeń: {e}")
            self.audio_output_combo.addItem("🔈 MacBook Speakers", "builtin")
    
    def eventFilter(self, obj, event):
        """Event filter dla efektu hover na całym wierszu tabeli"""
        if obj == self.files_table.viewport():
            if event.type() == QEvent.MouseMove:
                # Pobierz wiersz pod kursorem
                index = self.files_table.indexAt(event.pos())
                new_row = index.row() if index.isValid() else -1
                
                if new_row != self._hovered_row:
                    # Przywróć poprzedni wiersz do normalnego stanu
                    if self._hovered_row >= 0:
                        self._set_row_highlight(self._hovered_row, False)
                    
                    # Podświetl nowy wiersz
                    if new_row >= 0:
                        self._set_row_highlight(new_row, True)
                    
                    self._hovered_row = new_row
                    
            elif event.type() == QEvent.Leave:
                # Przywróć poprzedni wiersz przy opuszczeniu tabeli
                if self._hovered_row >= 0:
                    self._set_row_highlight(self._hovered_row, False)
                    self._hovered_row = -1
                    
        return super().eventFilter(obj, event)
    
    def _set_row_highlight(self, row, highlight):
        """Ustaw podświetlenie wiersza"""
        if row < 0 or row >= self.files_table.rowCount():
            return
            
        # Sprawdź czy wiersz jest zaznaczony - jeśli tak, nie zmieniaj koloru
        if self.files_table.item(row, 0) and self.files_table.item(row, 0).isSelected():
            return
            
        for col in range(self.files_table.columnCount()):
            item = self.files_table.item(row, col)
            if item:
                if highlight:
                    item.setBackground(QColor("#404040"))
                else:
                    item.setBackground(QColor("transparent"))
