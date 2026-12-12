"""Export options dialog."""

from __future__ import annotations

import os
from typing import Callable

from ...services.export import export_preset_options
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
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

KNOWN_EXTENSIONS = {extension for _filter, extension in FORMAT_FILTERS.values()} | {".jpeg", ".tiff"}

# EXP-02 content switches: (key, default)
CONTENT_SWITCHES = (
    ("meshes", True),
    ("nodes", True),
    ("shapes", True),
    ("numbering", True),
    ("markers", True),
    # Highlights are part of the drawing, so they are exported unless the
    # user says otherwise.
    ("highlights", True),
    ("annotations", True),
)

PREVIEW_WIDTH = 360
PREVIEW_HEIGHT = 240


def default_export_path(extension: str) -> str:
    """The file proposed when the user has not picked one: on the Desktop.

    Falls back to the home directory when the Desktop cannot be located (a
    stripped-down Windows profile, a session without a shell).
    """
    from PySide6.QtCore import QStandardPaths

    desktop = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DesktopLocation
    )
    if not desktop or not os.path.isdir(desktop):
        desktop = os.path.expanduser("~")
    return os.path.normpath(os.path.join(desktop, "meshsketch_export" + extension))


def with_format_extension(path: str, extension: str) -> str:
    """Give *path* the extension of the selected format.

    A path without an extension gets one; a path that ends in one of the
    known export extensions is switched over.  Any other extension is the
    user's own choice and is left alone.
    """
    stem, current = os.path.splitext(path)
    if not current or current.lower() in KNOWN_EXTENSIONS:
        return stem + extension
    return path


class ExportDialog(QDialog):
    def __init__(self, tr, defaults: dict | None = None, parent=None,
                 preview: Callable[[dict], QPixmap | None] | None = None) -> None:
        super().__init__(parent)
        self.tr = tr
        defaults = defaults or {}
        self._preview_source = preview
        # The proposed file name.  Until the user types or browses, the field
        # follows it and only swaps the last extension for the format's, so a
        # project called "fig.v2.msketch" exports as "fig.v2.png".
        self._default_path = str(defaults.get("path", "")).strip()
        self._path_edited = False
        self.setWindowTitle(tr("dialog.export"))
        self.setModal(True)
        self.setMinimumWidth(520 if preview is None else 520 + PREVIEW_WIDTH + 32)

        root = QVBoxLayout(self)
        columns = QHBoxLayout()
        columns.setSpacing(16)
        root.addLayout(columns)
        left = QVBoxLayout()
        columns.addLayout(left)
        right = QVBoxLayout()
        columns.addLayout(right)
        form = QFormLayout()
        left.addLayout(form)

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
        self.path_edit.textEdited.connect(self._path_edited_by_user)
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
        self.background_edit.textChanged.connect(self._refresh_preview)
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
            spin.valueChanged.connect(self._refresh_preview)
            self.custom_spins.append(spin)
            form.addRow(tr(label), spin)

        self.margin_spin = QDoubleSpinBox(self)
        self.margin_spin.setRange(0.0, 1000.0)
        self.margin_spin.setDecimals(2)
        self.margin_spin.setValue(float(defaults.get("margin", 0.0)))
        self.margin_spin.valueChanged.connect(self._refresh_preview)
        form.addRow(tr("export.margin"), self.margin_spin)

        # EXP-02: independent content switches.
        left.addWidget(QLabel(tr("export.content"), self))
        content = QGridLayout()
        left.addLayout(content)
        self.content_checks: dict[str, QCheckBox] = {}
        for position, (key, default) in enumerate(CONTENT_SWITCHES):
            check = QCheckBox(tr(f"export.content.{key}"), self)
            check.setChecked(bool(defaults.get(f"include_{key}", default)))
            check.toggled.connect(self._refresh_preview)
            self.content_checks[key] = check
            content.addWidget(check, position // 2, position % 2)

        self.note = QLabel("", self)
        self.note.setWordWrap(True)
        self.note.setProperty("hint", True)
        left.addWidget(self.note)
        left.addStretch(1)

        # What the file will contain, drawn with the current settings.
        right.addWidget(QLabel(tr("export.preview"), self))
        self.preview_label = QLabel(self)
        self.preview_label.setFixedSize(PREVIEW_WIDTH, PREVIEW_HEIGHT)
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setFrameShape(QFrame.Shape.StyledPanel)
        self.preview_label.setProperty("preview", True)
        self.preview_label.setWordWrap(True)
        right.addWidget(self.preview_label)
        right.addStretch(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self.format_combo.currentIndexChanged.connect(self._format_changed)
        self.bounds_combo.currentIndexChanged.connect(self._format_changed)
        # Show where the file will go instead of leaving the field blank.
        self.path_edit.setText(
            self._path_for_format(FORMAT_FILTERS[self.format_combo.currentData()][1])
        )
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
        self._refresh_preview()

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
        # The extension has to follow the format, or the file would hold PDF
        # bytes under a .png name.
        self.path_edit.setText(self._path_for_format(FORMAT_FILTERS[fmt][1]))
        self._refresh_preview()

    def _path_edited_by_user(self, *_args) -> None:
        """From here on the file name is the user's, not a proposal."""
        self._path_edited = True

    def _path_for_format(self, extension: str) -> str:
        """The file name for the given format."""
        if not self._path_edited:
            base = self._default_path or default_export_path(extension)
            return os.path.splitext(base)[0] + extension
        current = self.path_edit.text().strip() or default_export_path(extension)
        return with_format_extension(current, extension)

    def _refresh_preview(self, *_args) -> None:
        """Redraw the preview from the options as they stand right now."""
        label = getattr(self, "preview_label", None)
        if label is None:
            return
        fmt = self.format_combo.currentData()
        if self._preview_source is None or fmt in ("csv", "dxf"):
            label.setPixmap(QPixmap())
            label.setText(self.tr("export.preview_none" if self._preview_source is None
                                  else "export.preview_data"))
            return
        try:
            pixmap = self._preview_source(self.options())
        except Exception:  # noqa: BLE001 - a preview must never block an export
            pixmap = None
        if pixmap is None or pixmap.isNull():
            label.setPixmap(QPixmap())
            label.setText(self.tr(
                "export.preview_no_selection"
                if self.bounds_combo.currentData() == "selection"
                else "export.preview_none"
            ))
            return
        label.setText("")
        label.setPixmap(pixmap)

    def _browse(self) -> None:
        fmt = self.format_combo.currentData()
        file_filter, extension = FORMAT_FILTERS[fmt]
        path, _selected = QFileDialog.getSaveFileName(
            self, self.tr("dialog.export"), self.path_edit.text(), file_filter
        )
        if path:
            self._path_edited = True
            self.path_edit.setText(with_format_extension(path, extension))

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
        extension = FORMAT_FILTERS[self.format_combo.currentData()][1]
        self.path_edit.setText(self._path_for_format(extension))
        super().accept()
