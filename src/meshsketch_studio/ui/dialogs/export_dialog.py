"""Export options dialog."""

from __future__ import annotations

import os

from ...services.export import export_preset_options
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


FORMAT_FILTERS = {
    "png": ("PNG image (*.png)", ".png"),
    "jpg": ("JPEG image (*.jpg)", ".jpg"),
    "tiff": ("TIFF image (*.tif)", ".tif"),
    "svg": ("SVG vector (*.svg)", ".svg"),
    "pdf": ("PDF document (*.pdf)", ".pdf"),
    "csv": ("CSV data (*.csv)", ".csv"),
    "dxf": ("DXF drawing (*.dxf)", ".dxf"),
}

# EXP-02 content switches: (key, default)
CONTENT_SWITCHES = (
    ("meshes", True),
    ("nodes", True),
    ("shapes", True),
    ("numbering", True),
    ("markers", True),
    ("highlights", False),
    ("annotations", True),
)


class ExportDialog(QDialog):
    def __init__(self, tr, defaults: dict | None = None, parent=None) -> None:
        super().__init__(parent)
        self.tr = tr
        defaults = defaults or {}
        self.setWindowTitle(tr("dialog.export"))
        self.setModal(True)
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        form = QFormLayout()
        root.addLayout(form)

        self.preset_combo = QComboBox(self)
        self.preset_combo.addItem(tr("export.preset_custom"), "custom")
        for name in ("journal", "report", "poster", "screen", "print"):
            self.preset_combo.addItem(tr(f"export.preset.{name}"), name)
        self.preset_combo.currentIndexChanged.connect(self._apply_preset)
        form.addRow(tr("export.preset"), self.preset_combo)

        self.format_combo = QComboBox(self)
        for key in ("png", "jpg", "tiff", "svg", "pdf", "csv", "dxf"):
            self.format_combo.addItem(key.upper(), key)
        index = self.format_combo.findData(defaults.get("format", "png"))
        self.format_combo.setCurrentIndex(max(0, index))
        form.addRow(tr("export.format"), self.format_combo)

        path_row = QHBoxLayout()
        self.path_edit = QLineEdit(self)
        path_row.addWidget(self.path_edit, 1)
        browse = QPushButton("…", self)
        browse.clicked.connect(self._browse)
        path_row.addWidget(browse)
        holder = QWidget(self)
        holder.setLayout(path_row)
        form.addRow(tr("export.file"), holder)

        self.dpi_spin = QSpinBox(self)
        self.dpi_spin.setRange(36, 2400)
        self.dpi_spin.setValue(int(defaults.get("dpi", 300)))
        form.addRow(tr("export.dpi"), self.dpi_spin)

        self.quality_spin = QSpinBox(self)
        self.quality_spin.setRange(1, 100)
        self.quality_spin.setValue(int(defaults.get("jpeg_quality", 95)))
        form.addRow(tr("export.jpeg_quality"), self.quality_spin)

        self.background_combo = QComboBox(self)
        self.background_combo.addItem(tr("export.background_white"), "white")
        self.background_combo.addItem(tr("export.background_transparent"), "transparent")
        self.background_combo.addItem(tr("export.background_custom"), "custom")
        self.background_combo.currentIndexChanged.connect(self._background_changed)
        form.addRow(tr("export.background"), self.background_combo)

        self.background_edit = QLineEdit(str(defaults.get("background", "#FFFFFF")), self)
        form.addRow(tr("export.background_colour"), self.background_edit)

        self.antialias_check = QCheckBox(tr("export.antialias"), self)
        self.antialias_check.setChecked(bool(defaults.get("antialias", True)))
        form.addRow("", self.antialias_check)

        self.bounds_combo = QComboBox(self)
        self.bounds_combo.addItem(tr("export.bounds_drawing"), "drawing")
        self.bounds_combo.addItem(tr("export.bounds_view"), "view")
        self.bounds_combo.addItem(tr("export.bounds_selection"), "selection")
        self.bounds_combo.addItem(tr("export.bounds_custom"), "custom")
        form.addRow(tr("export.bounds"), self.bounds_combo)

        self.custom_spins: list[QDoubleSpinBox] = []
        for label, value in (("export.x0", 0.0), ("export.y0", 0.0),
                             ("export.x1", 100.0), ("export.y1", 100.0)):
            spin = QDoubleSpinBox(self)
            spin.setRange(-1e7, 1e7)
            spin.setDecimals(3)
            spin.setValue(value)
            self.custom_spins.append(spin)
            form.addRow(tr(label), spin)

        self.margin_spin = QDoubleSpinBox(self)
        self.margin_spin.setRange(0.0, 1000.0)
        self.margin_spin.setDecimals(2)
        self.margin_spin.setValue(float(defaults.get("margin", 0.0)))
        form.addRow(tr("export.margin"), self.margin_spin)

        # EXP-02: independent content switches.
        root.addWidget(QLabel(tr("export.content"), self))
        content = QGridLayout()
        root.addLayout(content)
        self.content_checks: dict[str, QCheckBox] = {}
        for position, (key, default) in enumerate(CONTENT_SWITCHES):
            check = QCheckBox(tr(f"export.content.{key}"), self)
            check.setChecked(bool(defaults.get(f"include_{key}", default)))
            self.content_checks[key] = check
            content.addWidget(check, position // 2, position % 2)

        self.note = QLabel("", self)
        self.note.setWordWrap(True)
        self.note.setProperty("hint", True)
        root.addWidget(self.note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self.format_combo.currentIndexChanged.connect(self._format_changed)
        self.bounds_combo.currentIndexChanged.connect(self._format_changed)
        self._background_changed()
        self._format_changed()

    def _apply_preset(self, *_args) -> None:
        name = self.preset_combo.currentData()
        if not name or name == "custom":
            return
        preset = export_preset_options(name)
        self.dpi_spin.setValue(int(preset["dpi"]))
        self.margin_spin.setValue(float(preset["margin_mm"]))
        self.background_combo.setCurrentIndex(
            self.background_combo.findData(
                "transparent" if preset.get("transparent") else "white"
            )
        )

    def _background_changed(self, *_args) -> None:
        mode = self.background_combo.currentData()
        self.background_edit.setEnabled(mode == "custom")

    def _format_changed(self, *_args) -> None:
        fmt = self.format_combo.currentData()
        vector = fmt in ("svg", "pdf")
        data_only = fmt in ("csv", "dxf")
        self.dpi_spin.setEnabled(not vector and fmt != "csv")
        self.quality_spin.setEnabled(fmt == "jpg")
        self.antialias_check.setEnabled(not data_only)
        self.bounds_combo.setEnabled(not data_only)
        self.margin_spin.setEnabled(not data_only)
        custom_enabled = self.bounds_combo.currentData() == "custom"
        for spin in getattr(self, "custom_spins", []):
            spin.setEnabled(custom_enabled)
        if data_only:
            self.note.setText(self.tr("export.note_data"))
        elif vector:
            self.note.setText(self.tr("export.note_vector"))
        else:
            self.note.setText(self.tr("export.note_raster"))

    def _browse(self) -> None:
        fmt = self.format_combo.currentData()
        file_filter, extension = FORMAT_FILTERS[fmt]
        path, _selected = QFileDialog.getSaveFileName(
            self, self.tr("dialog.export"), self.path_edit.text(), file_filter
        )
        if path:
            if not os.path.splitext(path)[1]:
                path += extension
            self.path_edit.setText(path)

    def options(self) -> dict:
        background_mode = self.background_combo.currentData()
        transparent = background_mode == "transparent"
        background = (
            self.background_edit.text().strip() or "#FFFFFF"
            if background_mode == "custom"
            else "#FFFFFF"
        )
        values = {
            "format": self.format_combo.currentData(),
            "path": self.path_edit.text().strip(),
            "dpi": self.dpi_spin.value(),
            "jpeg_quality": self.quality_spin.value(),
            "transparent": transparent,
            "background": background,
            "antialias": self.antialias_check.isChecked(),
            "bounds": self.bounds_combo.currentData(),
            "margin": self.margin_spin.value(),
            "custom_bounds": (
                self.custom_spins[0].value(),
                self.custom_spins[1].value(),
                self.custom_spins[2].value(),
                self.custom_spins[3].value(),
            ),
        }
        for key, check in self.content_checks.items():
            values[f"include_{key}"] = check.isChecked()
        return values

    def accept(self) -> None:  # noqa: D401 - Qt override
        fmt = self.format_combo.currentData()
        extension = FORMAT_FILTERS[fmt][1]
        path = self.path_edit.text().strip()
        if not path:
            path = os.path.join(os.path.expanduser("~"), "meshsketch_export" + extension)
        if not os.path.splitext(path)[1]:
            path += extension
        self.path_edit.setText(path)
        super().accept()
