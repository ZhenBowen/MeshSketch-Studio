"""Searchable preferences centre.

Settings are JSON backed.  Fourteen categories mirror the requirement set and
the search box filters both category names and every visible field label.
"""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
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
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...services.settings import DEFAULT_SHORTCUTS

CATEGORY_KEYS = (
    "general",
    "appearance",
    "canvas",
    "mesh",
    "geometry",
    "selection",
    "snapping",
    "layers",
    "annotations",
    "files",
    "autosave",
    "export",
    "shortcuts",
    "advanced",
)

_FIELD_ATTRS = {
    "language": "language_combo",
    "font": "font_combo",
    "font_size": "font_size",
    "number_font": "number_font",
    "precision": "precision",
    "confirm_delete": "confirm_delete",
    "restore_workspace": "restore_workspace",
    "grid_step": "grid_step",
    "show_grid": "show_grid",
    "show_axes": "show_axes",
    "antialias": "antialias",
    "rubber_band": "rubber_band",
    "mesh_mode": "mesh_mode",
    "mesh_nx": "mesh_nx",
    "mesh_ny": "mesh_ny",
    "mesh_dx": "mesh_dx",
    "mesh_dy": "mesh_dy",
    "shape_stroke_width": "shape_stroke_width",
    "selection_color": "selection_color",
    "hover_color": "hover_color",
    "max_objects": "max_objects",
    "snap_enabled": "snap_enabled",
    "snap_threshold": "snap_threshold",
    "snap_angle": "snap_angle",
    "snap_to_objects": "snap_objects",
    "snap_to_grid": "snap_grid",
    "layer_opacity": "layer_opacity",
    "annotation_font_size": "annotation_size",
    "autosave_enabled": "autosave_enabled",
    "autosave_minutes": "autosave_minutes",
    "autosave_backups": "autosave_backups",
    "autosave_recovery": "autosave_recovery",
    "recent_limit": "recent_limit",
    "export_format": "export_format",
    "dpi": "dpi",
    "transparent": "transparent",
    "margin": "margin",
    "render_detail": "render_detail",
    "diagnostics": "diagnostics",
}


class SettingsDialog(QDialog):
    def __init__(self, tr, current: dict, parent=None, defaults: dict | None = None) -> None:
        super().__init__(parent)
        self.tr = tr
        self.setWindowTitle(tr("action.settings"))
        self.setModal(True)
        self.resize(720, 520)

        root = QVBoxLayout(self)
        self.search = QLineEdit(self)
        self.search.setPlaceholderText(tr("settings.search"))
        self.search.setClearButtonEnabled(True)
        root.addWidget(self.search)

        row = QWidget(self)
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        self.category_list = QListWidget(row)
        self.category_list.setFixedWidth(170)
        self.stack = QStackedWidget(row)
        row_layout.addWidget(self.category_list)
        row_layout.addWidget(self.stack, 1)
        root.addWidget(row, 1)

        self.pages: list[tuple[str, QWidget]] = []
        self._build_pages(current)
        for index, (title, page) in enumerate(self.pages):
            QListWidgetItem(title, self.category_list)
            self.stack.addWidget(page)
        self.category_list.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.category_list.setCurrentRow(0)
        self.search.textChanged.connect(self._filter)
        self._page_snapshots = [self._snapshot(page) for _title, page in self.pages]
        self._default_snapshots: list[list[object]] | None = None
        if defaults is not None:
            # Probe dialog carries the factory values; only the plain values are
            # reused, paired positionally with this dialog's identical widgets.
            probe = SettingsDialog(tr, defaults, None, None)
            self._default_snapshots = [
                [value for _widget, value in snapshot] for snapshot in probe._page_snapshots
            ]
            probe.deleteLater()

        hint = QLabel(tr("settings.storage_hint"), self)
        hint.setWordWrap(True)
        hint.setProperty("hint", True)
        root.addWidget(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self
        )
        reset_page = QPushButton(tr("settings.reset_page"), self)
        reset_page.clicked.connect(self._reset_current_page)
        buttons.addButton(reset_page, QDialogButtonBox.ButtonRole.ResetRole)
        import_button = QPushButton(tr("settings.import"), self)
        import_button.clicked.connect(self._import_settings)
        buttons.addButton(import_button, QDialogButtonBox.ButtonRole.ActionRole)
        export_button = QPushButton(tr("settings.export"), self)
        export_button.clicked.connect(self._export_settings)
        buttons.addButton(export_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    # ------------------------------------------------------------------
    # Page construction helpers
    # ------------------------------------------------------------------
    def _apply_values(self, data: dict) -> int:
        """Apply JSON settings onto the widgets.  Returns the number of fields set."""
        applied = 0
        for key, attr in _FIELD_ATTRS.items():
            if key not in data:
                continue
            widget = getattr(self, attr, None)
            if widget is None:
                continue
            value = data[key]
            if isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
            elif isinstance(widget, QComboBox):
                widget.setCurrentIndex(max(0, widget.findData(str(value))))
            elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
                widget.setValue(float(value))
            elif isinstance(widget, QLineEdit):
                widget.setText(str(value))
            applied += 1
        return applied

    def _export_settings(self) -> None:
        path, _selected = QFileDialog.getSaveFileName(
            self, self.tr("settings.export"), "meshsketch-settings.json", "JSON (*.json)"
        )
        if not path:
            return
        try:
            Path(path).write_text(
                json.dumps(self.values(), ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, self.tr("settings.import_export"), str(exc))

    def _import_settings(self) -> None:
        path, _selected = QFileDialog.getOpenFileName(
            self, self.tr("settings.import"), "", "JSON (*.json)"
        )
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("settings file must contain a JSON object")
            self._apply_values(data)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, self.tr("settings.import_export"), str(exc))

    def _snapshot(self, page: QWidget) -> list[tuple[QWidget, object]]:
        snapshot: list[tuple[QWidget, object]] = []
        for widget in page.findChildren(QWidget):
            if isinstance(widget, QCheckBox):
                snapshot.append((widget, widget.isChecked()))
            elif isinstance(widget, QComboBox):
                snapshot.append((widget, widget.currentIndex()))
            elif isinstance(widget, QDoubleSpinBox):
                snapshot.append((widget, widget.value()))
            elif isinstance(widget, QSpinBox):
                snapshot.append((widget, widget.value()))
            elif isinstance(widget, QLineEdit):
                snapshot.append((widget, widget.text()))
            elif isinstance(widget, QPlainTextEdit):
                snapshot.append((widget, widget.toPlainText()))
        return snapshot

    def _reset_current_page(self) -> None:
        index = self.stack.currentIndex()
        if not (0 <= index < len(self._page_snapshots)):
            return
        snapshot = self._page_snapshots[index]
        if self._default_snapshots is not None and index < len(self._default_snapshots):
            values = self._default_snapshots[index]
            snapshot = [
                (widget, values[position] if position < len(values) else value)
                for position, (widget, value) in enumerate(snapshot)
            ]
        for widget, value in snapshot:
            if isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
            elif isinstance(widget, QComboBox):
                widget.setCurrentIndex(int(value))
            elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
                widget.setValue(value)
            elif isinstance(widget, QLineEdit):
                widget.setText(str(value))
            elif isinstance(widget, QPlainTextEdit):
                widget.setPlainText(str(value))

    def _page(self, label: str = "") -> tuple[QWidget, QFormLayout]:
        page = QWidget(self)
        outer = QVBoxLayout(page)
        outer.setContentsMargins(6, 6, 6, 6)
        if label:
            note = QLabel(label, page)
            note.setWordWrap(True)
            note.setProperty("hint", True)
            outer.addWidget(note)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        outer.addLayout(form)
        outer.addStretch(1)
        return page, form

    def _spin(self, parent, minimum: int, maximum: int, value: int) -> QSpinBox:
        spin = QSpinBox(parent)
        spin.setRange(minimum, maximum)
        spin.setValue(int(value))
        return spin

    def _dspin(self, parent, minimum: float, maximum: float, decimals: int, value: float) -> QDoubleSpinBox:
        spin = QDoubleSpinBox(parent)
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setValue(float(value))
        return spin

    def _line(self, parent, value: object) -> QLineEdit:
        edit = QLineEdit(parent)
        edit.setText(str(value))
        return edit

    def _check(self, parent, checked: bool) -> QCheckBox:
        box = QCheckBox(parent)
        box.setChecked(bool(checked))
        return box

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------
    def _build_pages(self, current: dict) -> None:
        tr = self.tr

        # 1. General
        page, form = self._page()
        self.language_combo = QComboBox(page)
        self.language_combo.addItem("中文", "zh")
        self.language_combo.addItem("English", "en")
        self.language_combo.setCurrentIndex(0 if current.get("language", "zh") == "zh" else 1)
        form.addRow(tr("action.language"), self.language_combo)
        self.confirm_delete = self._check(page, current.get("confirm_delete", True))
        form.addRow(tr("settings.confirm_delete"), self.confirm_delete)
        self.restore_workspace = self._check(page, current.get("restore_workspace", True))
        form.addRow(tr("settings.restore_workspace"), self.restore_workspace)
        self.pages.append((tr("settings.category.general"), page))

        # 2. Appearance
        page, form = self._page()
        self.font_combo = QComboBox(page)
        self.font_combo.setEditable(True)
        for family in ("Microsoft YaHei UI", "Segoe UI", "SimHei", "Arial", "Consolas"):
            self.font_combo.addItem(family)
        self.font_combo.setCurrentText(str(current.get("font", "Microsoft YaHei UI")))
        form.addRow(tr("settings.ui_font"), self.font_combo)
        self.font_size = self._spin(page, 7, 18, current.get("font_size", 9))
        form.addRow(tr("settings.font_size"), self.font_size)
        self.number_font = self._line(page, current.get("number_font", "Consolas"))
        form.addRow(tr("settings.number_font"), self.number_font)
        self.precision = self._spin(page, 0, 6, current.get("precision", 3))
        form.addRow(tr("settings.precision"), self.precision)
        self.pages.append((tr("settings.category.appearance"), page))

        # 3. Canvas
        page, form = self._page()
        self.grid_step = self._dspin(page, 0.1, 1000.0, 2, current.get("grid_step", 10.0))
        form.addRow(tr("settings.grid_step"), self.grid_step)
        self.show_grid = self._check(page, current.get("show_grid", True))
        form.addRow(tr("settings.show_grid"), self.show_grid)
        self.show_axes = self._check(page, current.get("show_axes", True))
        form.addRow(tr("settings.show_axes"), self.show_axes)
        self.antialias = self._check(page, current.get("antialias", True))
        form.addRow(tr("settings.antialias"), self.antialias)
        self.rubber_band = self._check(page, current.get("rubber_band", True))
        form.addRow(tr("settings.rubber_band"), self.rubber_band)
        self.pages.append((tr("settings.category.canvas"), page))

        # 4. Mesh
        page, form = self._page()
        self.mesh_mode = QComboBox(page)
        self.mesh_mode.addItem(tr("property.mode_square"), "square")
        self.mesh_mode.addItem(tr("property.mode_rect"), "rect")
        self.mesh_mode.setCurrentIndex(0 if current.get("mesh_mode", "square") == "square" else 1)
        form.addRow(tr("property.mode"), self.mesh_mode)
        self.mesh_nx = self._spin(page, 1, 1000, current.get("mesh_nx", 20))
        form.addRow(tr("property.nx"), self.mesh_nx)
        self.mesh_ny = self._spin(page, 1, 1000, current.get("mesh_ny", 15))
        form.addRow(tr("property.ny"), self.mesh_ny)
        self.mesh_dx = self._dspin(page, 0.1, 10000.0, 3, current.get("mesh_dx", 20.0))
        form.addRow(tr("property.dx"), self.mesh_dx)
        self.mesh_dy = self._dspin(page, 0.1, 10000.0, 3, current.get("mesh_dy", 20.0))
        form.addRow(tr("property.dy"), self.mesh_dy)
        self.pages.append((tr("settings.category.mesh"), page))

        # 5. Geometry (style defaults are managed by the style brush; show guidance)
        page, form = self._page(tr("settings.geometry_note"))
        self.shape_stroke_width = self._dspin(page, 0.01, 10.0, 3, current.get("shape_stroke_width", 0.35))
        form.addRow(tr("property.stroke_width"), self.shape_stroke_width)
        self.pages.append((tr("settings.category.geometry"), page))

        # 6. Selection
        page, form = self._page()
        self.selection_color = self._line(page, current.get("selection_color", "#2F80ED"))
        form.addRow(tr("settings.selection_color"), self.selection_color)
        self.hover_color = self._line(page, current.get("hover_color", "#F2994A"))
        form.addRow(tr("settings.hover_color"), self.hover_color)
        self.max_objects = self._spin(page, 100, 1000000, current.get("max_objects", 20000))
        form.addRow(tr("settings.max_objects"), self.max_objects)
        self.pages.append((tr("settings.category.selection"), page))

        # 7. Snapping
        page, form = self._page()
        self.snap_enabled = self._check(page, current.get("snap_enabled", True))
        form.addRow(tr("action.snap_toggle"), self.snap_enabled)
        self.snap_threshold = self._dspin(page, 1.0, 40.0, 1, current.get("snap_threshold", 8.0))
        form.addRow(tr("settings.snap_threshold"), self.snap_threshold)
        self.snap_angle = self._dspin(page, 1.0, 90.0, 1, current.get("snap_angle", 15.0))
        form.addRow(tr("settings.snap_angle"), self.snap_angle)
        self.snap_objects = self._check(page, current.get("snap_to_objects", True))
        form.addRow(tr("settings.snap_objects"), self.snap_objects)
        self.snap_grid = self._check(page, current.get("snap_to_grid", False))
        form.addRow(tr("settings.snap_grid"), self.snap_grid)
        self.pages.append((tr("settings.category.snapping"), page))

        # 8. Layers
        page, form = self._page(tr("settings.layers_note"))
        self.layer_opacity = self._dspin(page, 0.05, 1.0, 2, current.get("layer_opacity", 1.0))
        form.addRow(tr("settings.layer_opacity"), self.layer_opacity)
        self.pages.append((tr("settings.category.layers"), page))

        # 9. Annotations
        page, form = self._page(tr("settings.annotations_note"))
        self.annotation_size = self._dspin(page, 2.0, 200.0, 1, current.get("annotation_font_size", 11.0))
        form.addRow(tr("settings.annotation_font_size"), self.annotation_size)
        self.pages.append((tr("settings.category.annotations"), page))

        # 10. Files
        page, form = self._page()
        self.autosave_enabled = self._check(page, current.get("autosave_enabled", True))
        form.addRow(tr("settings.autosave_enabled"), self.autosave_enabled)
        self.recent_limit = self._spin(page, 1, 50, current.get("recent_limit", 10))
        form.addRow(tr("settings.recent_limit"), self.recent_limit)
        self.pages.append((tr("settings.category.files"), page))

        # 11. Autosave
        page, form = self._page()
        self.autosave_minutes = self._spin(page, 0, 120, current.get("autosave_minutes", 5))
        form.addRow(tr("settings.autosave_minutes"), self.autosave_minutes)
        self.autosave_backups = self._spin(page, 1, 50, current.get("autosave_backups", 5))
        form.addRow(tr("settings.autosave_backups"), self.autosave_backups)
        self.autosave_recovery = self._check(page, current.get("autosave_recovery", True))
        form.addRow(tr("settings.autosave_recovery"), self.autosave_recovery)
        self.pages.append((tr("settings.category.autosave"), page))

        # 12. Export
        page, form = self._page()
        self.export_format = QComboBox(page)
        for fmt in ("png", "jpg", "tiff", "svg", "pdf", "csv", "dxf"):
            self.export_format.addItem(fmt.upper(), fmt)
        index = max(0, self.export_format.findData(current.get("export_format", "png")))
        self.export_format.setCurrentIndex(index)
        form.addRow(tr("settings.export_format"), self.export_format)
        self.dpi = self._spin(page, 36, 2400, current.get("dpi", 300))
        form.addRow(tr("settings.dpi"), self.dpi)
        self.transparent = self._check(page, current.get("transparent", False))
        form.addRow(tr("settings.transparent"), self.transparent)
        self.margin = self._dspin(page, 0.0, 100.0, 2, current.get("margin", 0.0))
        form.addRow(tr("settings.margin"), self.margin)
        self.pages.append((tr("settings.category.export"), page))

        # 13. Shortcuts
        page, form = self._page(tr("settings.shortcuts_note"))
        shortcuts = QPlainTextEdit(page)
        shortcuts.setReadOnly(True)
        shortcuts.setPlainText(
            "\n".join(f"{key:<18} {value}" for key, value in DEFAULT_SHORTCUTS.items())
        )
        form.addRow(shortcuts)
        self.pages.append((tr("settings.category.shortcuts"), page))

        # 14. Advanced
        page, form = self._page(tr("settings.advanced_note"))
        self.render_detail = self._dspin(page, 1.0, 20.0, 1, current.get("render_detail", 4.0))
        form.addRow(tr("settings.render_detail"), self.render_detail)
        self.diagnostics = self._check(page, current.get("diagnostics", False))
        form.addRow(tr("settings.diagnostics"), self.diagnostics)
        self.pages.append((tr("settings.category.advanced"), page))

        for _title, page in self.pages:
            if page.layout() is not None:
                page.layout().setContentsMargins(0, 0, 0, 0)

    # ------------------------------------------------------------------
    def _filter(self, text: str) -> None:
        needle = text.strip().lower()
        first_visible = -1
        for index, (title, page) in enumerate(self.pages):
            item = self.category_list.item(index)
            match = not needle or needle in title.lower()
            if not match:
                for label in page.findChildren(QLabel):
                    if needle in label.text().lower():
                        match = True
                        break
            if not match:
                for widget in page.findChildren(QWidget):
                    if isinstance(widget, QComboBox):
                        if needle in widget.currentText().lower():
                            match = True
                            break
                    if isinstance(widget, (QCheckBox, QLabel, QLineEdit)):
                        if needle in widget.text().lower():
                            match = True
                            break
                    elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
                        if needle in widget.text().lower():
                            match = True
                            break
            item.setHidden(not match)
            if match and first_visible < 0:
                first_visible = index
        if first_visible >= 0:
            self.category_list.setCurrentRow(first_visible)

    # ------------------------------------------------------------------
    def values(self) -> dict:
        return {
            "language": self.language_combo.currentData(),
            "font": self.font_combo.currentText().strip(),
            "font_size": self.font_size.value(),
            "number_font": self.number_font.text().strip() or "Consolas",
            "precision": self.precision.value(),
            "confirm_delete": self.confirm_delete.isChecked(),
            "restore_workspace": self.restore_workspace.isChecked(),
            "grid_step": self.grid_step.value(),
            "show_grid": self.show_grid.isChecked(),
            "show_axes": self.show_axes.isChecked(),
            "antialias": self.antialias.isChecked(),
            "rubber_band": self.rubber_band.isChecked(),
            "mesh_mode": self.mesh_mode.currentData(),
            "mesh_nx": self.mesh_nx.value(),
            "mesh_ny": self.mesh_ny.value(),
            "mesh_dx": self.mesh_dx.value(),
            "mesh_dy": self.mesh_dy.value(),
            "shape_stroke_width": self.shape_stroke_width.value(),
            "selection_color": self.selection_color.text().strip() or "#2F80ED",
            "hover_color": self.hover_color.text().strip() or "#F2994A",
            "max_objects": self.max_objects.value(),
            "snap_enabled": self.snap_enabled.isChecked(),
            "snap_threshold": self.snap_threshold.value(),
            "snap_angle": self.snap_angle.value(),
            "snap_to_objects": self.snap_objects.isChecked(),
            "snap_to_grid": self.snap_grid.isChecked(),
            "layer_opacity": self.layer_opacity.value(),
            "annotation_font_size": self.annotation_size.value(),
            "autosave_enabled": self.autosave_enabled.isChecked(),
            "autosave_minutes": self.autosave_minutes.value(),
            "autosave_backups": self.autosave_backups.value(),
            "autosave_recovery": self.autosave_recovery.isChecked(),
            "recent_limit": self.recent_limit.value(),
            "export_format": self.export_format.currentData(),
            "dpi": self.dpi.value(),
            "transparent": self.transparent.isChecked(),
            "margin": self.margin.value(),
            "render_detail": self.render_detail.value(),
            "diagnostics": self.diagnostics.isChecked(),
        }
