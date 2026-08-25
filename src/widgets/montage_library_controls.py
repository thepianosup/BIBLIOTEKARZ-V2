"""UI controls shared by the montage library panel."""

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDoubleValidator

from src.widgets.center_panel import (
    COLUMN_DEFINITIONS,
    FILTER_SECTION_DEFINITIONS,
    MultiSelectComboBox,
    RANGE_FILTER_DEFINITIONS,
)


class MontageLibrarySettingsDialog(QDialog):
    """Settings dialog for montage library columns and filter sections."""

    def __init__(self, visible_columns, visible_filter_sections, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ustawienia biblioteki montażowej")
        self.resize(640, 620)

        self.column_checkboxes = {}
        self.filter_checkboxes = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        columns_group = QGroupBox("Kolumny tabeli")
        columns_layout = QVBoxLayout(columns_group)
        columns_layout.setSpacing(6)
        for definition in COLUMN_DEFINITIONS:
            checkbox = QCheckBox(definition['label'])
            checkbox.setChecked(definition['id'] in visible_columns)
            self.column_checkboxes[definition['id']] = checkbox
            columns_layout.addWidget(checkbox)
        layout.addWidget(columns_group)

        filters_group = QGroupBox("Widoczne sekcje filtrów")
        filters_layout = QVBoxLayout(filters_group)
        filters_layout.setSpacing(6)
        for definition in FILTER_SECTION_DEFINITIONS:
            checkbox = QCheckBox(definition['label'])
            checkbox.setChecked(definition['id'] in visible_filter_sections)
            self.filter_checkboxes[definition['id']] = checkbox
            filters_layout.addWidget(checkbox)
        layout.addWidget(filters_group)

        self.reset_widths_checkbox = QCheckBox("Zresetuj zapisane szerokości kolumn")
        layout.addWidget(self.reset_widths_checkbox)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_columns(self):
        return [
            column_id
            for column_id, checkbox in self.column_checkboxes.items()
            if checkbox.isChecked()
        ]

    def selected_filter_sections(self):
        return [
            section_id
            for section_id, checkbox in self.filter_checkboxes.items()
            if checkbox.isChecked()
        ]

    def should_reset_widths(self):
        return self.reset_widths_checkbox.isChecked()


class MontageLibraryFilterPanel(QFrame):
    """External filter panel controlling the montage library table."""

    filters_changed = Signal()
    settings_requested = Signal()
    clear_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.filter_section_widgets = {}
        self.range_filter_inputs = {}
        self._is_updating = False
        self._build_ui()

    def _build_ui(self):
        self.setMinimumWidth(300)
        self.setObjectName("montageLibraryFilterPanel")
        self.setStyleSheet(
            """
            QFrame#montageLibraryFilterPanel {
                background-color: #242424;
                border: 1px solid #444;
                border-radius: 10px;
            }
            QGroupBox {
                border: 1px solid #444;
                border-radius: 8px;
                margin-top: 8px;
                padding-top: 12px;
                font-weight: 600;
                color: #e0e0e0;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
            QLabel {
                color: #e0e0e0;
            }
            QLineEdit {
                background-color: #1c1c1c;
                border: 1px solid #555;
                border-radius: 6px;
                color: #e0e0e0;
                padding: 5px 8px;
            }
            QPushButton {
                background-color: #363636;
                border: 1px solid #555;
                border-radius: 6px;
                color: #e0e0e0;
                padding: 6px 10px;
            }
            QPushButton:hover {
                background-color: #404040;
            }
            QScrollArea {
                border: none;
                background: transparent;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        title = QLabel("Filtry biblioteki")
        title.setStyleSheet("font-size: 14px; font-weight: 700;")
        header_row.addWidget(title)
        header_row.addStretch()

        settings_button = QPushButton("Ustawienia")
        settings_button.clicked.connect(self.settings_requested.emit)
        header_row.addWidget(settings_button)

        clear_button = QPushButton("Wyczyść")
        clear_button.clicked.connect(self.clear_requested.emit)
        header_row.addWidget(clear_button)
        layout.addLayout(header_row)

        helper = QLabel("Filtruj bibliotekę montażową po tagach i analizie audio.")
        helper.setWordWrap(True)
        helper.setStyleSheet("color: #aaaaaa; font-size: 11px;")
        layout.addWidget(helper)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(10)

        categories_group = QGroupBox("Kategorie i tagi")
        categories_layout = QFormLayout(categories_group)
        categories_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        categories_layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        categories_layout.setHorizontalSpacing(8)
        categories_layout.setVerticalSpacing(6)

        self.sound_type_combo = self._create_combo("Rodzaj")
        self.power_combo = self._create_combo("Moc")
        self.space_combo = self._create_combo("Przestrzeń")
        self.duration_combo = self._create_combo("Długość")

        categories_layout.addRow("Rodzaj", self.sound_type_combo)
        categories_layout.addRow("Moc", self.power_combo)
        categories_layout.addRow("Przestrzeń", self.space_combo)
        categories_layout.addRow("Długość", self.duration_combo)
        content_layout.addWidget(categories_group)
        self.filter_section_widgets['categories'] = categories_group

        for section_definition in FILTER_SECTION_DEFINITIONS:
            if section_definition['id'] == 'categories':
                continue

            group = QGroupBox(section_definition['label'])
            group_layout = QFormLayout(group)
            group_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            group_layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
            group_layout.setHorizontalSpacing(8)
            group_layout.setVerticalSpacing(6)

            for definition in RANGE_FILTER_DEFINITIONS:
                if definition['section'] != section_definition['id']:
                    continue

                row_widget = QWidget()
                row_layout = QHBoxLayout(row_widget)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.setSpacing(6)

                min_input = QLineEdit()
                min_input.setPlaceholderText('od')
                min_input.setMaximumWidth(110)
                min_validator = QDoubleValidator(
                    definition['minimum'],
                    definition['maximum'],
                    definition['decimals'],
                    min_input,
                )
                min_validator.setNotation(QDoubleValidator.Notation.StandardNotation)
                min_input.setValidator(min_validator)
                min_input.textChanged.connect(self._emit_filters_changed)

                max_input = QLineEdit()
                max_input.setPlaceholderText('do')
                max_input.setMaximumWidth(110)
                max_validator = QDoubleValidator(
                    definition['minimum'],
                    definition['maximum'],
                    definition['decimals'],
                    max_input,
                )
                max_validator.setNotation(QDoubleValidator.Notation.StandardNotation)
                max_input.setValidator(max_validator)
                max_input.textChanged.connect(self._emit_filters_changed)

                row_layout.addWidget(min_input, 1)
                row_layout.addWidget(QLabel('do'))
                row_layout.addWidget(max_input, 1)

                self.range_filter_inputs[definition['id']] = {
                    'min': min_input,
                    'max': max_input,
                }
                group_layout.addRow(definition['label'], row_widget)

            content_layout.addWidget(group)
            self.filter_section_widgets[section_definition['id']] = group

        content_layout.addStretch()
        scroll_area.setWidget(content)
        layout.addWidget(scroll_area, 1)

    def _create_combo(self, placeholder):
        combo = MultiSelectComboBox(placeholder, 220)
        combo.selection_changed.connect(self._emit_filters_changed)
        return combo

    def _emit_filters_changed(self):
        if not self._is_updating:
            self.filters_changed.emit()

    def apply_section_visibility(self, visible_sections):
        visible = set(visible_sections)
        for section_id, widget in self.filter_section_widgets.items():
            widget.setVisible(section_id in visible)

    def set_metadata_options(
        self,
        sound_types,
        power_labels,
        space_labels,
        duration_labels,
        selected_sound_types,
        selected_power,
        selected_space,
        selected_duration,
    ):
        self._is_updating = True
        try:
            self.sound_type_combo.set_items(sound_types, list(selected_sound_types))
            self.power_combo.set_items(power_labels, list(selected_power))
            self.space_combo.set_items(space_labels, list(selected_space))
            self.duration_combo.set_items(duration_labels, list(selected_duration))
        finally:
            self._is_updating = False

    def metadata_filters(self):
        return {
            'sound_types': set(self.sound_type_combo.selected_values()),
            'power': set(self.power_combo.selected_values()),
            'space': set(self.space_combo.selected_values()),
            'duration': set(self.duration_combo.selected_values()),
        }

    def range_values(self):
        values = {}
        for definition in RANGE_FILTER_DEFINITIONS:
            inputs = self.range_filter_inputs.get(definition['id'])
            if not inputs:
                continue
            values[definition['id']] = {
                'min': self._parse_float(inputs['min'].text()),
                'max': self._parse_float(inputs['max'].text()),
            }
        return values

    def set_range_values(self, range_values):
        self._is_updating = True
        try:
            for definition in RANGE_FILTER_DEFINITIONS:
                inputs = self.range_filter_inputs.get(definition['id'])
                if not inputs:
                    continue
                value = range_values.get(definition['id'], {'min': None, 'max': None})
                inputs['min'].setText(self._format_number(value.get('min'), definition['decimals']))
                inputs['max'].setText(self._format_number(value.get('max'), definition['decimals']))
        finally:
            self._is_updating = False

    def clear_controls(self):
        self._is_updating = True
        try:
            self.sound_type_combo.set_items(
                [self.sound_type_combo.itemData(index) for index in range(self.sound_type_combo.count())],
                [],
            )
            self.power_combo.set_items(
                [self.power_combo.itemData(index) for index in range(self.power_combo.count())],
                [],
            )
            self.space_combo.set_items(
                [self.space_combo.itemData(index) for index in range(self.space_combo.count())],
                [],
            )
            self.duration_combo.set_items(
                [self.duration_combo.itemData(index) for index in range(self.duration_combo.count())],
                [],
            )
            for field_inputs in self.range_filter_inputs.values():
                field_inputs['min'].clear()
                field_inputs['max'].clear()
        finally:
            self._is_updating = False

    def _parse_float(self, value):
        if not value:
            return None
        try:
            return float(value.replace(',', '.'))
        except ValueError:
            return None

    def _format_number(self, value, decimals):
        if value is None:
            return ''
        if decimals <= 0:
            return str(int(round(value)))
        return f"{float(value):.{decimals}f}".rstrip('0').rstrip('.')
