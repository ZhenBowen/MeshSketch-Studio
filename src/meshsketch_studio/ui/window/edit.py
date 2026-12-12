"""Main-window edit behaviour."""

from __future__ import annotations

from ...services.logging_setup import get_logger

log = get_logger(__name__)

from ...core.checks import measure_refs
from ...core.checks import run_checks
from ...core.document import Ref
from ...core.entities import Shape
from ...core.ids import new_id
from ...core.mathutil import Vec2
from ...core.mesh import Mesh
from ...core.style import StyleBrush
from ...core.style import shape_preset
from ...core.transform_ops import ScaleConversionRequired
from ...core.transform_ops import align_objects
from ...core.transform_ops import array_objects
from ...core.transform_ops import distribute_objects
from ...core.transform_ops import mirror_objects
from ...core.transform_ops import polar_array_objects
from ...core.transform_ops import scale_objects
from ...services.export import ExportOptions
from ...services.export import export_document
from ..dialogs.array_dialog import ArrayDialog
from ..dialogs.export_dialog import ExportDialog
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import QColorDialog
from PySide6.QtWidgets import QInputDialog
from PySide6.QtWidgets import QMessageBox
from pathlib import Path
import json


class EditMixin:
    def _undo(self) -> None:
        if self.view.undo():
            self._refresh_all()
    def _redo(self) -> None:
        if self.view.redo():
            self._refresh_all()
    def _delete_selected(self) -> None:
        if self.view.document is None or not self.view.selection:
            return
        refs = set(self.view.selection)
        self._delete_refs(refs)
    def _delete_refs(self, refs) -> None:
        if self.view.document is None or not refs:
            return
        if bool(self.settings.get("general.confirm_delete", True)):
            answer = QMessageBox.question(
                self, self.tr("action.delete"), self.tr("message.confirm_delete"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.view.begin_edit()
        self.view.document.remove_refs(refs)
        self.view.commit_edit("Delete")
        self.view.clear_selection()
        self.view.viewport().update()
        self._refresh_all()
    def _select_all(self) -> None:
        if self.view.document is None:
            return
        from ...core.document import Ref

        refs = set()
        layout = self.view.document
        for shape in layout.shapes:
            refs.add(Ref.shape(shape.id))
        for annotation in layout.annotations:
            refs.add(Ref.annotation(annotation.id))
        for mesh in layout.meshes:
            refs.add(Ref.mesh(mesh.id))
        self.view.set_selection(refs)
    def _on_stack_action(self, action: str, key: str) -> None:
        """Move one object in the stacking order (right-click in the tree).

        The stacking order is one sequence over every object, so a shape can
        be put above a highlight or a mesh even though they are on different
        layers.  When the object is already where the command would put it,
        nothing changes and the user is told.
        """
        layout = self.view.document
        if layout is None or action not in ("up", "down", "top", "bottom"):
            return
        if key not in layout.stack_order():
            return      # the node belongs to another layout; nothing to move
        self.view.begin_edit()
        if not layout.stack_move(key, action):
            self.view.cancel_edit()
            at_top = action in ("up", "top")
            QMessageBox.information(
                self, self.tr("dialog.stack"),
                self.tr("message.already_top" if at_top else "message.already_bottom"),
            )
            return
        self.view.commit_edit("Reorder")
        self.view.viewport().update()
        self._refresh_all()
        index, total = layout.stack_position(key)
        self.statusBar().showMessage(
            self.tr("status.stack_moved", name=layout.stack_name(key),
                    index=index + 1, total=total),
            3000,
        )
    def _selected_objects(self) -> tuple[list[Shape], list[Mesh], list]:
        if self.view.document is None:
            return [], [], []
        shapes, meshes, annotations = [], [], []
        for ref in self.view.selection:
            if ref.shape_id:
                shape = self.view.document.shape(ref.shape_id)
                if shape is not None:
                    shapes.append(shape)
            elif ref.mesh_id and ref.is_mesh_element and ref.kind == "mesh":
                mesh = self.view.document.mesh(ref.mesh_id) if hasattr(self.view.document, "mesh") else None
                if mesh is not None:
                    meshes.append(mesh)
            elif ref.annotation_id:
                annotation = self.view.document.annotation(ref.annotation_id)
                if annotation is not None:
                    annotations.append(annotation)
        return shapes, meshes, annotations
    def _copy(self) -> None:
        shapes, meshes, annotations = self._selected_objects()
        if not (shapes or meshes or annotations):
            return
        payload = {
            "meshes": [mesh.to_dict() for mesh in meshes],
            "shapes": [shape.to_dict() for shape in shapes],
            "annotations": [annotation.to_dict() for annotation in annotations],
        }
        QApplication.clipboard().setText(json.dumps(payload, ensure_ascii=False))
        self.statusBar().showMessage(self.tr("message.copied", count=len(shapes) + len(meshes) + len(annotations)), 2500)
    def _cut(self) -> None:
        self._copy()
        self._delete_selected()
    def _paste(self) -> None:
        if self.view.document is None:
            return
        text = QApplication.clipboard().text()
        if not text:
            return
        try:
            payload = json.loads(text)
        except (ValueError, TypeError):
            return
        if not isinstance(payload, dict):
            return
        layout = self.view.document
        self.view.begin_edit()
        new_refs = set()
        for data in payload.get("shapes", []):
            shape = Shape.from_dict(data)
            shape.id = new_id()
            shape.name = layout.unique_name(shape.name)
            shape.translate(10.0, 10.0)
            layout.add_shape(shape)
            new_refs.add(Ref.shape(shape.id))
        for data in payload.get("meshes", []):
            mesh = Mesh.from_dict(data)
            mesh.id = new_id()
            mesh.name = layout.unique_name(mesh.name)
            mesh.set_origin(Vec2(mesh.origin.x + 10.0, mesh.origin.y + 10.0))
            layout.add_mesh(mesh)
            new_refs.add(Ref.mesh(mesh.id))
        for data in payload.get("annotations", []):
            from ...core.document import Annotation

            annotation = Annotation.from_dict(data)
            annotation.id = new_id()
            annotation.pos = Vec2(annotation.pos.x + 10.0, annotation.pos.y + 10.0)
            layout.add_annotation(annotation)
            new_refs.add(Ref.annotation(annotation.id))
        self.view.commit_edit("Paste")
        if new_refs:
            self.view.set_selection(new_refs)
        self.view.viewport().update()
        self._refresh_all()
    def _duplicate(self) -> None:
        self._copy()
        self._paste()
    def _nudge(self, dx: float, dy: float) -> None:
        if self.view.document is None or not self.view.selection:
            return
        shapes, meshes, _annotations = self._selected_objects()
        if not (shapes or meshes):
            return
        self.view.begin_edit()
        for shape in shapes:
            shape.translate(dx, dy)
        for mesh in meshes:
            mesh.set_origin(Vec2(mesh.origin.x + dx, mesh.origin.y + dy))
        self.view.commit_edit("Nudge")
        self.view.viewport().update()
        self._refresh_all()
    def _object_refs(self) -> list[Ref]:
        return [r for r in self.view.selection if r.kind in ("shape", "mesh")]
    def _finish_transform(self, label: str, count: int) -> None:
        if count:
            self.view.commit_edit(label)
            self.view.viewport().update()
            self._refresh_all()
            self.statusBar().showMessage(self.tr("status.transformed", count=count), 3000)
        else:
            self.view.cancel_edit()
    def _group_selection(self) -> None:
        if self.view.document is None:
            return
        refs = self._object_refs()
        if len(refs) < 2:
            self.statusBar().showMessage(self.tr("status.need_two_objects"), 3000)
            return
        self.view.begin_edit()
        group = self.view.document.group_objects(self.tr("group.default_name"), refs)
        self.view.commit_edit("Group objects")
        self.view.set_selection(self.view.document.members_of(group.id))
        self._refresh_all()
        self.statusBar().showMessage(
            self.tr("status.grouped", count=len(self.view.selection)), 3000
        )
    def _ungroup_selection(self) -> None:
        if self.view.document is None:
            return
        refs = self._object_refs()
        if not refs:
            return
        self.view.begin_edit()
        count = self.view.document.ungroup_refs(refs)
        if count:
            self.view.commit_edit("Ungroup objects")
            self._refresh_all()
            self.statusBar().showMessage(self.tr("status.ungrouped"), 3000)
        else:
            self.view.cancel_edit()
            self.statusBar().showMessage(self.tr("status.not_grouped"), 3000)
    def _align(self, mode: str) -> None:
        if self.view.document is None:
            return
        refs = self._object_refs()
        if len(refs) < 2:
            return
        self.view.begin_edit()
        count = align_objects(self.view.document, refs, mode)
        self._finish_transform(f"Align {mode}", count)
    def _distribute(self, axis: str) -> None:
        if self.view.document is None:
            return
        refs = self._object_refs()
        if len(refs) < 3:
            self.statusBar().showMessage(self.tr("status.need_three_objects"), 3000)
            return
        self.view.begin_edit()
        count = distribute_objects(self.view.document, refs, axis)
        self._finish_transform(f"Distribute {axis}", count)
    def _mirror(self, axis: str) -> None:
        if self.view.document is None:
            return
        refs = self._object_refs()
        if not refs:
            return
        self.view.begin_edit()
        count = mirror_objects(self.view.document, refs, axis)
        self._finish_transform(f"Mirror {axis}", count)
    def _array_selection(self) -> None:
        shapes, _meshes, _annotations = self._selected_objects()
        if not shapes:
            self.statusBar().showMessage(self.tr("status.select_objects"))
            return
        dialog = ArrayDialog(self.tr, self)
        if dialog.exec() != ArrayDialog.DialogCode.Accepted:
            return
        values = dialog.options()
        layout = self.view.document
        before = {shape.id for shape in layout.shapes}
        self.view.begin_edit()
        if values["mode"] == "polar":
            bounds = layout.bounding_box()
            if bounds is None:
                self.view.cancel_edit()
                return
            center = Vec2((bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2)
            created = polar_array_objects(
                layout, self._refs_for(shapes), values["count"], center,
                values["radius"], values["total_angle"], values["rotate"],
            )
        else:
            created = array_objects(
                layout, self._refs_for(shapes), values["rows"], values["cols"],
                values["dx"], values["dy"],
            )
        if created <= 0:
            self.view.cancel_edit()
            return
        new_shapes = [shape for shape in layout.shapes if shape.id not in before]
        self.view.commit_edit("Array")
        self.view.set_selection({Ref.shape(shape.id) for shape in new_shapes})
        self.statusBar().showMessage(self.tr("status.array_created", count=created))
    def _refs_for(self, shapes) -> list:
        return [Ref.shape(shape.id) for shape in shapes]
    def _scale_selection(self) -> None:
        if self.view.document is None or not self.view.selection:
            return
        sx, ok = QInputDialog.getDouble(
            self, self.tr("dialog.scale"), self.tr("dialog.scale_sx"), 2.0, 0.01, 1000.0, 3
        )
        if not ok:
            return
        sy, ok = QInputDialog.getDouble(
            self, self.tr("dialog.scale"), self.tr("dialog.scale_sy"), sx, 0.01, 1000.0, 3
        )
        if not ok:
            return
        self.view.begin_edit()
        allow_conversion = False
        try:
            count = scale_objects(self.view.document, self._object_refs(), 1.0, sx=sx, sy=sy)
        except ScaleConversionRequired as exc:
            answer = QMessageBox.question(
                self,
                self.tr("dialog.scale"),
                self.tr("dialog.scale_convert", kind=exc.kind, count=exc.count),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.view.cancel_edit()
                return
            allow_conversion = True
            try:
                count = scale_objects(self.view.document, self._object_refs(), 1.0,
                                      sx=sx, sy=sy, allow_conversion=True)
            except ValueError as inner:
                self.view.cancel_edit()
                QMessageBox.warning(self, self.tr("dialog.scale"), str(inner))
                return
        except ValueError as exc:
            self.view.cancel_edit()
            QMessageBox.warning(self, self.tr("dialog.scale"), str(exc))
            return
        self._finish_transform("Scale", count)
    def _new_mesh(self) -> None:
        """Create a mesh node with default counts; the panel edits it live."""
        if self.view.document is None:
            return
        mesh = Mesh(
            nx=int(self.settings.get("mesh.default_nx", 20)),
            ny=int(self.settings.get("mesh.default_ny", 15)),
            dx=float(self.settings.get("mesh.default_dx", 20.0)),
            mode=str(self.settings.get("mesh.default_mode", "square")),
        )
        self._add_mesh(mesh)
    def _add_mesh(self, mesh: Mesh | None = None) -> None:
        if mesh is None or self.view.document is None:
            return
        layout = self.view.document
        mesh.name = layout.unique_name(mesh.name)
        mesh.layer_id = layout.layer_for("grid_line").id
        self.view.begin_edit()
        layout.add_mesh(mesh)
        self.view.commit_edit("Add mesh")
        self.view.set_selection({Ref.mesh(mesh.id)})
        self.view.zoom_to_fit()
        self.view.viewport().update()
        self._refresh_all()
    def _add_text_annotation(self) -> None:
        if self.view.document is None:
            return
        text, ok = QInputDialog.getText(self, self.tr("menu.annotation"), self.tr("label.text"))
        if not ok or not text.strip():
            return
        from ...core.document import Annotation

        annotation = Annotation(kind="text", text=text.strip())
        center = self.view.mapToScene(self.view.viewport().rect().center())
        annotation.pos = Vec2(center.x(), center.y())
        layout = self.view.document
        if hasattr(layout, "add_annotation"):
            self.view.begin_edit()
            layout.add_annotation(annotation)
            self.view.commit_edit("Add annotation")
            self.view.set_selection({Ref.annotation(annotation.id)})
            self.view.viewport().update()
            self._refresh_all()
    def _attach_annotation(self) -> None:
        layout = self.view.document
        if layout is None:
            return
        annotations = [r for r in self.view.selection if r.kind == "annotation"]
        targets = [r for r in self.view.selection if r.kind in ("shape", "mesh")]
        if len(annotations) != 1 or len(targets) != 1:
            self.statusBar().showMessage(self.tr("status.attach_hint"), 4000)
            return
        annotation = layout.annotation(annotations[0].annotation_id)
        if annotation is None:
            return
        self.view.begin_edit()
        layout.attach_annotation(annotation, targets[0])
        self.view.commit_edit("Attach annotation")
        self._refresh_all()
        self.statusBar().showMessage(self.tr("status.annotation_attached"), 3000)
    def _detach_annotation(self) -> None:
        layout = self.view.document
        if layout is None:
            return
        annotations = [
            layout.annotation(ref.annotation_id)
            for ref in self.view.selection
            if ref.kind == "annotation"
        ]
        annotations = [a for a in annotations if a is not None and a.attach is not None]
        if not annotations:
            self.statusBar().showMessage(self.tr("status.attach_hint"), 3000)
            return
        self.view.begin_edit()
        for annotation in annotations:
            layout.detach_annotation(annotation)
        self.view.commit_edit("Detach annotation")
        self._refresh_all()
        self.statusBar().showMessage(self.tr("status.annotation_detached"), 3000)
    def _selected_shapes(self) -> list[Shape]:
        shapes, _meshes, _annotations = self._selected_objects()
        return shapes
    def _style_copy(self) -> None:
        shapes = self._selected_shapes()
        if not shapes:
            self.view.statusMessage.emit(self.tr("status.nothing_selected"))
            return
        from ...core.style import ShapeStyle

        style = ShapeStyle.from_dict(shapes[0].style.to_dict())
        self._style_brush = StyleBrush(kind="shape", name="clipboard", shape=style)
        self.view.statusMessage.emit(self.tr("status.style_copied"))
    def _style_paste(self) -> None:
        brush = getattr(self, "_style_brush", None)
        shapes = self._selected_shapes()
        if brush is None or not shapes:
            self.view.statusMessage.emit(self.tr("status.nothing_selected"))
            return

        def apply() -> None:
            for shape in shapes:
                shape.style = type(shape.style).from_dict(brush.shape.to_dict())

        self._apply_selection_edit("Paste style", apply)
    def _apply_style_preset(self, name: str) -> None:
        shapes = self._selected_shapes()
        if not shapes:
            self.view.statusMessage.emit(self.tr("status.nothing_selected"))
            return

        def apply() -> None:
            for shape in shapes:
                shape.style = shape_preset(name)

        self._apply_selection_edit(f"Style {name}", apply)
    def _style_fill(self) -> None:
        self._pick_style_color("fill")
    def _style_stroke(self) -> None:
        self._pick_style_color("stroke")
    def _pick_style_color(self, target: str) -> None:
        shapes = self._selected_shapes()
        if not shapes:
            self.view.statusMessage.emit(self.tr("status.nothing_selected"))
            return
        current = shapes[0].style.fill_color if target == "fill" else shapes[0].style.stroke_color
        color = QColorDialog.getColor(
            QColor(current),
            self,
            self.tr("action.style_fill" if target == "fill" else "action.style_stroke"),
        )
        if not color.isValid():
            return
        value = color.name()

        def apply() -> None:
            for shape in shapes:
                if target == "fill":
                    shape.style.fill_color = value
                    shape.style.fill_enabled = True
                else:
                    shape.style.stroke_color = value
                    shape.style.stroke_enabled = True

        self._apply_selection_edit(f"Style {target}", apply)
    def _apply_selection_edit(self, label: str, mutate) -> None:
        if not self.view.document:
            return
        self.view.begin_edit()
        try:
            mutate()
        except Exception:
            self.view.cancel_edit()
            raise
        self.view.commit_edit(label)
        self._refresh_all()
    def _check_geometry(self) -> None:
        layout = self.view.document
        if layout is None:
            return
        issues = run_checks(layout)
        if not issues:
            self.view.statusMessage.emit(self.tr("status.checks_ok"))
            QMessageBox.information(self, self.tr("action.check"), self.tr("status.checks_ok"))
            return
        lines = [issue.message for issue in issues[:20]]
        text = self.tr("status.check_issues", count=len(issues)) + "\n\n" + "\n".join(lines)
        self.view.statusMessage.emit(self.tr("status.check_issues", count=len(issues)))
        QMessageBox.warning(self, self.tr("action.check"), text)
    def _measure_selection(self) -> None:
        layout = self.view.document
        if layout is None:
            return
        measurement = measure_refs(layout, self.view.selection)
        if measurement is None:
            self.view.statusMessage.emit(self.tr("status.nothing_selected"))
            return
        text = self.tr(
            "dialog.measure",
            width=measurement.width,
            height=measurement.height,
            x=measurement.centre.x,
            y=measurement.centre.y,
        )
        self.view.statusMessage.emit(text)
        QMessageBox.information(self, self.tr("action.measure"), text)
    def _export_rect(self, values: dict):
        """The world rectangle an export with *values* covers.

        Returns the rectangle and the current viewport as ``(x0, y0, x1, y1)``,
        the form ``compute_export_rect`` expects for both.
        """
        from ...services.export import compute_export_rect

        viewport = self.view.mapToScene(self.view.viewport().rect()).boundingRect()
        viewport_tuple = (
            viewport.left(), viewport.top(), viewport.right(), viewport.bottom(),
        )
        mode = values["bounds"]
        rect = compute_export_rect(
            self.view.document, mode,
            viewport_tuple if mode == "view" else None,
            values.get("custom_bounds") if mode == "custom" else None,
            self.view.selection_bounds() if mode == "selection" else None,
            values["margin"],
        )
        return rect, viewport_tuple
    def _export_preview(self, values: dict):
        """A small rendering of exactly what the export will contain."""
        from PySide6.QtGui import QImage, QPixmap

        if self.view.document is None:
            return None
        if values["bounds"] == "selection" and not self.view.selection:
            return None      # the export would be refused; nothing to preview
        rect, _viewport = self._export_rect(values)
        if rect.width() <= 0 or rect.height() <= 0:
            return None
        width, height = 360, 240
        scale = min(width / rect.width(), height / rect.height())
        image = QImage(
            max(1, round(rect.width() * scale)),
            max(1, round(rect.height() * scale)),
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        painter = QPainter(image)
        try:
            # The same rule export_document follows: only PNG can be
            # transparent, and the vector formats never paint a background.
            fmt = values.get("format", "png")
            without_background = fmt in ("svg", "pdf") or (fmt == "png" and values["transparent"])
            if without_background:
                self._fill_checker(painter, image.width(), image.height())
            else:
                image.fill(QColor(values["background"]))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, values["antialias"])
            painter.scale(scale, scale)
            painter.translate(-rect.x(), -rect.y())
            self.view.renderer.draw(
                painter, rect, scale=scale, export_mode=True,
                include_annotations=values["include_annotations"],
                include_highlights=values["include_highlights"],
                include_selection=False, draw_handles=False,
                include_meshes=values["include_meshes"],
                include_nodes=values["include_nodes"],
                include_shapes=values["include_shapes"],
                include_numbering=values["include_numbering"],
                include_markers=values["include_markers"],
            )
        finally:
            painter.end()
        return QPixmap.fromImage(image)
    @staticmethod
    def _fill_checker(painter: QPainter, width: int, height: int, cell: int = 8) -> None:
        """Checkerboard behind a transparent preview, so transparency is visible."""
        painter.fillRect(0, 0, width, height, QColor("#FFFFFF"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#E5E7EB"))
        for y in range(0, height, cell):
            for x in range((y // cell % 2) * cell, width, cell * 2):
                painter.drawRect(x, y, cell, cell)
    def _export(self) -> None:
        if self.view.document is None:
            return
        defaults = {
            "dpi": int(self.settings.get("export.dpi", 300)),
            "transparent": bool(self.settings.get("export.transparent", False)),
            # the dialog replaces the project extension with the export one
            "path": str(self.current_path) if self.current_path else "",
        }
        dialog = ExportDialog(self.tr, defaults, self, preview=self._export_preview)
        if dialog.exec() != ExportDialog.DialogCode.Accepted:
            return
        values = dialog.options()
        if values["bounds"] == "selection" and not self.view.selection:
            QMessageBox.information(self, self.tr("action.export"),
                                    self.tr("export.empty_selection"))
            return
        path = Path(values["path"])
        if path.exists():
            answer = QMessageBox.question(
                self, self.tr("action.export"),
                self.tr("export.overwrite", name=path.name),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        options = ExportOptions(
            fmt=values["format"],
            path=values["path"],
            dpi=values["dpi"],
            transparent=values["transparent"],
            background=values["background"],
            bounds_mode=values["bounds"],
            custom_bounds=values["custom_bounds"],
            margin_mm=values["margin"],
            include_meshes=values["include_meshes"],
            include_nodes=values["include_nodes"],
            include_shapes=values["include_shapes"],
            include_numbering=values["include_numbering"],
            include_markers=values["include_markers"],
            include_annotations=values["include_annotations"],
            include_highlights=values["include_highlights"],
            antialias=values["antialias"],
            jpeg_quality=values["jpeg_quality"],
        )
        self.settings.set("export.dpi", values["dpi"])
        self.settings.set("export.transparent", values["transparent"])
        try:
            # The rectangle used for culling must be the one export_document
            # uses for the image, margin included, or objects in the margin
            # would be clipped away.
            rect, viewport_tuple = self._export_rect(values)
            scale = max(options.dpi / 25.4, 1.0) if options.fmt in {"png", "jpg", "tiff"} else 96 / 25.4

            def paint(painter) -> None:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, options.antialias)
                self.view.renderer.draw(
                    painter, rect, scale=scale, export_mode=True,
                    include_annotations=options.include_annotations,
                    include_highlights=options.include_highlights,
                    include_selection=False, draw_handles=False,
                    include_meshes=options.include_meshes,
                    include_nodes=options.include_nodes,
                    include_shapes=options.include_shapes,
                    include_numbering=options.include_numbering,
                    include_markers=options.include_markers,
                )

            result = export_document(
                self.view.document, options, paint, viewport_tuple,
                self.view.selection_bounds(),
            )
        except Exception as exc:  # noqa: BLE001 - show all export errors
            log.exception("Export failed")
            QMessageBox.critical(self, self.tr("action.export"), str(exc))
            return
        message = self.tr("message.exported", path=str(result.path))
        if result.width_px:
            message += f"  ({result.width_px}×{result.height_px} px)"
        self.statusBar().showMessage(message, 6000)
