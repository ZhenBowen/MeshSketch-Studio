"""Dialog for creating a new mesh."""

from __future__ import annotations

from PySide6.QtCore import Qt
from ..widgets import MathDoubleSpinBox
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.mesh import GridSolution, Mesh, solve_grid


class MeshDialog(QDialog):
    def __init__(self, tr, defaults: dict | None = None, parent=None) -> None:
        super().__init__(parent)
        self.tr = tr
        defaults = defaults or {}
        self.setWindowTitle(tr("dialog.mesh.title"))
        self.setModal(True)
        self.setMinimumWidth(430)

        root = QVBoxLayout(self)
        root.setSpacing(8)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel(tr("dialog.mesh.name"), self))
        self.name_edit = QLineEdit(str(defaults.get("name", "Mesh")), self)
        name_row.addWidget(self.name_edit, 1)
        root.addLayout(name_row)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel(tr("property.mode"), self))
        self.mode_combo = QComboBox(self)
        self.mode_combo.addItem(tr("property.mode_square"), "square")
        self.mode_combo.addItem(tr("property.mode_rect"), "rect")
        self.mode_combo.setCurrentIndex(0 if defaults.get("mode", "square") == "square" else 1)
        mode_row.addWidget(self.mode_combo, 1)
        root.addLayout(mode_row)

        strategy_row = QHBoxLayout()
        strategy_row.addWidget(QLabel(tr("dialog.mesh.strategy"), self))
        self.strategy_combo = QComboBox(self)
        self.strategy_combo.addItem(tr("dialog.mesh.strategy_count"), "count")
        self.strategy_combo.addItem(tr("dialog.mesh.strategy_plate"), "plate")
        strategy_row.addWidget(self.strategy_combo, 1)
        root.addLayout(strategy_row)

        self.stack = QStackedWidget(self)
        root.addWidget(self.stack)

        count_page = QWidget(self.stack)
        count_form = QFormLayout(count_page)
        self.nx_spin = QSpinBox(count_page)
        self.nx_spin.setRange(1, 2000)
        self.nx_spin.setValue(int(defaults.get("nx", 20)))
        count_form.addRow(tr("property.nx"), self.nx_spin)
        self.ny_spin = QSpinBox(count_page)
        self.ny_spin.setRange(1, 2000)
        self.ny_spin.setValue(int(defaults.get("ny", 15)))
        count_form.addRow(tr("property.ny"), self.ny_spin)
        self.cell_spin = MathDoubleSpinBox(count_page)
        self.cell_spin.setRange(0.001, 100000)
        self.cell_spin.setDecimals(3)
        self.cell_spin.setValue(float(defaults.get("cell", 20.0)))
        count_form.addRow(tr("dialog.mesh.cell"), self.cell_spin)
        self.stack.addWidget(count_page)

        plate_page = QWidget(self.stack)
        plate_form = QFormLayout(plate_page)
        self.width_spin = MathDoubleSpinBox(plate_page)
        self.width_spin.setRange(0.001, 1e7)
        self.width_spin.setDecimals(3)
        self.width_spin.setValue(float(defaults.get("width", 400.0)))
        plate_form.addRow(tr("dialog.mesh.width"), self.width_spin)
        self.height_spin = MathDoubleSpinBox(plate_page)
        self.height_spin.setRange(0.001, 1e7)
        self.height_spin.setDecimals(3)
        self.height_spin.setValue(float(defaults.get("height", 300.0)))
        plate_form.addRow(tr("dialog.mesh.height"), self.height_spin)
        self.plate_cell_spin = MathDoubleSpinBox(plate_page)
        self.plate_cell_spin.setRange(0.001, 1e6)
        self.plate_cell_spin.setDecimals(3)
        self.plate_cell_spin.setValue(float(defaults.get("cell", 20.0)))
        plate_form.addRow(tr("dialog.mesh.cell"), self.plate_cell_spin)
        self.stack.addWidget(plate_page)

        self.summary = QLabel("", self)
        self.summary.setWordWrap(True)
        self.summary.setProperty("hint", True)
        root.addWidget(self.summary)
        self.warning = QLabel("", self)
        self.warning.setWordWrap(True)
        self.warning.setStyleSheet("color: #B45309;")
        root.addWidget(self.warning)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self.strategy_combo.currentIndexChanged.connect(self.stack.setCurrentIndex)
        for signal in (
            self.nx_spin.valueChanged,
            self.ny_spin.valueChanged,
            self.cell_spin.valueChanged,
            self.width_spin.valueChanged,
            self.height_spin.valueChanged,
            self.plate_cell_spin.valueChanged,
            self.mode_combo.currentIndexChanged,
        ):
            signal.connect(self._update_summary)
        self._update_summary()

    # ------------------------------------------------------------------
    @property
    def mode(self) -> str:
        return self.mode_combo.currentData()

    @property
    def strategy(self) -> str:
        return self.strategy_combo.currentData()

    def solution(self) -> GridSolution | None:
        if self.strategy != "plate":
            return None
        return solve_grid(self.width_spin.value(), self.height_spin.value(), self.plate_cell_spin.value(), self.mode)

    def _update_summary(self, *_args) -> None:
        square = self.mode == "square"
        self.cell_spin.setToolTip("dx = dy" if square else "dx")
        self.plate_cell_spin.setToolTip("dx = dy" if square else "dx / dy")
        if self.strategy == "count":
            nx, ny = self.nx_spin.value(), self.ny_spin.value()
            cell = self.cell_spin.value()
            dy = cell if square else cell
            width = nx * cell
            height = ny * dy
            self.summary.setText(
                self.tr("dialog.mesh.valid", nx=nx, ny=ny, w=width, h=height)
            )
            self.warning.setText("")
            return
        solution = self.solution()
        if solution is None:
            self.summary.setText("")
            return
        self.summary.setText(
            self.tr(
                "dialog.mesh.valid",
                nx=solution.nx,
                ny=solution.ny,
                w=solution.plate_w,
                h=solution.plate_h,
            )
        )
        self.warning.setText(
            self.tr("dialog.mesh.warn", h=solution.plate_h) if solution.conflict else ""
        )

    def create_mesh(self, layer_id: str = "") -> Mesh:
        name = self.name_edit.text().strip() or "Mesh"
        if self.strategy == "plate":
            solution = self.solution()
            if solution is None:
                raise ValueError("invalid grid")
            mesh = Mesh(
                name=name,
                nx=solution.nx,
                ny=solution.ny,
                dx=solution.dx,
                dy=solution.dy if self.mode == "rect" else solution.dx,
                mode=self.mode,
                layer_id=layer_id,
            )
        else:
            mesh = Mesh(
                name=name,
                nx=self.nx_spin.value(),
                ny=self.ny_spin.value(),
                dx=self.cell_spin.value(),
                dy=self.cell_spin.value(),
                mode=self.mode,
                layer_id=layer_id,
            )
        return mesh

    def accept(self) -> None:  # noqa: D401 - Qt override
        if self.strategy == "count":
            valid = self.nx_spin.value() >= 1 and self.ny_spin.value() >= 1 and self.cell_spin.value() > 0
        else:
            valid = (
                self.width_spin.value() > 0
                and self.height_spin.value() > 0
                and self.plate_cell_spin.value() > 0
            )
        if valid and self.strategy == "plate":
            valid = self.solution() is not None
        if not valid:
            self.warning.setText(self.tr("dialog.mesh.error"))
            return
        super().accept()
