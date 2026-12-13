"""Dynamic property inspector for the current selection.

The panel is rebuilt from scratch on every refresh, so every control is a
plain closure over the model object it edits.  All edits go through
``_apply`` so each change is exactly one undo step.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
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
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...canvas.view import CanvasView
from ...core.document import Annotation, Layout, Ref
from ...core.entities import Shape
from ...core.mathutil import Vec2
from ...core.mesh import Mesh
from ...services.naming import display_name
from ..dialogs.color_dialog import pick_color
from ..widgets import MathDoubleSpinBox

LINE_STYLES = ("solid", "dash", "dot", "dashdot")
NODE_SHAPES = ("circle", "square", "cross", "diamond")


class PropertiesPanel(QDockWidget):
    def __init__(self, view: CanvasView, tr, parent=None, settings=None) -> None:
        super().__init__(tr("panel.properties"), parent)
        self.view = view
        self.tr = tr
        # Application settings, for the shared list of recently used colours.
        self.settings = settings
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
        # The content is swapped inside a host widget rather than through
        # QScrollArea.setWidget(), which would delete the previous content
        # immediately.  A rebuild is often triggered from a control's own
        # signal handler, so the old widgets must outlive the handler.
        self._host = QWidget(self)
        self._host_layout = QVBoxLayout(self._host)
        self._host_layout.setContentsMargins(0, 0, 0, 0)
        self.scroll.setWidget(self._host)
        self.setWidget(self.scroll)
        self._content: QWidget | None = None
        # The shape currently shown and the fields that follow a drag on the
        # canvas (move, resize, rotate); see sync_live_values().
        self._live_shape: Shape | None = None
        self._live_spins: dict[str, QDoubleSpinBox] = {}
        # Which sections the user has open or closed, by translation key.  The panel is
        # rebuilt on every edit, so this is what keeps a section from closing
        # itself when a control inside it is used.
        self._section_state: dict[str, bool] = {}

    # ------------------------------------------------------------------
    # refresh
    # ------------------------------------------------------------------
    def refresh(self, layout: Layout | None, selection: set[Ref] | None = None,
                highlight_group_id: str = "") -> None:
        self._layout = layout
        selection = selection if selection is not None else self.view.selection
        self._updating = True
        self._live_shape = None
        self._live_spins = {}
        old = self._content
        if old is not None:
            # Hide the old content and let Qt delete it later.  It must stay a
            # child of the host: setParent(None) would turn a visible widget
            # into a top-level window, which flashes on screen for a frame.
            self._host_layout.removeWidget(old)
            old.hide()
            old.deleteLater()
        content = QWidget(self._host)
        outer = QVBoxLayout(content)
        outer.setContentsMargins(8, 6, 8, 6)
        outer.setSpacing(6)

        group = None
        if layout is not None and highlight_group_id:
            group = next((g for g in layout.highlights if g.id == highlight_group_id), None)

        if group is not None:
            self._build_highlight_group(content, outer, layout, group)
        elif layout is None or not selection:
            outer.addWidget(QLabel(self.tr("panel.no_selection"), content))
        elif len(selection) != 1:
            outer.addWidget(
                QLabel(self.tr("panel.multiple_selection", count=len(selection)), content)
            )
        else:
            self._build_for_ref(content, outer, layout, next(iter(selection)))
        outer.addStretch(1)
        self._host_layout.addWidget(content)
        self._content = content
        self._updating = False

    def _build_highlight_group(self, parent: QWidget, outer: QVBoxLayout,
                               layout: Layout, group) -> None:
        from ...core.highlight import describe, sorted_refs

        shown = display_name(self.tr, group.name)
        self._header(parent, outer, f"{self.tr('panel.highlight_group')} · {shown}")
        hint = QLabel(self.tr("status.highlight_mode", name=shown), parent)
        hint.setWordWrap(True)
        hint.setProperty("hint", True)
        outer.addWidget(hint)

        settings = self._section(parent, outer, "property.section.geometry")
        self._text_row(settings, self.tr("property.highlight_name"), shown,
                       lambda text: self._rename(group, text, "Rename highlight group"))
        self._colour_row(settings, self.tr("property.highlight_colour"),
                         lambda: group.color,
                         lambda c: self._apply("Highlight colour",
                                               lambda: setattr(group, "color", c)))
        self._check_row(settings, self.tr("property.highlight_visible"), group.visible,
                        lambda v: self._apply("Toggle highlight group",
                                              lambda: setattr(group, "visible", v)))

        members = self._section(parent, outer, "property.highlight_members")
        members.addRow(self.tr("property.highlight_count"),
                       QLabel(str(len(group.refs)), parent))
        if not group.refs:
            empty = QLabel(self.tr("property.highlight_empty"), parent)
            empty.setWordWrap(True)
            empty.setProperty("hint", True)
            members.addRow(empty)
            return
        for ref in sorted_refs(list(group.refs)):
            members.addRow(QLabel(describe(layout, ref), parent))

    def _build_for_ref(self, content: QWidget, outer: QVBoxLayout,
                       layout: Layout, ref: Ref) -> None:
        if ref.kind == "mesh":
            mesh = layout.mesh(ref.mesh_id)
            if mesh is not None:
                self._build_mesh(content, outer, mesh)
                return
        elif ref.kind == "shape":
            shape = layout.shape(ref.shape_id)
            if shape is not None:
                self._build_shape(content, outer, shape)
                return
        elif ref.kind == "annotation":
            annotation = layout.annotation(ref.annotation_id)
            if annotation is not None:
                self._build_annotation(content, outer, annotation)
                return
        else:
            mesh = layout.mesh(ref.mesh_id)
            if mesh is not None:
                self._build_mesh_element(content, outer, mesh, ref)
                return
        outer.addWidget(QLabel(self.tr("panel.no_selection"), content))

    def sync_live_values(self) -> None:
        """Follow a drag on the canvas without rebuilding the panel.

        The canvas raises ``liveEdit`` on every mouse move while a shape is
        being moved, resized or rotated.  The fields are set with the update
        guard up, so setting them does not start an edit of its own; the drag
        is committed by the tool when the mouse is released.
        """
        shape = self._live_shape
        if shape is None or not self._live_spins:
            return
        values = {"x": shape.pos.x, "y": shape.pos.y, "rotation": shape.rotation}
        if "width" in self._live_spins:
            values["width"] = shape.width
            values["height"] = shape.height
        self._updating = True
        try:
            for key, spin in self._live_spins.items():
                if key not in values:
                    continue
                editor = spin.lineEdit()
                if editor is not None and editor.isModified():
                    continue    # the user is typing here; do not overwrite it
                spin.setValue(float(values[key]))
        finally:
            self._updating = False

    def retranslate(self, tr) -> None:
        self.tr = tr
        self.setWindowTitle(tr("panel.properties"))
        if self._layout is not None:
            self.refresh(self._layout)

    # ------------------------------------------------------------------
    # edit plumbing
    # ------------------------------------------------------------------
    def _apply(self, label: str, mutate: Callable[[], None]) -> None:
        if self._updating:
            return
        self.view.begin_edit()
        mutate()
        self.view.commit_edit(label)
        self.view.viewport().update()

    def _rename(self, obj, text: str, label: str) -> None:
        """Rename *obj* to what the user typed, if that is a real change.

        The name field shows the name in the current language, which for a
        default name differs from what is stored.  Merely leaving the field
        must not write the translation into the file or add an undo step.
        """
        if not text or text == obj.name:
            return
        self._apply(label, lambda: setattr(obj, "name", text))

    def _regenerate(self, mesh: Mesh, nx: int, ny: int,
                    dx: float | None = None, dy: float | None = None) -> None:
        """Change the grid, warning first when references would be lost."""
        document = self.view.document
        if document is None:
            return
        if (nx, ny) == (mesh.nx, mesh.ny) and dx is None and dy is None:
            return
        lost = document.predict_topology_impact(mesh.id, nx, ny)
        total = lost["highlights"] + lost["selection_sets"]
        if total:
            answer = QMessageBox.question(
                self,
                self.tr("dialog.regenerate_title"),
                self.tr("dialog.regenerate_text",
                        highlights=lost["highlights"], sets=lost["selection_sets"]),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.refresh(document, set(self.view.selection))
                return

        def mutate() -> None:
            mesh.set_counts(nx, ny)
            if dx is not None:
                mesh.set_dx(dx)
            if dy is not None:
                mesh.set_dy(dy)

        self._apply("Mesh regenerate", mutate)
        if total:
            self.view.statusMessage.emit(self.tr("dialog.regenerate_done", count=total))

    def _from_plate(self, mesh: Mesh) -> None:
        """Regenerate from a fixed plate size (the second MESH-03 strategy)."""
        from ..dialogs.mesh_dialog import MeshDialog

        dialog = MeshDialog(self.tr, {"nx": mesh.nx, "ny": mesh.ny, "cell": mesh.dx}, self)
        index = dialog.strategy_combo.findData("plate")
        if index >= 0:
            dialog.strategy_combo.setCurrentIndex(index)
        if dialog.exec() != MeshDialog.DialogCode.Accepted:
            return
        target = dialog.create_mesh(mesh.layer_id)
        self._regenerate(mesh, target.nx, target.ny, target.dx, target.dy)

    # ------------------------------------------------------------------
    # reusable rows
    # ------------------------------------------------------------------
    def _header(self, parent: QWidget, outer: QVBoxLayout, text: str, sub: str = "") -> None:
        label = QLabel(text, parent)
        font = label.font()
        font.setBold(True)
        label.setFont(font)
        outer.addWidget(label)
        if sub:
            hint = QLabel(sub, parent)
            hint.setProperty("hint", True)
            outer.addWidget(hint)

    def _section(self, parent: QWidget, outer: QVBoxLayout, key: str) -> QFormLayout:
        """A collapsible group; returns the form layout to add rows to.

        Sections start open and keep the state the user leaves them in, across
        the rebuild that follows every edit.  The state is kept under the
        translation key, so it also survives a change of language.
        """
        title = self.tr(key)
        expanded = self._section_state.get(key, True)
        toggle = QToolButton(parent)
        toggle.setText(title)
        toggle.setCheckable(True)
        toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toggle.setStyleSheet("QToolButton { border: none; font-weight: bold; }")
        body = QWidget(parent)
        form = QFormLayout(body)
        form.setContentsMargins(4, 2, 4, 6)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        def on_toggle(checked: bool) -> None:
            self._section_state[key] = checked
            body.setVisible(checked)
            toggle.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)

        toggle.toggled.connect(on_toggle)
        toggle.setChecked(expanded)        # also applies the state to the body
        outer.addWidget(toggle)
        outer.addWidget(body)
        return form

    def _text_row(self, form: QFormLayout, label: str, value: str, apply) -> QLineEdit:
        edit = QLineEdit(str(value), self._content)
        shown = str(value)

        def on_finished() -> None:
            # Leaving the field without changing it is not an edit.  The name
            # fields show a translated default that differs from what is
            # stored, and that must not be written back as a rename.
            if edit.text() != shown:
                apply(edit.text())

        edit.editingFinished.connect(on_finished)
        form.addRow(label, edit)
        return edit

    def _number_row(self, form: QFormLayout, label: str, value: float,
                    minimum: float, maximum: float, decimals: int, step: float,
                    apply) -> QDoubleSpinBox:
        spin = MathDoubleSpinBox(self._content)
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setSingleStep(step)
        spin.setKeyboardTracking(False)
        spin.setValue(float(value))
        spin.valueChanged.connect(lambda v: apply(float(v)))
        form.addRow(label, spin)
        return spin

    def _int_row(self, form: QFormLayout, label: str, value: int,
                 minimum: int, maximum: int, apply) -> QSpinBox:
        spin = QSpinBox(self._content)
        spin.setRange(minimum, maximum)
        spin.setKeyboardTracking(False)
        spin.setValue(int(value))
        spin.valueChanged.connect(lambda v: apply(int(v)))
        form.addRow(label, spin)
        return spin

    def _check_row(self, form: QFormLayout, label: str, checked: bool, apply) -> QCheckBox:
        box = QCheckBox(self._content)
        box.setChecked(bool(checked))
        box.toggled.connect(lambda v: apply(bool(v)))
        form.addRow(label, box)
        return box

    def _choice_row(self, form: QFormLayout, label: str, options: list[tuple[str, str]],
                    current: str, apply) -> QComboBox:
        combo = QComboBox(self._content)
        for text, data in options:
            combo.addItem(text, data)
        index = combo.findData(current)
        combo.setCurrentIndex(max(0, index))
        combo.currentIndexChanged.connect(lambda _i: apply(combo.currentData()))
        form.addRow(label, combo)
        return combo

    def _colour_row(self, form: QFormLayout, label: str, getter: Callable[[], str],
                    apply) -> QPushButton:
        button = QPushButton(self._content)
        button.setFixedHeight(22)
        button.setStyleSheet(f"background: {getter()}; border: 1px solid #CBD5E1;")

        def pick() -> None:
            colour = pick_color(self.tr, getter(), self.settings, self)
            if colour:
                apply(colour)
                button.setStyleSheet(f"background: {colour}; border: 1px solid #CBD5E1;")

        button.clicked.connect(pick)
        form.addRow(label, button)
        return button

    def _style_options(self, names: tuple[str, ...], prefix: str) -> list[tuple[str, str]]:
        return [(self.tr(f"{prefix}.{name}"), name) for name in names]

    # ------------------------------------------------------------------
    # mesh
    # ------------------------------------------------------------------
    def _build_mesh(self, parent: QWidget, outer: QVBoxLayout, mesh: Mesh) -> None:
        self._header(parent, outer, f"{self.tr('panel.mesh')} · {display_name(self.tr, mesh.name)}")

        geometry = self._section(parent, outer, "property.section.geometry")
        self._text_row(geometry, self.tr("property.name"), display_name(self.tr, mesh.name),
                       lambda text: self._rename(mesh, text, "Rename"))
        self._int_row(geometry, self.tr("property.nx"), mesh.nx, 1, 1000,
                      lambda v: self._regenerate(mesh, v, mesh.ny))
        self._int_row(geometry, self.tr("property.ny"), mesh.ny, 1, 1000,
                      lambda v: self._regenerate(mesh, mesh.nx, v))
        self._choice_row(
            geometry, self.tr("property.mode"),
            [(self.tr("property.mode_square"), "square"), (self.tr("property.mode_rect"), "rect")],
            mesh.mode,
            lambda mode: self._apply("Mesh mode", lambda: mesh.set_mode(mode)),
        )
        dx = self._number_row(geometry, self.tr("property.dx"), mesh.dx, 0.001, 100000, 4, 1.0,
                              lambda v: self._apply("Mesh dx", lambda: mesh.set_dx(v)))
        dy = self._number_row(geometry, self.tr("property.dy"), mesh.dy, 0.001, 100000, 4, 1.0,
                              lambda v: self._apply("Mesh dy", lambda: mesh.set_dy(v)))
        dy.setEnabled(mesh.mode == "rect")
        self._number_row(geometry, self.tr("property.origin_x"), mesh.origin.x, -1e9, 1e9, 3, 1.0,
                         lambda v: self._apply("Mesh origin",
                                               lambda: mesh.set_origin(Vec2(v, mesh.origin.y))))
        self._number_row(geometry, self.tr("property.origin_y"), mesh.origin.y, -1e9, 1e9, 3, 1.0,
                         lambda v: self._apply("Mesh origin",
                                               lambda: mesh.set_origin(Vec2(mesh.origin.x, v))))
        self._number_row(geometry, self.tr("property.rotation"), mesh.rotation, -360, 360, 2, 1.0,
                         lambda v: self._apply("Mesh rotation", lambda: mesh.set_rotation(v)))
        self._check_row(geometry, self.tr("property.triangulation"), mesh.show_triangulation,
                        lambda v: self._apply("Triangulation",
                                              lambda: setattr(mesh, "show_triangulation", v)))
        plate = QPushButton(self.tr("property.from_plate"), self._content)
        plate.clicked.connect(lambda: self._from_plate(mesh))
        geometry.addRow(plate)

        style = mesh.style
        lines = self._section(parent, outer, "property.section.lines")
        self._colour_row(lines, self.tr("property.line_color"),
                         lambda: style.line_color,
                         lambda c: self._apply("Mesh style", lambda: setattr(style, "line_color", c)))
        self._number_row(lines, self.tr("property.line_width"), style.line_width, 0.0, 20.0, 3, 0.05,
                         lambda v: self._apply("Mesh style", lambda: setattr(style, "line_width", v)))
        self._choice_row(lines, self.tr("property.line_style"),
                         self._style_options(LINE_STYLES, "style.line"), style.line_style,
                         lambda v: self._apply("Mesh style", lambda: setattr(style, "line_style", v)))
        self._number_row(lines, self.tr("property.line_opacity"), style.line_opacity, 0.0, 1.0, 2, 0.05,
                         lambda v: self._apply("Mesh style", lambda: setattr(style, "line_opacity", v)))

        outline = self._section(parent, outer, "property.section.outline")
        self._colour_row(outline, self.tr("property.outer_color"),
                         lambda: style.outer_color,
                         lambda c: self._apply("Mesh style", lambda: setattr(style, "outer_color", c)))
        self._number_row(outline, self.tr("property.outer_width"), style.outer_width, 0.0, 20.0, 3, 0.05,
                         lambda v: self._apply("Mesh style", lambda: setattr(style, "outer_width", v)))

        fill = self._section(parent, outer, "property.section.fill")
        self._check_row(fill, self.tr("property.fill_enabled"), style.fill_enabled,
                        lambda v: self._apply("Mesh style", lambda: setattr(style, "fill_enabled", v)))
        self._colour_row(fill, self.tr("property.fill_color"),
                         lambda: style.fill_color,
                         lambda c: self._apply("Mesh style", lambda: setattr(style, "fill_color", c)))
        self._number_row(fill, self.tr("property.fill_opacity"), style.fill_opacity, 0.0, 1.0, 2, 0.05,
                         lambda v: self._apply("Mesh style", lambda: setattr(style, "fill_opacity", v)))

        nodes = self._section(parent, outer, "property.section.nodes")
        self._check_row(nodes, self.tr("property.node_visible"), style.node_visible,
                        lambda v: self._apply("Mesh style", lambda: setattr(style, "node_visible", v)))
        self._colour_row(nodes, self.tr("property.node_color"),
                         lambda: style.node_color,
                         lambda c: self._apply("Mesh style", lambda: setattr(style, "node_color", c)))
        self._number_row(nodes, self.tr("property.node_size"), style.node_size, 0.2, 20.0, 2, 0.1,
                         lambda v: self._apply("Mesh style", lambda: setattr(style, "node_size", v)))
        self._choice_row(nodes, self.tr("property.node_shape"),
                         self._style_options(NODE_SHAPES, "style.node"), style.node_shape,
                         lambda v: self._apply("Mesh style", lambda: setattr(style, "node_shape", v)))

        numbers = self._section(parent, outer, "property.section.numbering")
        self._check_row(numbers, self.tr("property.node_numbers"), style.show_node_numbers,
                        lambda v: self._apply("Mesh style", lambda: setattr(style, "show_node_numbers", v)))
        self._check_row(numbers, self.tr("property.cell_numbers"), style.show_cell_numbers,
                        lambda v: self._apply("Mesh style", lambda: setattr(style, "show_cell_numbers", v)))
        self._check_row(numbers, self.tr("property.edge_numbers"), style.show_edge_numbers,
                        lambda v: self._apply("Mesh style", lambda: setattr(style, "show_edge_numbers", v)))
        self._int_row(numbers, self.tr("property.number_start"), style.number_start, 0, 1,
                      lambda v: self._apply("Mesh style", lambda: setattr(style, "number_start", v)))
        self._number_row(numbers, self.tr("property.number_font_size"), style.number_font_size,
                         1.0, 40.0, 1, 0.5,
                         lambda v: self._apply("Mesh style", lambda: setattr(style, "number_font_size", v)))

        refine = self._section(parent, outer, "property.refine")
        row = QWidget(parent)
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        for label, factor in (("2×2", 2), ("3×3", 3)):
            button = QPushButton(label, row)
            button.clicked.connect(lambda _c=False, f=factor: self._refine_mesh(mesh, f))
            row_layout.addWidget(button)
        reset = QPushButton(self.tr("property.reset_refinement"), row)
        reset.clicked.connect(lambda: self._apply("Reset refinement", mesh.reset_refinement))
        row_layout.addWidget(reset)
        refine.addRow(row)

        overview = self._section(parent, outer, "property.section.overview")
        overview.addRow(QLabel(self.tr("property.counts", cells=mesh.cell_count,
                                       nodes=mesh.node_count, edges=mesh.edge_count), parent))
        overview.addRow(QLabel(f"W × H = {mesh.width:.3f} × {mesh.height:.3f} mm", parent))

    def _refine_mesh(self, mesh: Mesh, factor: int) -> None:
        cells = [
            (ref.i, ref.j)
            for ref in self.view.selection
            if ref.kind == "cell" and ref.mesh_id == mesh.id
        ]
        if not cells:
            self.view.statusMessage.emit(self.tr("status.refine_select_cells"))
            return
        self._apply("Refine cells", lambda: mesh.refine(cells, factor))

    def _build_mesh_element(self, parent: QWidget, outer: QVBoxLayout,
                            mesh: Mesh, ref: Ref) -> None:
        """Read-only description of one node / edge / cell."""
        self._header(parent, outer, self.tr("panel.element"), display_name(self.tr, mesh.name))
        form = self._section(parent, outer, "property.section.element")
        if ref.kind == "node":
            point = mesh.node_world(ref.i, ref.j)
            form.addRow(self.tr("property.index"), QLabel(f"({ref.i}, {ref.j})", parent))
            form.addRow(self.tr("property.x"), QLabel(f"{point.x:.3f} mm", parent))
            form.addRow(self.tr("property.y"), QLabel(f"{point.y:.3f} mm", parent))
        elif ref.kind in ("hedge", "vedge"):
            a, b = mesh.edge_world("H" if ref.kind == "hedge" else "V", ref.i, ref.j)
            length = (b - a).length
            form.addRow(self.tr("property.index"), QLabel(f"({ref.i}, {ref.j})", parent))
            form.addRow(self.tr("property.x"), QLabel(f"{a.x:.3f} mm", parent))
            form.addRow(self.tr("property.y"), QLabel(f"{a.y:.3f} mm", parent))
            form.addRow(self.tr("property.length"), QLabel(f"{length:.3f} mm", parent))
        else:
            centre = mesh.cell_center_world(ref.i, ref.j)
            form.addRow(self.tr("property.index"), QLabel(f"({ref.i}, {ref.j})", parent))
            form.addRow(self.tr("property.x"), QLabel(f"{centre.x:.3f} mm", parent))
            form.addRow(self.tr("property.y"), QLabel(f"{centre.y:.3f} mm", parent))
            form.addRow(self.tr("property.area"), QLabel(f"{mesh.dx * mesh.dy:.3f} mm²", parent))

    # ------------------------------------------------------------------
    # shape
    # ------------------------------------------------------------------
    def _build_shape(self, parent: QWidget, outer: QVBoxLayout, shape: Shape) -> None:
        self._header(parent, outer, f"{self.tr('panel.shape')} · {self.tr(f'shape.{shape.type}')}")

        geometry = self._section(parent, outer, "property.section.geometry")
        self._text_row(geometry, self.tr("property.name"), display_name(self.tr, shape.name),
                       lambda text: self._rename(shape, text, "Rename"))
        live: dict[str, QDoubleSpinBox] = {}
        live["x"] = self._number_row(
            geometry, self.tr("property.x"), shape.pos.x, -1e9, 1e9, 3, 1.0,
            lambda v: self._apply("Move shape", lambda: shape.move_to(Vec2(v, shape.pos.y))))
        live["y"] = self._number_row(
            geometry, self.tr("property.y"), shape.pos.y, -1e9, 1e9, 3, 1.0,
            lambda v: self._apply("Move shape", lambda: shape.move_to(Vec2(shape.pos.x, v))))
        if shape.type not in ("point", "line", "polyline", "arc"):
            width, height = shape.width, shape.height
            live["width"] = self._number_row(
                geometry, self.tr("property.width"), width, 0.001, 100000, 3, 1.0,
                lambda v: self._apply("Resize", lambda: shape.set_size(v, None)))
            live["height"] = self._number_row(
                geometry, self.tr("property.height"), height, 0.001, 100000, 3, 1.0,
                lambda v: self._apply("Resize", lambda: shape.set_size(None, v)))
        live["rotation"] = self._number_row(
            geometry, self.tr("property.rotation"), shape.rotation, -360, 360, 2, 1.0,
            lambda v: self._apply("Rotate", lambda: shape.rotate_by(v - shape.rotation)))
        self._live_shape = shape
        self._live_spins = live
        anchors = shape.anchor_catalog()
        if anchors:
            self._choice_row(
                geometry, self.tr("property.anchor"),
                [(self.tr(f"anchor.{key}"), key) for key, _point in anchors],
                shape.anchor,
                lambda key: self._apply("Change anchor", lambda: shape.set_anchor(key, True)),
            )

        style = shape.style
        stroke = self._section(parent, outer, "property.section.stroke")
        self._check_row(stroke, self.tr("property.stroke_enabled"), style.stroke_enabled,
                        lambda v: self._apply("Stroke", lambda: setattr(style, "stroke_enabled", v)))
        self._colour_row(stroke, self.tr("property.stroke"),
                         lambda: style.stroke_color,
                         lambda c: self._apply("Stroke", lambda: setattr(style, "stroke_color", c)))
        self._number_row(stroke, self.tr("property.stroke_width"), style.stroke_width, 0.0, 50.0, 3, 0.05,
                         lambda v: self._apply("Stroke", lambda: setattr(style, "stroke_width", v)))
        self._choice_row(stroke, self.tr("property.stroke_style"),
                         self._style_options(LINE_STYLES, "style.line"), style.line_style,
                         lambda v: self._apply("Stroke", lambda: setattr(style, "line_style", v)))
        self._number_row(stroke, self.tr("property.stroke_opacity"), style.stroke_opacity, 0.0, 1.0, 2, 0.05,
                         lambda v: self._apply("Stroke", lambda: setattr(style, "stroke_opacity", v)))

        fill = self._section(parent, outer, "property.section.fill")
        self._check_row(fill, self.tr("property.fill_enabled"), style.fill_enabled,
                        lambda v: self._apply("Fill", lambda: setattr(style, "fill_enabled", v)))
        self._colour_row(fill, self.tr("property.fill"),
                         lambda: style.fill_color,
                         lambda c: self._apply("Fill", lambda: setattr(style, "fill_color", c)))
        self._number_row(fill, self.tr("property.fill_opacity"), style.fill_opacity, 0.0, 1.0, 2, 0.05,
                         lambda v: self._apply("Fill", lambda: setattr(style, "fill_opacity", v)))

        if self._layout is not None:
            layers = self._section(parent, outer, "property.layer")
            self._choice_row(
                layers, self.tr("property.layer"),
                [(display_name(self.tr, layer.name), layer.id)
                 for layer in sorted(self._layout.layers, key=lambda item: item.order)],
                shape.layer_id,
                lambda layer_id: self._apply("Change layer",
                                             lambda: setattr(shape, "layer_id", layer_id)),
            )

    # ------------------------------------------------------------------
    # annotation
    # ------------------------------------------------------------------
    def _build_annotation(self, parent: QWidget, outer: QVBoxLayout,
                          annotation: Annotation) -> None:
        layout = self._layout
        self._header(parent, outer,
                     f"{self.tr('panel.annotation')} · {self.tr(f'annotation.kind.{annotation.kind}')}")
        form = self._section(parent, outer, "property.section.geometry")
        self._text_row(form, self.tr("property.text"), annotation.text,
                       lambda text: self._apply("Text", lambda: setattr(annotation, "text", text)))
        if layout is not None:
            self._number_row(form, self.tr("property.x"), annotation.pos.x, -1e9, 1e9, 3, 1.0,
                             lambda v: self._apply("Move annotation",
                                                   lambda: layout.move_annotation(annotation, Vec2(v, annotation.pos.y))))
            self._number_row(form, self.tr("property.y"), annotation.pos.y, -1e9, 1e9, 3, 1.0,
                             lambda v: self._apply("Move annotation",
                                                   lambda: layout.move_annotation(annotation, Vec2(annotation.pos.x, v))))
        if annotation.attach is not None and layout is not None:
            target = layout.shape(annotation.attach.shape_id) or layout.mesh(annotation.attach.mesh_id)
            name = display_name(self.tr, target.name) if target is not None else "?"
            row = QWidget(parent)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.addWidget(QLabel(f"{self.tr('property.attachment')}: {name}", row), 1)
            detach = QPushButton(self.tr("property.detach"), row)
            detach.clicked.connect(
                lambda: self._apply("Detach annotation",
                                    lambda: layout.detach_annotation(annotation))
            )
            row_layout.addWidget(detach)
            form.addRow(row)
        else:
            form.addRow(QLabel(self.tr("property.attachment_free"), parent))
