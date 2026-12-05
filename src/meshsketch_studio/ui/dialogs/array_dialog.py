"""Rectangular / circular array dialog."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
)


class ArrayDialog(QDialog):
    def __init__(self, tr, parent=None) -> None:
        super().__init__(parent)
        self.tr = tr
        self.setWindowTitle(tr("dialog.array"))
        self.setModal(True)
        self.setMinimumWidth(360)

        root = QVBoxLayout(self)
        form = QFormLayout()
        root.addLayout(form)

        self.mode_combo = QComboBox(self)
        self.mode_combo.addItem(tr("array.rectangular"), "rect")
        self.mode_combo.addItem(tr("array.circular"), "polar")
        form.addRow(tr("array.mode"), self.mode_combo)

        self.rows_spin = QSpinBox(self)
        self.rows_spin.setRange(1, 200)
        self.rows_spin.setValue(2)
        form.addRow(tr("array.rows"), self.rows_spin)

        self.cols_spin = QSpinBox(self)
        self.cols_spin.setRange(1, 200)
        self.cols_spin.setValue(2)
        form.addRow(tr("array.cols"), self.cols_spin)

        self.dx_spin = QDoubleSpinBox(self)
        self.dx_spin.setRange(-100000, 100000)
        self.dx_spin.setDecimals(3)
        self.dx_spin.setValue(50.0)
        form.addRow(tr("array.dx"), self.dx_spin)

        self.dy_spin = QDoubleSpinBox(self)
        self.dy_spin.setRange(-100000, 100000)
        self.dy_spin.setDecimals(3)
        self.dy_spin.setValue(50.0)
        form.addRow(tr("array.dy"), self.dy_spin)

        self.count_spin = QSpinBox(self)
        self.count_spin.setRange(2, 200)
        self.count_spin.setValue(6)
        form.addRow(tr("array.count"), self.count_spin)

        self.radius_spin = QDoubleSpinBox(self)
        self.radius_spin.setRange(0.001, 100000)
        self.radius_spin.setDecimals(3)
        self.radius_spin.setValue(60.0)
        form.addRow(tr("array.radius"), self.radius_spin)

        self.angle_spin = QDoubleSpinBox(self)
        self.angle_spin.setRange(1.0, 360.0)
        self.angle_spin.setDecimals(1)
        self.angle_spin.setValue(360.0)
        form.addRow(tr("array.total_angle"), self.angle_spin)

        self.rotate_check = QCheckBox(tr("array.rotate_items"), self)
        self.rotate_check.setChecked(True)
        form.addRow("", self.rotate_check)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self.mode_combo.currentIndexChanged.connect(self._mode_changed)
        self._mode_changed()

    def _mode_changed(self, *_args) -> None:
        polar = self.mode_combo.currentData() == "polar"
        for widget in (self.rows_spin, self.cols_spin, self.dx_spin, self.dy_spin):
            widget.setEnabled(not polar)
        for widget in (self.count_spin, self.radius_spin, self.angle_spin, self.rotate_check):
            widget.setEnabled(polar)

    def options(self) -> dict:
        return {
            "mode": self.mode_combo.currentData(),
            "rows": self.rows_spin.value(),
            "cols": self.cols_spin.value(),
            "dx": self.dx_spin.value(),
            "dy": self.dy_spin.value(),
            "count": self.count_spin.value(),
            "radius": self.radius_spin.value(),
            "total_angle": self.angle_spin.value(),
            "rotate": self.rotate_check.isChecked(),
        }
