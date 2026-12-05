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


class ExportDialog(QDialog):
    def __init__(self, tr, defaults: dict | None = None, parent=None) -> None:
        super().__init__(parent)
        self.tr = tr
        defaults = defaults or {}
        self.setWindowTitle(tr("dialog.export"))
        self.setModal(True)
        self.setMinimumWidth(460)

        root = QVBoxLayout(self)
        form = QFormLayout()
        root.addLayout(form)

        self.preset_combo = QComboBox(self)
        self.preset_combo.addItem("Custom", "custom")
        for name in ("journal", "report", "poster", "screen", "print"):
            self.preset_combo.addItem(name.title(), name)
        self.preset_combo.currentIndexChanged.connect(self._apply_preset)
        form.addRow("Preset", self.preset_combo)

        self.format_combo = QComboBox(self)
        for key in ("png", "jpg", "tiff", "svg", "pdf", "csv", "dxf"):
            self.format_combo.addItem(key.upper(), key)
        index = self.format_combo.findData(defaults.get("format", "png"))
        self.format_combo.setCurrentIndex(max(0, index))
        form.addRow("Format", self.format_combo)

        path_row = QHBoxLayout()
        self.path_edit = QLineEdit(self)
        path_row.addWidget(self.path_edit, 1)
        browse = QPushButton("…", self)
        browse.clicked.connect(self._browse)
        path_row.addWidget(browse)
        holder = QWidget(self)
        holder.setLayout(path_row)
        form.addRow("File", holder)

        self.dpi_spin = QSpinBox(self)
        self.dpi_spin.setRange(36, 2400)
        self.dpi_spin.setValue(int(defaults.get("dpi", 300)))
        form.addRow("DPI", self.dpi_spin)

        self.transparent_check = QCheckBox("Transparent background (PNG)", self)
        self.transparent_check.setChecked(bool(defaults.get("transparent", False)))
        form.addRow("", self.transparent_check)

        self.bounds_combo = QComboBox(self)
        self.bounds_combo.addItem("Drawing bounds", "drawing")
        self.bounds_combo.addItem("Current view", "view")
        self.bounds_combo.addItem("Selection", "selection")
        self.bounds_combo.addItem("Custom crop", "custom")
        form.addRow("Extent", self.bounds_combo)

        self.custom_spins: list[QDoubleSpinBox] = []
        self.custom_rows: list[int] = []
        for label, value in (("x0 (mm)", 0.0), ("y0 (mm)", 0.0), ("x1 (mm)", 100.0), ("y1 (mm)", 100.0)):
            spin = QDoubleSpinBox(self)
            spin.setRange(-1e7, 1e7)
            spin.setDecimals(3)
            spin.setValue(value)
            self.custom_spins.append(spin)
            form.addRow(label, spin)

        self.margin_spin = QDoubleSpinBox(self)
        self.margin_spin.setRange(0.0, 1000.0)
        self.margin_spin.setDecimals(2)
        self.margin_spin.setValue(float(defaults.get("margin", 0.0)))
        form.addRow("Margin (mm)", self.margin_spin)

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
        self._format_changed()

    def _apply_preset(self, *_args) -> None:
        name = self.preset_combo.currentData()
        if not name or name == "custom":
            return
        preset = export_preset_options(name)
        self.dpi_spin.setValue(int(preset["dpi"]))
        self.margin_spin.setValue(float(preset["margin_mm"]))
        self.transparent_check.setChecked(bool(preset.get("transparent", False)))

    def _format_changed(self, *_args) -> None:
        fmt = self.format_combo.currentData()
        vector = fmt in ("svg", "pdf")
        self.dpi_spin.setEnabled(not vector and fmt != "csv")
        self.transparent_check.setEnabled(fmt == "png")
        self.bounds_combo.setEnabled(fmt not in ("csv", "dxf"))
        custom_enabled = self.bounds_combo.currentData() == "custom"
        for spin in getattr(self, "custom_spins", []):
            spin.setEnabled(custom_enabled)
        self.margin_spin.setEnabled(fmt not in ("csv", "dxf"))
        if fmt in ("csv", "dxf"):
            self.note.setText("This format exports the whole drawing and ignores DPI/extent settings.")
        elif vector:
            self.note.setText("Vector export keeps geometry as true vectors (mm units).")
        else:
            self.note.setText("Pixel size = millimetres / 25.4 × DPI.")

    def _browse(self) -> None:
        fmt = self.format_combo.currentData()
        file_filter, extension = FORMAT_FILTERS[fmt]
        path, _selected = QFileDialog.getSaveFileName(self, self.tr("dialog.export"), self.path_edit.text(), file_filter)
        if path:
            if not os.path.splitext(path)[1]:
                path += extension
            self.path_edit.setText(path)

    def options(self) -> dict:
        return {
            "format": self.format_combo.currentData(),
            "path": self.path_edit.text().strip(),
            "dpi": self.dpi_spin.value(),
            "transparent": self.transparent_check.isChecked(),
            "bounds": self.bounds_combo.currentData(),
            "margin": self.margin_spin.value(),
            "custom_bounds": (
                self.custom_spins[0].value(),
                self.custom_spins[1].value(),
                self.custom_spins[2].value(),
                self.custom_spins[3].value(),
            ),
        }

    def accept(self) -> None:  # noqa: D401 - Qt override
        path = self.path_edit.text().strip()
        if not path:
            fmt = self.format_combo.currentData()
            extension = FORMAT_FILTERS[fmt][1]
            self.path_edit.setText(os.path.join(os.path.expanduser("~"), "meshsketch_export" + extension))
        fmt = self.format_combo.currentData()
        extension = FORMAT_FILTERS[fmt][1]
        path = self.path_edit.text().strip()
        if not os.path.splitext(path)[1]:
            self.path_edit.setText(path + extension)
        super().accept()
