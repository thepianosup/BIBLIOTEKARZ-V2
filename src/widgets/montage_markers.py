"""
MarkerPanel — lista markerów z Pro Tools z filtrowaniem i nawigacją.
Uproszczony widok: #, Nazwa, Komentarz (bez TC).
"""

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget,
                                QTableWidgetItem, QHeaderView, QAbstractItemView,
                                QLineEdit, QLabel, QPushButton)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont

from src.core.montage_project import MontageProject, MontageMarker, TRACK_COLORS


class MarkerPanel(QWidget):
    marker_selected = Signal(object)

    def __init__(self, project: MontageProject, parent=None):
        super().__init__(parent)
        self.project = project
        self.all_markers: list = []
        self.filtered_markers: list = []
        self._current_marker_idx = -1
        self.init_ui()
        self.project.markers_loaded.connect(self._refresh_markers)
        self.markers_table.itemSelectionChanged.connect(self._on_marker_selected)
        self.markers_table.itemDoubleClicked.connect(self._on_marker_double_clicked)

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        header = QHBoxLayout()
        title = QLabel("📍 MARKERY")
        title.setStyleSheet("color: #e0e0e0; font-weight: bold; font-size: 12px; background: transparent;")
        header.addWidget(title)
        header.addStretch()
        self.marker_count_label = QLabel("0")
        self.marker_count_label.setStyleSheet("color: #888; font-size: 11px; background: transparent;")
        header.addWidget(self.marker_count_label)
        layout.addLayout(header)

        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Filtruj markery...")
        self.filter_input.setStyleSheet("""
            QLineEdit { background-color: #2b2b2b; border: 1px solid #555; border-radius: 4px;
                        padding: 4px 8px; font-size: 11px; color: #e0e0e0; }
            QLineEdit:focus { border-color: #4a90e2; }
        """)
        self.filter_input.textChanged.connect(self._apply_filter)
        layout.addWidget(self.filter_input)

        self.markers_table = QTableWidget()
        self.markers_table.setColumnCount(3)
        self.markers_table.setHorizontalHeaderLabels(["#", "Nazwa", "Komentarz"])
        self.markers_table.setStyleSheet("""
            QTableWidget { background-color: #2b2b2b; border: 1px solid #444; border-radius: 4px;
                           gridline-color: transparent; font-size: 12px;
                           selection-background-color: #4a90e2; selection-color: white; color: #e0e0e0; }
            QTableWidget::item { padding: 5px 8px; border-bottom: 1px solid #353535; }
            QTableWidget::item:selected { background-color: #4a90e2; color: white; }
            QHeaderView::section { background-color: #353535; padding: 4px 6px; border: none;
                                   border-bottom: 1px solid #555; font-weight: 600; font-size: 10px; color: #aaa; }
            QScrollBar:vertical { background-color: #2b2b2b; width: 8px; }
            QScrollBar::handle:vertical { background-color: #555; border-radius: 4px; min-height: 20px; }
        """)
        self.markers_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.markers_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.markers_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.markers_table.verticalHeader().setVisible(False)
        self.markers_table.setShowGrid(False)
        h = self.markers_table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        h.resizeSection(0, 30)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.markers_table)

        nav_row = QHBoxLayout()
        btn_style = """QPushButton { background-color: #353535; border: 1px solid #555; border-radius: 4px;
                       color: #e0e0e0; padding: 4px 12px; font-size: 11px; }
                       QPushButton:hover { background-color: #4a4a4a; }"""
        self.prev_btn = QPushButton("◀ Poprzedni")
        self.prev_btn.setStyleSheet(btn_style)
        self.prev_btn.clicked.connect(self.go_to_previous_marker)
        nav_row.addWidget(self.prev_btn)
        self.next_btn = QPushButton("Następny ▶")
        self.next_btn.setStyleSheet(btn_style)
        self.next_btn.clicked.connect(self.go_to_next_marker)
        nav_row.addWidget(self.next_btn)
        layout.addLayout(nav_row)

    def _refresh_markers(self):
        self.all_markers = list(self.project.markers)
        self._apply_filter()

    def _apply_filter(self):
        text = self.filter_input.text().strip().lower()
        if text:
            self.filtered_markers = [m for m in self.all_markers if text in m.name.lower() or text in m.comments.lower()]
        else:
            self.filtered_markers = list(self.all_markers)
        self._populate_table()
        self.marker_count_label.setText(f"{len(self.filtered_markers)}/{len(self.all_markers)}")

    def _populate_table(self):
        self.markers_table.setRowCount(len(self.filtered_markers))
        for row, marker in enumerate(self.filtered_markers):
            num_item = QTableWidgetItem(str(marker.number))
            num_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            color = QColor(TRACK_COLORS[marker.color_index % len(TRACK_COLORS)])
            num_item.setForeground(color)
            num_item.setFont(QFont("Menlo", 11, QFont.Weight.Bold))
            self.markers_table.setItem(row, 0, num_item)

            name_item = QTableWidgetItem(marker.name)
            name_item.setForeground(color)
            name_item.setFont(QFont("Helvetica Neue", 13, QFont.Weight.Bold))
            self.markers_table.setItem(row, 1, name_item)

            comment_item = QTableWidgetItem(marker.comments)
            comment_item.setFont(QFont("Helvetica Neue", 11))
            self.markers_table.setItem(row, 2, comment_item)
            self.markers_table.setRowHeight(row, 32)

    def _on_marker_selected(self):
        row = self.markers_table.currentRow()
        if 0 <= row < len(self.filtered_markers):
            self._current_marker_idx = row

    def _on_marker_double_clicked(self, item):
        row = self.markers_table.currentRow()
        if 0 <= row < len(self.filtered_markers):
            self._current_marker_idx = row
            self.marker_selected.emit(self.filtered_markers[row])

    def go_to_next_marker(self):
        if not self.filtered_markers:
            return
        self._current_marker_idx = min(self._current_marker_idx + 1, len(self.filtered_markers) - 1)
        self.markers_table.selectRow(self._current_marker_idx)
        self.marker_selected.emit(self.filtered_markers[self._current_marker_idx])

    def go_to_previous_marker(self):
        if not self.filtered_markers:
            return
        self._current_marker_idx = max(self._current_marker_idx - 1, 0)
        self.markers_table.selectRow(self._current_marker_idx)
        self.marker_selected.emit(self.filtered_markers[self._current_marker_idx])

    def select_marker_by_time(self, seconds: float):
        if not self.filtered_markers:
            return
        closest_idx = min(range(len(self.filtered_markers)), key=lambda i: abs(self.filtered_markers[i].start_seconds - seconds))
        self._current_marker_idx = closest_idx
        self.markers_table.selectRow(closest_idx)
