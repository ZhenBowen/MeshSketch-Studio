"""Preferences dialog (JSON-backed settings; no operating-system registry)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


class SettingsDialog(QDialog):
    def __init__(self, tr, current: dict, parent=None) -> None:
        super().__init__(parent)
        self.tr = tr
        self.setWindowTitle(tr("action.settings"))
        self.setModal(True)
        self.setMinimumWidth(480)

        root = QVBoxLayout(self)
        tabs = QTabWidget(self)
        root.addWidget(tabs)

        general = QWidget(self)
        general_form = QFormLayout(general)
        self.language_combo = QComboBox(general)
        self.language_combo.addItem("中文", "zh")
        self.language_combo.addItem("English", "en")
        self.language_combo.setCurrentIndex(0 if current.get("language", "zh") == "zh" else 1)
        general_form.addRow(tr("action.language"), self.language_combo)

        self.font_combo = QComboBox(general)
        self.font_combo.setEditable(True)
        for family in ("Microsoft YaHei UI", "Segoe UI", "SimHei", "Arial", "Consolas"):
            self.font_combo.addItem(family)
        self.font_combo.setCurrentText(str(current.get("font", "Microsoft YaHei UI")))
        general_form.addRow("UI font", self.font_combo)

        self.font_size = QSpinBox(general)
        self.font_size.setRange(7, 18)
        self.font_size.setValue(int(current.get("font_size", 9)))
        general_form.addRow("Font size", self.font_size)

        self.confirm_delete = QCheckBox(general)
        self.confirm_delete.setChecked(bool(current.get("confirm_delete", True)))
        general_form.addRow("", self.confirm_delete)
        tabs.addTab(general, "General")

        canvas = QWidget(self)
        canvas_form = QFormLayout(canvas)
        self.grid_step = QDoubleSpinBox(canvas)
        self.grid_step.setRange(0.1, 1000)
        self.grid_step.setDecimals(2)
        self.grid_step.setValue(float(current.get("grid_step", 10.0)))
        canvas_form.addRow("Grid step (mm)", self.grid_step)
        self.show_grid = QCheckBox(canvas)
        self.show_grid.setChecked(bool(current.get("show_grid", True)))
        canvas_form.addRow("", self.show_grid)
        self.snap_enabled = QCheckBox(canvas)
        self.snap_enabled.setChecked(bool(current.get("snap_enabled", True)))
        canvas_form.addRow(tr("action.snap_toggle"), self.snap_enabled)
        self.snap_threshold = QDoubleSpinBox(canvas)
        self.snap_threshold.setRange(1, 40)
        self.snap_threshold.setDecimals(1)
        self.snap_threshold.setValue(float(current.get("snap_threshold", 8.0)))
        canvas_form.addRow("Snap threshold (px)", self.snap_threshold)
        self.snap_angle = QDoubleSpinBox(canvas)
        self.snap_angle.setRange(1, 90)
        self.snap_angle.setDecimals(1)
        self.snap_angle.setValue(float(current.get("snap_angle", 15.0)))
        canvas_form.addRow("Angle snap (°)", self.snap_angle)
        tabs.addTab(canvas, "Canvas")

        behavior = QWidget(self)
        behavior_form = QFormLayout(behavior)
        self.undo_capacity = QSpinBox(behavior)
        self.undo_capacity.setRange(10, 1000)
        self.undo_capacity.setValue(int(current.get("undo_capacity", 100)))
        behavior_form.addRow("Undo steps", self.undo_capacity)
        self.autosave_minutes = QSpinBox(behavior)
        self.autosave_minutes.setRange(0, 120)
        self.autosave_minutes.setValue(int(current.get("autosave_minutes", 5)))
        behavior_form.addRow("Autosave interval (min)", self.autosave_minutes)
        self.autosave_backups = QSpinBox(behavior)
        self.autosave_backups.setRange(1, 50)
        self.autosave_backups.setValue(int(current.get("autosave_backups", 5)))
        behavior_form.addRow("Autosave backups", self.autosave_backups)
        tabs.addTab(behavior, "Files")

        export = QWidget(self)
        export_form = QFormLayout(export)
        self.dpi = QSpinBox(export)
        self.dpi.setRange(36, 2400)
        self.dpi.setValue(int(current.get("dpi", 300)))
        export_form.addRow("Default DPI", self.dpi)
        self.transparent = QCheckBox(export)
        self.transparent.setChecked(bool(current.get("transparent", False)))
        export_form.addRow("", self.transparent)
        tabs.addTab(export, "Export")

        hint = QLabel("Settings are stored as JSON in the application data folder (never the Windows registry).", self)
        hint.setWordWrap(True)
        hint.setProperty("hint", True)
        root.addWidget(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def values(self) -> dict:
        return {
            "language": self.language_combo.currentData(),
            "font": self.font_combo.currentText().strip(),
            "font_size": self.font_size.value(),
            "confirm_delete": self.confirm_delete.isChecked(),
            "grid_step": self.grid_step.value(),
            "show_grid": self.show_grid.isChecked(),
            "snap_enabled": self.snap_enabled.isChecked(),
            "snap_threshold": self.snap_threshold.value(),
            "snap_angle": self.snap_angle.value(),
            "undo_capacity": self.undo_capacity.value(),
            "autosave_minutes": self.autosave_minutes.value(),
            "autosave_backups": self.autosave_backups.value(),
            "dpi": self.dpi.value(),
            "transparent": self.transparent.isChecked(),
        }
