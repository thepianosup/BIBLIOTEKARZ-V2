"""
MontageLibraryPanel — panel biblioteki audio dla trybu montażu.
Zawiera: przeglądarkę folderów i playlist, wyszukiwarkę, listę plików, waveform.
"""

import json
import numpy as np
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple, List, Dict

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
                                QTableWidget, QTableWidgetItem, QHeaderView,
                                QAbstractItemView, QPushButton, QLabel,
                                QSizePolicy, QSplitter, QTreeWidget, QTreeWidgetItem,
                                QMessageBox, QDialog)
from PySide6.QtCore import Qt, Signal, QTimer, QMimeData, QUrl, QSettings
from PySide6.QtGui import (QPainter, QPen, QColor, QLinearGradient, QFont,
                            QFontMetrics, QMouseEvent, QWheelEvent)

from src.core.montage_project import MontageProject
from src.widgets.center_panel import (
    COLUMN_DEFINITIONS,
    COLUMN_DEFINITION_MAP,
    FILTER_SECTION_DEFINITIONS,
    RANGE_FILTER_DEFINITIONS,
)
from src.widgets.montage_library_controls import (
    MontageLibraryFilterPanel,
    MontageLibrarySettingsDialog,
)


class MiniWaveformWidget(QWidget):
    """Mały waveform z możliwością zaznaczania fragmentu"""
    selection_changed = Signal(float, float)
    position_clicked = Signal(float)
    selection_cleared = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.waveform_data = None
        self.duration = 0.0
        self.sample_rate = 44100
        self.selection_start: Optional[float] = None
        self.selection_end: Optional[float] = None
        self._is_selecting = False
        self._playback_position: Optional[float] = None  # current playback time in seconds
        self.setMinimumHeight(60)
        self.setMaximumHeight(100)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_waveform(self, audio_data, sample_rate: int, duration: float):
        if audio_data is None:
            self.waveform_data = None
            self.update()
            return
        # Keep signed data like main window
        if len(audio_data.shape) > 1:
            mono = np.mean(audio_data, axis=1)
        else:
            mono = audio_data
        # Downsample with stride to 4000 points
        target_points = min(4000, len(mono))
        downsample_factor = max(1, len(mono) // target_points)
        downsampled = mono[::downsample_factor]
        max_val = np.max(np.abs(downsampled))
        if max_val > 0:
            self.waveform_data = downsampled / max_val * 0.95
        else:
            self.waveform_data = downsampled
        self.duration = duration
        self.sample_rate = sample_rate
        self.selection_start = None
        self.selection_end = None
        self.update()

    def clear(self):
        self.waveform_data = None
        self.duration = 0.0
        self.selection_start = None
        self.selection_end = None
        self._playback_position = None
        self.update()

    def set_playback_position(self, position: Optional[float]):
        """Set current playback position in seconds (None to hide)"""
        self._playback_position = position
        self.update()

    def has_selection(self) -> bool:
        return (self.selection_start is not None and self.selection_end is not None
                and abs(self.selection_end - self.selection_start) > 0.01)

    def get_selection(self) -> Optional[Tuple[float, float]]:
        if self.selection_start is not None and self.selection_end is not None and abs(self.selection_end - self.selection_start) > 0.01:
            return (min(self.selection_start, self.selection_end), max(self.selection_start, self.selection_end))
        return None

    def _x_to_time(self, x: int) -> float:
        if self.width() <= 0 or self.duration <= 0:
            return 0
        return (x / self.width()) * self.duration

    def _time_to_x(self, t: float) -> int:
        if self.duration <= 0:
            return 0
        return int((t / self.duration) * self.width())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        
        # Dark gradient background like main window
        gradient = QLinearGradient(0, 0, 0, h)
        gradient.setColorAt(0, QColor(25, 25, 25))
        gradient.setColorAt(1, QColor(35, 35, 35))
        painter.fillRect(0, 0, w, h, gradient)

        if self.waveform_data is None:
            painter.setPen(QColor("#555"))
            painter.setFont(QFont("Helvetica Neue", 10))
            painter.drawText(0, 0, w, h, Qt.AlignmentFlag.AlignCenter, "Wybierz plik z listy")
            painter.end()
            return

        sel_s = self.selection_start
        sel_e = self.selection_end
        has_sel = sel_s is not None and sel_e is not None and abs(sel_e - sel_s) > 0.01
        selection_start = 0.0
        selection_end = 0.0
        if has_sel:
            assert sel_s is not None and sel_e is not None
            selection_start = min(sel_s, sel_e)
            selection_end = max(sel_s, sel_e)

        if has_sel:
            sx = self._time_to_x(selection_start)
            ex = self._time_to_x(selection_end)
            painter.fillRect(sx, 0, ex - sx, h, QColor(76, 170, 255, 26))

        # Draw waveform — vertical lines per pixel like main window
        center_y = h / 2
        num_samples = len(self.waveform_data)
        samples_per_pixel = num_samples / max(1, w)

        # Center line
        painter.setPen(QPen(QColor(60, 60, 60), 1))
        painter.drawLine(0, int(center_y), w, int(center_y))

        for x in range(w):
            start_idx = int(x * samples_per_pixel)
            end_idx = int((x + 1) * samples_per_pixel)
            end_idx = min(end_idx, num_samples)
            if start_idx >= num_samples:
                break

            segment = self.waveform_data[start_idx:end_idx]
            if len(segment) > 0:
                min_val = float(np.min(segment))
                max_val = float(np.max(segment))

                top_y = int(center_y - max_val * center_y * 0.85)
                bot_y = int(center_y - min_val * center_y * 0.85)

                # Dynamic color based on amplitude
                intensity = min(1.0, max(abs(max_val), abs(min_val)) * 3)
                if intensity < 0.3:
                    color = QColor(int(100 + intensity * 200), int(150 + intensity * 50), 255)
                elif intensity < 0.7:
                    color = QColor(int(50 + intensity * 150), int(200 + intensity * 55), int(255 - intensity * 100))
                else:
                    color = QColor(255, int(200 - (intensity-0.7) * 100), int(100 - (intensity-0.7) * 100))

                if has_sel:
                    t = self._x_to_time(x)
                    if selection_start <= t <= selection_end:
                        color = color.lighter(112)

                painter.setPen(QPen(color, 1))
                painter.drawLine(x, top_y, x, bot_y)

        if has_sel:
            sx = self._time_to_x(selection_start)
            ex = self._time_to_x(selection_end)
            painter.setPen(QPen(QColor(120, 195, 255, 150), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(sx, 0, ex - sx, h - 1)
            sel = self.get_selection()
            if sel:
                dur = sel[1] - sel[0]
                painter.setPen(QColor("#ccc"))
                painter.setFont(QFont("Menlo", 8))
                painter.drawText(sx + 3, 2, 80, 14, Qt.AlignmentFlag.AlignLeft, f"{dur:.2f}s")

        # Playback position indicator
        if self._playback_position is not None and self.duration > 0:
            px = self._time_to_x(self._playback_position)
            if 0 <= px <= w:
                painter.setPen(QPen(QColor("#ff4444"), 2))
                painter.drawLine(px, 0, px, h)

        painter.setPen(QPen(QColor("#444"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(0, 0, w - 1, h - 1)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)

        t = self._x_to_time(int(event.position().x()))
        bottom_zone = event.position().y() >= self.height() * 0.55

        if bottom_zone:
            self.position_clicked.emit(t)
            self.update()
            return

        self.selection_start = t
        self.selection_end = t
        self._is_selecting = True
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._is_selecting:
            t = self._x_to_time(int(event.position().x()))
            t = max(0, min(t, self.duration))
            self.selection_end = t
            self.update()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._is_selecting:
            self._is_selecting = False
            if self.has_selection():
                sel = self.get_selection()
                if sel:
                    self.selection_changed.emit(sel[0], sel[1])
            else:
                self.selection_start = None
                self.selection_end = None
            self.update()
            return

        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.selection_start = None
        self.selection_end = None
        self.selection_cleared.emit()
        self.update()


class MontageLibraryPanel(QWidget):
    """Panel biblioteki audio z przeglądarką folderów i playlist."""

    add_to_timeline = Signal(str, str, float, float)  # file_path, name, source_in, source_out
    file_preview_requested = Signal(str)
    preview_seek_requested = Signal(float)

    def __init__(self, project: MontageProject, parent=None):
        super().__init__(parent)
        self.project = project
        self.settings = QSettings()
        self.all_files: list = []
        self.current_files: list = []
        self._current_file_path: Optional[str] = None
        self._folders_data: List[str] = []
        self._playlists_data: Dict[str, list] = {}
        self._current_folder_filter: Optional[str] = None
        self._current_playlist_filter: Optional[str] = None
        self._preview_start_time = 0.0
        self.current_sound_type_filter = set()
        self.current_power_filter = set()
        self.current_space_filter = set()
        self.current_duration_filter = set()
        self.range_filter_values = {
            definition['id']: {'min': None, 'max': None}
            for definition in RANGE_FILTER_DEFINITIONS
        }
        self.column_widths = self.load_json_setting('montage_library/column_widths', {})
        self.visible_column_ids = self.load_json_setting(
            'montage_library/visible_columns',
            self.get_default_visible_columns(),
        )
        self.visible_filter_sections = set(self.load_json_setting(
            'montage_library/visible_filter_sections',
            self.get_default_visible_filter_sections(),
        ))
        self.active_column_ids: List[str] = []
        self.filter_panel: Optional[MontageLibraryFilterPanel] = None

        self.init_ui()
        self.connect_signals()
        self.configure_files_table_columns()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        header = QHBoxLayout()
        title = QLabel("🔍 BIBLIOTEKA AUDIO")
        title.setStyleSheet("color: #e0e0e0; font-weight: bold; font-size: 12px; background: transparent;")
        header.addWidget(title)
        header.addStretch()

        self.settings_button = QPushButton("Ustawienia")
        self.settings_button.setMaximumWidth(90)
        self.settings_button.setStyleSheet(
            "QPushButton { background-color: #363636; border: 1px solid #555; border-radius: 4px; color: #e0e0e0; padding: 4px 10px; }"
            "QPushButton:hover { background-color: #404040; }"
        )
        header.addWidget(self.settings_button)

        self.file_count_label = QLabel("0 plików")
        self.file_count_label.setStyleSheet("color: #888; font-size: 11px; background: transparent;")
        header.addWidget(self.file_count_label)
        layout.addLayout(header)

        # ── Folder/playlist browser ──
        self.browser_tree = QTreeWidget()
        self.browser_tree.setHeaderHidden(True)
        self.browser_tree.setMaximumHeight(180)
        self.browser_tree.setStyleSheet("""
            QTreeWidget { background-color: #2b2b2b; border: 1px solid #444; border-radius: 4px;
                          font-size: 11px; color: #e0e0e0; }
            QTreeWidget::item { padding: 3px 4px; }
            QTreeWidget::item:selected { background-color: #4a90e2; color: white; }
            QTreeWidget::item:hover { background-color: #3a3a3a; }
            QScrollBar:vertical { background-color: #2b2b2b; width: 8px; }
            QScrollBar::handle:vertical { background-color: #555; border-radius: 4px; }
        """)
        self.browser_tree.itemClicked.connect(self._on_browser_item_clicked)
        self.browser_tree.itemExpanded.connect(self._on_browser_item_expanded)
        layout.addWidget(self.browser_tree)

        # ── Search ──
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Szukaj w bibliotece...")
        self.search_input.setStyleSheet("""
            QLineEdit { background-color: #2b2b2b; border: 1px solid #555; border-radius: 4px;
                        padding: 6px 10px; font-size: 12px; color: #e0e0e0; }
            QLineEdit:focus { border-color: #4a90e2; }
        """)
        layout.addWidget(self.search_input)

        self._search_timer = QTimer()
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(300)
        self._search_timer.timeout.connect(self._do_search)
        self.search_input.textChanged.connect(lambda: self._search_timer.start())

        # ── Tabela plików ──
        self.files_table = QTableWidget()
        self.files_table.setStyleSheet("""
            QTableWidget { background-color: #2b2b2b; border: 1px solid #444; border-radius: 4px;
                           gridline-color: transparent; font-size: 11px;
                           selection-background-color: #4a90e2; selection-color: white; color: #e0e0e0; }
            QTableWidget::item { padding: 3px 6px; border-bottom: 1px solid #353535; }
            QTableWidget::item:selected { background-color: #4a90e2; color: white; }
            QHeaderView::section { background-color: #353535; padding: 4px 6px; border: none;
                                   border-bottom: 1px solid #555; font-weight: 600; font-size: 10px; color: #aaa; }
            QScrollBar:vertical { background-color: #2b2b2b; width: 8px; }
            QScrollBar::handle:vertical { background-color: #555; border-radius: 4px; min-height: 20px; }
        """)
        self.files_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.files_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.files_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.files_table.verticalHeader().setVisible(False)
        self.files_table.setShowGrid(False)
        self.files_table.setDragEnabled(True)
        self.files_table.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.files_table.horizontalHeader().sectionResized.connect(self.on_column_resized)
        layout.addWidget(self.files_table)

        # ── Waveform ──
        self.waveform = MiniWaveformWidget()
        layout.addWidget(self.waveform)

    def connect_signals(self):
        self.files_table.itemSelectionChanged.connect(self._on_file_selected)
        self.files_table.itemDoubleClicked.connect(self._on_file_double_clicked)
        self.waveform.selection_changed.connect(self._on_waveform_selection)
        self.waveform.selection_cleared.connect(self._on_waveform_selection_cleared)
        self.waveform.position_clicked.connect(self._on_waveform_position_clicked)
        self.settings_button.clicked.connect(self.open_library_settings_dialog)

    # ─── Data ─────────────────────────────────────────────────

    def set_library_files(self, files: list):
        self.all_files = files
        self.populate_filter_options()
        self.apply_filters()

    def set_folders_data(self, folders: List[str]):
        self._folders_data = folders
        self._rebuild_browser_tree()

    def set_playlists_data(self, playlists: Dict[str, list]):
        self._playlists_data = playlists
        self._rebuild_browser_tree()

    def bind_filter_panel(self, filter_panel: MontageLibraryFilterPanel):
        self.filter_panel = filter_panel
        self.filter_panel.filters_changed.connect(self.on_external_filters_changed)
        self.filter_panel.settings_requested.connect(self.open_library_settings_dialog)
        self.filter_panel.clear_requested.connect(self.clear_filters)
        self.filter_panel.apply_section_visibility(self.visible_filter_sections)
        self.filter_panel.set_range_values(self.range_filter_values)
        self.populate_filter_options()

    def get_default_visible_columns(self):
        return ['name', 'sound_type', 'power_label', 'space_label', 'duration', 'channels']

    def get_default_visible_filter_sections(self):
        return [
            definition['id']
            for definition in FILTER_SECTION_DEFINITIONS
            if definition['default_visible']
        ]

    def load_json_setting(self, key, default):
        value = self.settings.value(key)
        if not value:
            return default
        try:
            return json.loads(value)
        except (TypeError, json.JSONDecodeError):
            return default

    def save_json_setting(self, key, value):
        self.settings.setValue(key, json.dumps(value, ensure_ascii=False))

    def configure_files_table_columns(self):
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
            header.setSectionResizeMode(index, QHeaderView.ResizeMode.Interactive)
            width = int(self.column_widths.get(
                column_id,
                COLUMN_DEFINITION_MAP[column_id]['default_width'],
            ))
            header.resizeSection(index, width)

    def on_column_resized(self, logical_index, _old_size, new_size):
        if logical_index >= len(self.active_column_ids):
            return

        column_id = self.active_column_ids[logical_index]
        self.column_widths[column_id] = int(new_size)
        self.save_json_setting('montage_library/column_widths', self.column_widths)

    def open_library_settings_dialog(self):
        dialog = MontageLibrarySettingsDialog(
            visible_columns=self.visible_column_ids,
            visible_filter_sections=list(self.visible_filter_sections),
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        selected_columns = dialog.selected_columns()
        if not selected_columns:
            QMessageBox.warning(self, 'Biblioteka montażowa', 'Musisz zostawić przynajmniej jedną widoczną kolumnę.')
            return

        self.visible_column_ids = selected_columns
        self.visible_filter_sections = set(dialog.selected_filter_sections())

        if dialog.should_reset_widths():
            self.column_widths = {}
            self.save_json_setting('montage_library/column_widths', self.column_widths)

        self.save_json_setting('montage_library/visible_columns', self.visible_column_ids)
        self.save_json_setting('montage_library/visible_filter_sections', list(self.visible_filter_sections))
        self.configure_files_table_columns()
        if self.filter_panel:
            self.filter_panel.apply_section_visibility(self.visible_filter_sections)
        self.populate_table()

    def _rebuild_browser_tree(self):
        self.browser_tree.clear()

        # "Wszystkie" item
        all_item = QTreeWidgetItem(["📂 Wszystkie pliki"])
        all_item.setData(0, Qt.ItemDataRole.UserRole, "__all__")
        all_item.setFont(0, QFont("Helvetica Neue", 11, QFont.Weight.Bold))
        self.browser_tree.addTopLevelItem(all_item)

        # Foldery (with subfolders)
        if self._folders_data:
            folders_root = QTreeWidgetItem(["📁 Foldery"])
            folders_root.setFont(0, QFont("Helvetica Neue", 11, QFont.Weight.Bold))
            folders_root.setForeground(0, QColor("#4a90e2"))
            self.browser_tree.addTopLevelItem(folders_root)
            for folder_path in self._folders_data:
                name = Path(folder_path).name
                item = QTreeWidgetItem([f"  {name}"])
                item.setData(0, Qt.ItemDataRole.UserRole, f"folder:{folder_path}")
                item.setToolTip(0, folder_path)
                # Add subfolders with lazy loading
                self._add_subfolders_to_browser(item, folder_path)
                folders_root.addChild(item)
            folders_root.setExpanded(True)

        # Playlisty
        if self._playlists_data:
            pl_root = QTreeWidgetItem(["🎵 Playlisty"])
            pl_root.setFont(0, QFont("Helvetica Neue", 11, QFont.Weight.Bold))
            pl_root.setForeground(0, QColor("#e2c94a"))
            self.browser_tree.addTopLevelItem(pl_root)
            for pl_name in sorted(self._playlists_data.keys()):
                count = len(self._playlists_data[pl_name])
                item = QTreeWidgetItem([f"  {pl_name} ({count})"])
                item.setData(0, Qt.ItemDataRole.UserRole, f"playlist:{pl_name}")
                pl_root.addChild(item)
            pl_root.setExpanded(True)

    def _add_subfolders_to_browser(self, parent_item, parent_path: str):
        """Add subfolders with lazy loading (dummy 'Loading...' children)"""
        try:
            path = Path(parent_path)
            for subfolder in sorted(path.iterdir(), key=lambda p: p.name.lower()):
                if subfolder.is_dir() and not subfolder.name.startswith('.'):
                    sub_item = QTreeWidgetItem([f"  {subfolder.name}"])
                    sub_item.setData(0, Qt.ItemDataRole.UserRole, f"folder:{subfolder}")
                    sub_item.setToolTip(0, str(subfolder))
                    # Check if this subfolder has children (for expand indicator)
                    try:
                        has_children = any(
                            c.is_dir() and not c.name.startswith('.')
                            for c in subfolder.iterdir()
                        )
                        if has_children:
                            dummy = QTreeWidgetItem(["Loading..."])
                            sub_item.addChild(dummy)
                    except PermissionError:
                        pass
                    parent_item.addChild(sub_item)
        except (PermissionError, OSError):
            pass

    def _on_browser_item_expanded(self, item):
        """Handle folder expand — replace dummy with real subfolders"""
        if item.childCount() == 1 and item.child(0).text(0) == "Loading...":
            item.removeChild(item.child(0))
            data = item.data(0, Qt.ItemDataRole.UserRole)
            if data and data.startswith("folder:"):
                folder_path = data[7:]
                self._add_subfolders_to_browser(item, folder_path)

    def _on_browser_item_clicked(self, item, column):
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return
        self._current_folder_filter = None
        self._current_playlist_filter = None

        if data == "__all__":
            pass  # No filter
        elif data.startswith("folder:"):
            self._current_folder_filter = data[7:]
        elif data.startswith("playlist:"):
            self._current_playlist_filter = data[9:]

        self.apply_filters()

    def set_search_text(self, text: str):
        self.search_input.setText(text)

    def _do_search(self):
        self.apply_filters()

    def on_external_filters_changed(self):
        if not self.filter_panel:
            return

        metadata_filters = self.filter_panel.metadata_filters()
        self.current_sound_type_filter = metadata_filters['sound_types']
        self.current_power_filter = metadata_filters['power']
        self.current_space_filter = metadata_filters['space']
        self.current_duration_filter = metadata_filters['duration']
        self.range_filter_values = self.filter_panel.range_values()
        self.apply_filters()

    def clear_filters(self):
        self.search_input.clear()
        self.current_sound_type_filter.clear()
        self.current_power_filter.clear()
        self.current_space_filter.clear()
        self.current_duration_filter.clear()
        self.range_filter_values = {
            definition['id']: {'min': None, 'max': None}
            for definition in RANGE_FILTER_DEFINITIONS
        }
        if self.filter_panel:
            self.filter_panel.clear_controls()
            self.filter_panel.set_range_values(self.range_filter_values)
        self.populate_filter_options()
        self.apply_filters()

    def populate_filter_options(self):
        if not self.filter_panel:
            return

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

        self.filter_panel.set_metadata_options(
            sound_types=sound_types,
            power_labels=power_labels,
            space_labels=space_labels,
            duration_labels=duration_labels,
            selected_sound_types=self.current_sound_type_filter,
            selected_power=self.current_power_filter,
            selected_space=self.current_space_filter,
            selected_duration=self.current_duration_filter,
        )
        self.filter_panel.apply_section_visibility(self.visible_filter_sections)
        self.filter_panel.set_range_values(self.range_filter_values)

    def apply_filters(self):
        query = self.search_input.text().strip().lower()

        # Start with all files or filtered by folder/playlist
        base_files = self.all_files

        if self._current_folder_filter:
            folder = self._current_folder_filter
            base_files = [f for f in self.all_files if f.get('folder', '').startswith(folder) or f.get('path', '').startswith(folder)]

        if self._current_playlist_filter:
            pl_name = self._current_playlist_filter
            pl_paths = set(self._playlists_data.get(pl_name, []))
            base_files = [f for f in self.all_files if f.get('path', '') in pl_paths]

        filtered_files = base_files

        if self.current_sound_type_filter:
            filtered_files = [
                file_info for file_info in filtered_files
                if any(sound_type in self.current_sound_type_filter for sound_type in self.get_sound_type_values(file_info))
            ]

        if self.current_power_filter:
            filtered_files = [
                file_info for file_info in filtered_files
                if file_info.get('power_label', '').strip() in self.current_power_filter
            ]

        if self.current_space_filter:
            filtered_files = [
                file_info for file_info in filtered_files
                if file_info.get('space_label', '').strip() in self.current_space_filter
            ]

        if self.current_duration_filter:
            filtered_files = [
                file_info for file_info in filtered_files
                if self.get_duration_bucket(file_info) in self.current_duration_filter
            ]

        filtered_files = [
            file_info for file_info in filtered_files
            if self.record_matches_numeric_filters(file_info)
        ]

        if query:
            search_terms = query.split()
            search_filtered = []
            for file_info in filtered_files:
                searchable = ' '.join([
                    file_info.get('name', ''),
                    file_info.get('title', ''),
                    file_info.get('description', ''),
                    file_info.get('comment', ''),
                ]).lower()
                if all(term in searchable for term in search_terms):
                    search_filtered.append(file_info)
            filtered_files = search_filtered

        self.current_files = filtered_files
        self.populate_table()
        self.file_count_label.setText(f"{len(self.current_files)} plików")

    def populate_table(self):
        self.files_table.setRowCount(len(self.current_files))
        for row, file_info in enumerate(self.current_files):
            for column_index, column_id in enumerate(self.active_column_ids):
                display_value = self.get_column_display_value(file_info, column_id)
                item = QTableWidgetItem(display_value)

                if column_id == 'name':
                    item.setToolTip(file_info.get('path', ''))
                    item.setData(Qt.ItemDataRole.UserRole, file_info.get('path', ''))
                elif column_id in {'description', 'source_file', 'folder'}:
                    item.setToolTip(display_value)

                if column_id in {
                    'duration', 'channels', 'sample_rate', 'bit_depth', 'peak_db', 'rms_db',
                    'lufs_integrated', 'dynamic_range_db', 'estimated_reverb_sec',
                    'transient_density', 'spectral_centroid_hz', 'spectral_bandwidth_hz',
                    'spectral_rolloff_hz', 'zero_crossing_rate', 'size', 'power_level', 'space_level'
                }:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

                self.files_table.setItem(row, column_index, item)

    def _on_file_selected(self):
        row = self.files_table.currentRow()
        if 0 <= row < len(self.current_files):
            fi = self.current_files[row]
            file_path = fi.get('path', '')
            if file_path and Path(file_path).exists():
                self._current_file_path = file_path
                self._preview_start_time = 0.0
                self._load_waveform(file_path)
                self.file_preview_requested.emit(file_path)

    def _on_file_double_clicked(self, item):
        """Double-click = dodaj do timeline"""
        self._emit_add_to_timeline()

    def _emit_add_to_timeline(self):
        """Emit signal to add current file (or selection) to timeline"""
        if not self._current_file_path:
            return
        name = Path(self._current_file_path).stem
        sel = self.waveform.get_selection()
        if sel:
            self.add_to_timeline.emit(self._current_file_path, name, sel[0], sel[1])
        else:
            try:
                import soundfile as sf
                info = sf.info(self._current_file_path)
                self.add_to_timeline.emit(self._current_file_path, name, 0.0, info.duration)
            except Exception:
                self.add_to_timeline.emit(self._current_file_path, name, 0.0, 0.0)

    def add_current_to_timeline(self):
        """Public method called from shortcut Cmd+Left"""
        self._emit_add_to_timeline()

    def _load_waveform(self, file_path: str):
        try:
            import soundfile as sf
            info = sf.info(file_path)
            # Limit read to max ~10 seconds worth of samples for waveform display
            # to prevent OOM on very large files
            max_frames = min(info.frames, int(info.samplerate * max(info.duration, 1)))
            # For very long files, read at most 2M frames for waveform overview
            if max_frames > 2_000_000:
                # Read evenly spaced chunks
                step = max_frames // 2_000_000
                data, sr = sf.read(file_path, dtype='float32', stop=max_frames)
                if len(data.shape) > 1:
                    data = data[::step]
                else:
                    data = data[::step]
            else:
                data, sr = sf.read(file_path, dtype='float32')
            self.waveform.set_waveform(data, sr, info.duration)
            self.waveform.set_playback_position(self._preview_start_time)
        except Exception as e:
            print(f"⚠️ Nie można załadować waveform: {e}")
            self.waveform.clear()

    def _on_waveform_selection(self, start: float, end: float):
        self._preview_start_time = start
        self.waveform.set_playback_position(start)

    def _on_waveform_selection_cleared(self):
        self._preview_start_time = 0.0
        self.waveform.set_playback_position(0.0)

    def _on_waveform_position_clicked(self, position: float):
        position = max(0.0, min(position, self.waveform.duration))
        self._preview_start_time = position
        self.waveform.set_playback_position(position)
        self.preview_seek_requested.emit(position)

    def get_preview_start_time(self) -> float:
        return self._preview_start_time

    def get_description_text(self, file_info):
        if file_info.get('description'):
            return file_info.get('description', '')
        if file_info.get('comment'):
            return file_info.get('comment', '')
        return ''

    def get_column_display_value(self, file_info, column_id):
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

    def format_duration(self, duration_seconds):
        if not duration_seconds or duration_seconds <= 0:
            return ''
        minutes = int(duration_seconds // 60)
        seconds = int(duration_seconds % 60)
        return f'{minutes:02d}:{seconds:02d}'

    def format_file_size(self, size_bytes):
        if size_bytes == 0:
            return '0 B'
        size_names = ['B', 'KB', 'MB', 'GB']
        import math
        index = int(math.floor(math.log(size_bytes, 1024)))
        scale = math.pow(1024, index)
        size = round(size_bytes / scale, 2)
        return f'{size} {size_names[index]}'

    def get_duration_bucket(self, file_info):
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

    def get_numeric_field_value(self, file_info, field_id):
        value = file_info.get(field_id)
        if value in ('', None):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def record_matches_numeric_filters(self, file_info):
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

    def get_current_file_path(self) -> Optional[str]:
        return self._current_file_path

    def has_focus_on_files(self) -> bool:
        """Check if focus is on the file table or waveform"""
        return self.files_table.hasFocus() or self.waveform.hasFocus() or self.search_input.hasFocus()
