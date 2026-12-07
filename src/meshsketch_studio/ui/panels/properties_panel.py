"""Dynamic property inspector for the current selection."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from ..widgets import MathDoubleSpinBox
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDockWidget,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...canvas.view import CanvasView
from ...core.document import Annotation, Layout, Ref
from ...core.mathutil import Vec2
from ...core.entities import Shape
from ...core.mesh import Mesh


class PropertiesPanel(QDockWidget):
    def __init__(self, view: CanvasView, tr, parent=None) -> None:
        super().__init__(tr("panel.properties"), parent)
        self.view = view
        self.tr = tr
        self._layout: Layout | None = None
        self._updating = False
        self.setObjectName("PropertiesDock")
        self.setMinimumWidth(300)
        self.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setWidget(self.scroll)
        self._content: QWidget | None = None

    # ------------------------------------------------------------------
    def refresh(self, layout: Layout | None, selection: set[Ref] | None = None) -> None:
        self._layout = layout
        selection = selection if selection is not None else self.view.selection
        self._updating = True
        if self._content is not None:
            self._content.deleteLater()
        content = QWidget(self.scroll)
        outer = QVBoxLayout(content)
        outer.setContentsMargins(8, 6, 8, 6)
        outer.setSpacing(6)

        if layout is None:
            outer.addWidget(QLabel(self.tr("panel.no_selection"), content))
        elif len(selection) != 1:
            if not selection:
                outer.addWidget(QLabel(self.tr("panel.no_selection"), content))
            else:
                label = QLabel(self.tr("panel.multiple_selection", count=len(selection)), content)
                outer.addWidget(label)
        else:
            ref = next(iter(selection))
            if ref.kind == "mesh":
                mesh = layout.mesh(ref.mesh_id)
                if mesh is not None:
                    self._build_mesh(content, outer, mesh)
            elif ref.kind == "shape":
                shape = layout.shape(ref.shape_id)
                if shape is not None:
                    self._build_shape(content, outer, shape)
            elif ref.kind == "annotation":
                annotation = layout.annotation(ref.annotation_id)
                if annotation is not None:
                    self._build_annotation(content, outer, annotation)
            else:
                outer.addWidget(QLabel(self.tr("panel.multiple_selection", count=1), content))
        outer.addStretch(1)
        self.scroll.setWidget(content)
        self._content = content
        self._updating = False

    # ------------------------------------------------------------------
    def _apply(self, label: str, mutate: Callable[[], None]) -> None:
        if self._updating:
            return
        self.view.begin_edit()
        mutate()
        self.view.commit_edit(label)
        self.view.viewport().update()

    def _regenerate(self, mesh: Mesh, nx: int, ny: int) -> None:
        """Change the grid counts, warning first when references would be lost."""
        document = self.view.document
        if document is None or (nx, ny) == (mesh.nx, mesh.ny):
            return
        lost = document.predict_topology_impact(mesh.id, nx, ny)
        total = lost["highlights"] + lost["selection_sets"]
        if total:
            answer = QMessageBox.question(
                self,
                self.tr("dialog.regenerate_title"),
                self.tr(
                    "dialog.regenerate_text",
                    highlights=lost["highlights"],
                    sets=lost["selection_sets"],
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.refresh(document, set(self.view.selection))
                return
        self._apply("Mesh regenerate", lambda: mesh.set_counts(nx, ny))
        if total:
            self.view.statusMessage.emit(self.tr("dialog.regenerate_done", count=total))

    def _line(self, parent: QWidget, form: QFormLayout, label: str, value: str, apply) -> QLineEdit:
        edit = QLineEdit(str(value), parent)
        edit.editingFinished.connect(lambda: apply(edit.text()))
        form.addRow(label, edit)
        return edit

    def _dspin(
        self,
        parent: QWidget,
        form: QFormLayout,
        label: str,
        value: float,
        minimum: float = -1e9,
        maximum: float = 1e9,
        decimals: int = 3,
        step: float = 1.0,
        apply=None,
    ) -> QDoubleSpinBox:
        spin = MathDoubleSpinBox(parent)
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setSingleStep(step)
        spin.setKeyboardTracking(False)
        spin.setValue(float(value))
        if apply is not None:
            spin.valueChanged.connect(lambda value: apply(float(value)))
        form.addRow(label, spin)
        return spin

    def _ispin(self, parent: QWidget, form: QFormLayout, label: str, value: int, minimum: int, maximum: int, apply) -> QSpinBox:
        spin = QSpinBox(parent)
        spin.setRange(minimum, maximum)
        spin.setKeyboardTracking(False)
        spin.setValue(int(value))
        spin.valueChanged.connect(lambda value: apply(int(value)))
        form.addRow(label, spin)
        return spin

    # ------------------------------------------------------------------
    def _build_mesh(self, parent: QWidget, outer: QVBoxLayout, mesh: Mesh) -> None:
        header = QLabel(f"{self.tr('panel.mesh')} · {mesh.name}", parent)
        font = header.font()
        font.setBold(True)
        header.setFont(font)
        outer.addWidget(header)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        outer.addLayout(form)

        self._line(parent, form, self.tr("property.name"), mesh.name, lambda text: self._apply("Rename", lambda: setattr(mesh, "name", text or mesh.name)))
        self._ispin(parent, form, self.tr("property.nx"), mesh.nx, 1, 1000, lambda value: self._regenerate(mesh, value, mesh.ny))
        self._ispin(parent, form, self.tr("property.ny"), mesh.ny, 1, 1000, lambda value: self._regenerate(mesh, mesh.nx, value))

        mode = QComboBox(parent)
        mode.addItem(self.tr("property.mode_square"), "square")
        mode.addItem(self.tr("property.mode_rect"), "rect")
        mode.setCurrentIndex(0 if mesh.mode == "square" else 1)

        def set_mode(_index: int) -> None:
            chosen = mode.currentData()
            if chosen != mesh.mode:
                self._apply("Mesh mode", lambda: mesh.set_mode(chosen))

        mode.currentIndexChanged.connect(set_mode)
        form.addRow(self.tr("property.mode"), mode)

        self._dspin(parent, form, self.tr("property.dx"), mesh.dx, 0.001, 100000, 4, 1.0, lambda value: self._apply("Mesh dx", lambda: mesh.set_dx(value)))
        dy_spin = self._dspin(parent, form, self.tr("property.dy"), mesh.dy, 0.001, 100000, 4, 1.0, lambda value: self._apply("Mesh dy", lambda: mesh.set_dy(value)))
        dy_spin.setEnabled(mesh.mode == "rect")

        self._dspin(parent, form, self.tr("property.origin_x"), mesh.origin.x, -1e9, 1e9, 3, 1.0, lambda value: self._apply("Mesh origin", lambda: mesh.set_origin(Vec2(value, mesh.origin.y), preserve="origin")))
        self._dspin(parent, form, self.tr("property.origin_y"), mesh.origin.y, -1e9, 1e9, 3, 1.0, lambda value: self._apply("Mesh origin", lambda: mesh.set_origin(Vec2(mesh.origin.x, value), preserve="origin")))
        self._dspin(parent, form, self.tr("property.rotation"), mesh.rotation, -360, 360, 2, 1.0, lambda value: self._apply("Mesh rotation", lambda: mesh.set_rotation(value)))
        triangulate = QCheckBox(parent)
        triangulate.setChecked(bool(mesh.show_triangulation))
        triangulate.toggled.connect(
            lambda checked: self._apply("Triangulation", lambda: setattr(mesh, "show_triangulation", bool(checked)))
        )
        form.addRow(self.tr("property.triangulation"), triangulate)

        style = mesh.style

        def color_row(label_key: str, attr_name: str) -> None:
            current = getattr(style, attr_name)
            button = QPushButton(parent)
            button.setFixedHeight(22)
            button.setStyleSheet(f"background: {current}; border: 1px solid #CBD5E1;")
            def pick() -> None:
                color = QColorDialog.getColor(QColor(getattr(style, attr_name)), parent, self.tr(label_key))
                if color.isValid():
                    self._apply("Mesh style", lambda: setattr(style, attr_name, color.name()))
                    button.setStyleSheet(f"background: {color.name()}; border: 1px solid #CBD5E1;")
            button.clicked.connect(pick)
            form.addRow(self.tr(label_key), button)

        color_row("property.line_color", "line_color")
        color_row("property.fill_color", "fill_color")
        self._dspin(parent, form, self.tr("property.line_width"), style.line_width, 0.0, 20.0, 3, 0.05,
                    lambda value: self._apply("Mesh style", lambda: setattr(style, "line_width", value)))
        self._dspin(parent, form, self.tr("property.fill_opacity"), style.fill_opacity, 0.0, 1.0, 2, 0.05,
                    lambda value: self._apply("Mesh style", lambda: setattr(style, "fill_opacity", value)))
        for key, attr, label in (
            ("property.node_visible", "node_visible", "Show nodes"),
            ("property.node_numbers", "show_node_numbers", "Node numbers"),
            ("property.cell_numbers", "show_cell_numbers", "Cell numbers"),
        ):
            box = QCheckBox(parent)
            box.setChecked(bool(getattr(style, attr)))
            box.toggled.connect(
                lambda checked, a=attr, l=label: self._apply(l, lambda: setattr(style, a, bool(checked)))
            )
            form.addRow(self.tr(key), box)

        refine_widget = QWidget(parent)
        refine_row = QHBoxLayout(refine_widget)
        refine_row.setContentsMargins(0, 0, 0, 0)
        for label, factor in (("2×2", 2), ("3×3", 3)):
            button = QPushButton(label, refine_widget)
            button.clicked.connect(lambda _c=False, f=factor: self._refine_mesh(mesh, f))
            refine_row.addWidget(button)
        reset = QPushButton(self.tr("property.reset_refinement"), refine_widget)
        reset.clicked.connect(lambda: self._apply("Reset refinement", lambda: mesh.reset_refinement()))
        refine_row.addWidget(reset)
        form.addRow(self.tr("property.refine"), refine_widget)

        counts = QLabel(self.tr("property.counts", cells=mesh.cell_count, nodes=mesh.node_count, edges=mesh.edge_count), parent)
        counts.setProperty("hint", True)
        outer.addWidget(counts)
        limits = QLabel(f"W × H = {mesh.width:.3f} × {mesh.height:.3f} mm", parent)
        limits.setProperty("hint", True)
        outer.addWidget(limits)

    def _refine_mesh(self, mesh: Mesh, factor: int) -> None:
        cells = [
            (ref.i, ref.j)
            for ref in self.view.selection
            if ref.kind == "cell" and ref.mesh_id == mesh.id
        ]
        if not cells:
            self.view.statusMessage.emit(self.tr("status.refine_select_cells"))
            return
        self._apply("Refine mesh", lambda: mesh.refine(cells, factor))

    # ------------------------------------------------------------------
    def _build_shape(self, parent: QWidget, outer: QVBoxLayout, shape: Shape) -> None:
        type_key = f"shape.{shape.type}"
        header = QLabel(f"{self.tr('panel.shape')} · {self.tr(type_key)}", parent)
        font = header.font()
        font.setBold(True)
        header.setFont(font)
        outer.addWidget(header)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        outer.addLayout(form)

        self._line(parent, form, self.tr("property.name"), shape.name, lambda text: self._apply("Rename", lambda: setattr(shape, "name", text or shape.name)))
        self._dspin(parent, form, self.tr("property.x"), shape.pos.x, -1e9, 1e9, 3, 1.0, lambda value: self._apply("Move shape", lambda: shape.move_to(Vec2(value, shape.pos.y))))
        self._dspin(parent, form, self.tr("property.y"), shape.pos.y, -1e9, 1e9, 3, 1.0, lambda value: self._apply("Move shape", lambda: shape.move_to(Vec2(shape.pos.x, value))))
        if shape.type not in ("point", "line", "polyline", "arc"):
            width, height = shape.width, shape.height
            self._dspin(parent, form, self.tr("property.width"), width, 0.001, 100000, 3, 1.0, lambda value: self._apply("Resize", lambda: shape.set_size(value, None)))
            self._dspin(parent, form, self.tr("property.height"), height, 0.001, 100000, 3, 1.0, lambda value: self._apply("Resize", lambda: shape.set_size(None, value)))
        self._dspin(parent, form, self.tr("property.rotation"), shape.rotation, -360, 360, 2, 1.0, lambda value: self._apply("Rotate", lambda: shape.rotate_by(value - shape.rotation)))

        color_button = QPushButton(parent)
        color_button.setFixedHeight(22)
        color_button.setStyleSheet(f"background: {shape.style.stroke_color}; border: 1px solid #CBD5E1;")

        def pick_color() -> None:
            color = QColorDialog.getColor(QColor(shape.style.stroke_color), parent, self.tr("property.stroke"))
            if color.isValid():
                self._apply("Stroke color", lambda: setattr(shape.style, "stroke_color", color.name()))
                color_button.setStyleSheet(f"background: {color.name()}; border: 1px solid #CBD5E1;")

        color_button.clicked.connect(pick_color)
        form.addRow(self.tr("property.stroke"), color_button)
        self._dspin(parent, form, self.tr("property.stroke_width"), shape.style.stroke_width, 0.0, 50, 3, 0.05, lambda value: self._apply("Stroke width", lambda: setattr(shape.style, "stroke_width", value)))

        if self._layout is not None:
            layer_combo = QComboBox(parent)
            for layer in sorted(self._layout.layers, key=lambda item: item.order):
                layer_combo.addItem(layer.name, layer.id)
            index = layer_combo.findData(shape.layer_id)
            layer_combo.setCurrentIndex(max(0, index))

            def set_layer(_index: int) -> None:
                layer_id = layer_combo.currentData()
                if layer_id and layer_id != shape.layer_id:
                    self._apply("Change layer", lambda: setattr(shape, "layer_id", layer_id))

            layer_combo.currentIndexChanged.connect(set_layer)
            form.addRow(self.tr("property.layer"), layer_combo)

    # ------------------------------------------------------------------
    def _build_annotation(self, parent: QWidget, outer: QVBoxLayout, annotation: Annotation) -> None:
        header = QLabel(f"{self.tr('panel.annotation')} · {annotation.kind}", parent)
        font = header.font()
        font.setBold(True)
        header.setFont(font)
        outer.addWidget(header)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        outer.addLayout(form)
        self._line(parent, form, self.tr("property.text"), annotation.text, lambda text: self._apply("Text", lambda: setattr(annotation, "text", text)))
        layout = self._layout
        self._dspin(parent, form, self.tr("property.x"), annotation.pos.x, -1e9, 1e9, 3, 1.0, lambda value: self._apply("Move annotation", lambda: layout.move_annotation(annotation, Vec2(value, annotation.pos.y))))
        self._dspin(parent, form, self.tr("property.y"), annotation.pos.y, -1e9, 1e9, 3, 1.0, lambda value: self._apply("Move annotation", lambda: layout.move_annotation(annotation, Vec2(annotation.pos.x, value))))
        if annotation.attach is not None and layout is not None:
            target = layout.shape(annotation.attach.shape_id) or layout.mesh(annotation.attach.mesh_id)
            name = target.name if target is not None else "?"
            row = QWidget(parent)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.addWidget(QLabel(f"{self.tr('property.attachment')}: {name}", row), 1)
            detach = QPushButton(self.tr("property.detach"), row)
            detach.clicked.connect(lambda: self._apply("Detach annotation", lambda: layout.detach_annotation(annotation)))
            row_layout.addWidget(detach)
            form.addRow(row)
        else:
            form.addRow(QLabel(self.tr("property.attachment_free"), parent))

    def retranslate(self, tr) -> None:
        self.tr = tr
        self.setWindowTitle(tr("panel.properties"))
        if self._layout is not None:
            self.refresh(self._layout)
