"""Main-window document behaviour."""

from __future__ import annotations

from ...services.naming import display_name
from ...services.logging_setup import get_logger

log = get_logger(__name__)
FILE_FILTER = "MeshSketch project (*.msketch);;All files (*)"

from ...core.document import Layout
from ...core.document import Project
from ...core.undo import UndoStack
from ...services import persistence
from ...services.paths import autosave_dir
from ...services.paths import recent_file
from ...services.settings import Settings
from ..dialogs.settings_dialog import SettingsDialog
from ..theme import apply_theme
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import QFileDialog
from PySide6.QtWidgets import QMessageBox
from pathlib import Path


class DocumentMixin:
    def check_autosave_recovery(self) -> bool:
        """Offer the newest autosave when the application starts."""
        files = persistence.AutosaveManager(autosave_dir()).list_files()
        if not files:
            return False
        answer = QMessageBox.question(
            self,
            self.tr("dialog.recover_title"),
            self.tr("dialog.recover_text", name=files[0].name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return False
        return self._restore_autosave(files[0])
    def _restore_autosave(self, path: Path) -> bool:
        try:
            result = persistence.load_project(path)
        except persistence.ProjectLoadError as exc:
            QMessageBox.warning(self, self.tr("dialog.recover_title"), str(exc))
            return False
        self.project = result.project
        self._project_path = None
        layout = self.project.active_layout
        self.view.set_document(layout, keep_view=False)
        self.view.undo_stack.clear()
        self.view.undo_stack.push(layout.to_dict(), layout.to_dict(), "Recover autosave")
        self._rebuild_layouts_menu()
        self._refresh_all()
        self.view.zoom_to_fit()
        self.view.statusMessage.emit(self.tr("status.recovered", name=path.name))
        return True
    def _settings_display_values(self, s: Settings) -> dict:
        current = {
            "language": s.get("general.language", "zh"),
            "font": s.get("general.ui_font", "Microsoft YaHei UI"),
            "font_size": int(s.get("general.ui_font_size", 9)),
            "number_font": s.get("general.number_font", "Consolas"),
            "precision": int(s.get("general.precision", 3)),
            "confirm_delete": bool(s.get("general.confirm_delete", True)),
            "restore_workspace": bool(s.get("general.restore_workspace", True)),
            "antialias": bool(s.get("canvas.antialias", True)),
            "rubber_band": bool(s.get("canvas.rubber_band", True)),
            "mesh_mode": s.get("mesh.default_mode", "square"),
            "mesh_nx": int(s.get("mesh.default_nx", 20)),
            "mesh_ny": int(s.get("mesh.default_ny", 15)),
            "mesh_dx": float(s.get("mesh.default_dx", 20.0)),
            "mesh_dy": float(s.get("mesh.default_dy", 20.0)),
            "shape_stroke_width": float(s.get("geometry.default_stroke_width", 0.35)),
            "selection_color": s.get("selection.color", "#2F80ED"),
            "hover_color": s.get("selection.hover_color", "#F2994A"),
            "max_objects": int(s.get("selection.max_objects", 20000)),
            "snap_enabled": bool(s.get("snap.enabled", True)),
            "snap_threshold": float(s.get("snap.threshold_px", 8.0)),
            "snap_angle": float(s.get("snap.angle_deg", 15.0)),
            "snap_to_objects": bool(s.get("snap.to_objects", True)),
            "snap_to_grid": bool(s.get("snap.to_grid", False)),
            "layer_opacity": float(s.get("layers.default_opacity", 1.0)),
            "annotation_font_size": float(s.get("annotation.default_font_size", 11.0)),
            "autosave_enabled": bool(s.get("files.autosave_enabled", True)),
            "autosave_minutes": int(s.get("files.autosave_minutes", 5)),
            "autosave_backups": int(s.get("files.autosave_backups", 5)),
            "autosave_recovery": bool(s.get("advanced.autosave_recovery", True)),
            "recent_limit": int(s.get("files.recent_limit", 10)),
            "export_format": s.get("export.default_format", "png"),
            "dpi": int(s.get("export.dpi", 300)),
            "transparent": bool(s.get("export.transparent", False)),
            "margin": float(s.get("export.margin", 0.0)),
            "render_detail": float(s.get("advanced.render_detail", 4.0)),
            "diagnostics": bool(s.get("advanced.diagnostics", False)),
        }
        return current
    def _open_settings(self) -> None:
        current = self._settings_display_values(self.settings)
        defaults = self._settings_display_values(
            Settings(self.settings.path.with_name("__factory_defaults__.json"))
        )
        dialog = SettingsDialog(self.tr, current, self, defaults)
        if dialog.exec() != SettingsDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        language = values["language"]
        mapping = {
            "general.ui_font": "font",
            "general.ui_font_size": "font_size",
            "general.number_font": "number_font",
            "general.precision": "precision",
            "general.confirm_delete": "confirm_delete",
            "general.restore_workspace": "restore_workspace",
            "canvas.antialias": "antialias",
            "canvas.rubber_band": "rubber_band",
            "mesh.default_mode": "mesh_mode",
            "mesh.default_nx": "mesh_nx",
            "mesh.default_ny": "mesh_ny",
            "mesh.default_dx": "mesh_dx",
            "mesh.default_dy": "mesh_dy",
            "geometry.default_stroke_width": "shape_stroke_width",
            "selection.color": "selection_color",
            "selection.hover_color": "hover_color",
            "selection.max_objects": "max_objects",
            "snap.enabled": "snap_enabled",
            "snap.threshold_px": "snap_threshold",
            "snap.angle_deg": "snap_angle",
            "snap.to_objects": "snap_to_objects",
            "snap.to_grid": "snap_to_grid",
            "layers.default_opacity": "layer_opacity",
            "annotation.default_font_size": "annotation_font_size",
            "files.autosave_enabled": "autosave_enabled",
            "files.autosave_minutes": "autosave_minutes",
            "files.autosave_backups": "autosave_backups",
            "files.recent_limit": "recent_limit",
            "export.default_format": "export_format",
            "export.dpi": "dpi",
            "export.transparent": "transparent",
            "export.margin": "margin",
            "advanced.render_detail": "render_detail",
            "advanced.diagnostics": "diagnostics",
            "advanced.autosave_recovery": "autosave_recovery",
        }
        for key, value_key in mapping.items():
            self.settings.set(key, values[value_key])
        self.settings.set("general.language", language)
        self.settings.save()
        self.translator.set_language(language)
        apply_theme(QApplication.instance(), values["font"], values["font_size"])
        self.view.settings.update({
            "grid_spacing_mm": values["grid_step"],
            "snap_enabled": values["snap_enabled"],
            "snap_threshold_px": values["snap_threshold"],
            "snap_angle_deg": values["snap_angle"],
            "snap_to_objects": values["snap_to_objects"],
            "snap_to_grid": values["snap_to_grid"],
            "undo_capacity": values["undo_capacity"] if "undo_capacity" in values else int(self.settings.get("undo.capacity", 100)),
            "selection_color": values["selection_color"],
            "hover_color": values["hover_color"],
            "antialias": values["antialias"],
            "rubber_band": values["rubber_band"],
        })
        self.view.apply_theme(self.view.settings)
        self._autosave.setInterval(max(1, values["autosave_minutes"]) * 60_000)
        if values["autosave_minutes"] > 0 and values["autosave_enabled"]:
            self._autosave.start()
        else:
            self._autosave.stop()
        self.retranslate()
        self.view.viewport().update()
    def _reset_preferences(self) -> None:
        answer = QMessageBox.question(
            self, self.tr("action.reset_prefs"),
            self.tr("message.reset_prefs_confirm"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.settings.reset_all()
        self.settings.save()
        self.translator.set_language(str(self.settings.get("general.language", "zh")))
        apply_theme(QApplication.instance())
        self._apply_default_layout()
        self.retranslate()
    def _new_project(self) -> None:
        if not self._maybe_save():
            return
        self.project = Project()
        self.current_path = None
        self._undo_stacks.clear()
        self.view.set_undo_stack(self._undo_stack_for(self.project.active_layout.id))
        self.view.new_document(self.project.active_layout)
        self._refresh_all()
    def _close_project(self) -> None:
        """Close the current project and return to an empty workspace."""
        if not self._maybe_save():
            return
        self._new_project()
    def _rebuild_recent_menu(self) -> None:
        menu = getattr(self, "_recent_menu", None)
        if menu is None:
            return
        menu.clear()
        recent = persistence.RecentFiles(
            recent_file(), limit=int(self.settings.get("files.recent_limit", 10))
        )
        paths = [p for p in recent.items if Path(p).exists()]
        if not paths:
            empty = menu.addAction(self.tr("menu.recent_empty"))
            empty.setEnabled(False)
            return
        for path in paths:
            action = menu.addAction(path)
            action.triggered.connect(lambda _c=False, target=path: self._open_project_at(Path(target)))
    def _new_layout(self) -> None:
        if self.project is None:
            return
        layout = self.project.add_layout()
        self._activate_layout(layout)
    def _undo_stack_for(self, layout_id: str) -> UndoStack:
        """Each layout keeps its own history (ARC-01 / HIST-01)."""
        stack = self._undo_stacks.get(layout_id)
        if stack is None:
            stack = UndoStack(capacity=int(self.settings.get("undo.capacity", 100)))
            self._undo_stacks[layout_id] = stack
        return stack
    def _activate_layout(self, layout: Layout) -> None:
        if self.project is None:
            return
        self.view.capture_camera()
        self._on_highlight_group_selected("")
        self.project.active_layout_id = layout.id
        self.view.set_undo_stack(self._undo_stack_for(layout.id))
        self.view.set_document(layout, keep_view=True)
        self.view.tools.set_tool("select")
        if not self.view.restore_camera():
            self.view.zoom_to_fit()
        self._refresh_all()
    def _rebuild_layouts_menu(self) -> None:
        menu = getattr(self, "_layouts_menu", None)
        if menu is None:
            return
        menu.clear()
        if not self.project:
            return
        for layout in self.project.layouts:
            action = menu.addAction(display_name(self.tr, layout.name))
            action.setCheckable(True)
            action.setChecked(layout.id == self.project.active_layout_id)
            action.triggered.connect(lambda _c=False, target=layout: self._activate_layout(target))
    def _open_project(self) -> None:
        if not self._maybe_save():
            return
        path, _ = QFileDialog.getOpenFileName(self, self.tr("action.open"), "", FILE_FILTER)
        if not path:
            return
        self._open_project_at(Path(path))
    def _open_project_at(self, path: Path) -> None:
        try:
            result = persistence.load_project(Path(path))
        except Exception as exc:  # noqa: BLE001 - surface load errors to the user
            log.exception("Unable to open project")
            QMessageBox.critical(self, self.tr("action.open"), str(exc))
            return
        self.project = result.project
        self.current_path = Path(path)
        self._undo_stacks.clear()
        self.view.set_undo_stack(self._undo_stack_for(self.project.active_layout.id))
        self.view.new_document(self.project.active_layout)
        persistence.RecentFiles(
            recent_file(), limit=int(self.settings.get("files.recent_limit", 10))
        ).add(path)
        self._rebuild_recent_menu()
        if result.warnings:
            self.statusBar().showMessage("; ".join(result.warnings), 8000)
        self._refresh_all()
    def _save(self) -> None:
        if self.project is None:
            return
        if self.current_path is None:
            self._save_as()
            return
        try:
            persistence.save_project(self.project, self.current_path)
        except Exception as exc:  # noqa: BLE001
            log.exception("Unable to save project")
            QMessageBox.critical(self, self.tr("action.save"), str(exc))
            return
        self.view.mark_saved()
        self.statusBar().showMessage(self.tr("message.saved"), 3000)
        self._rebuild_recent_menu()
        self._update_title()
    def _save_as(self) -> None:
        if self.project is None:
            return
        suggested = str(self.current_path) if self.current_path else f"{self.project.name}.msketch"
        path, _ = QFileDialog.getSaveFileName(self, self.tr("action.save_as"), suggested, FILE_FILTER)
        if not path:
            return
        if not path.lower().endswith(".msketch"):
            path += ".msketch"
        self.current_path = Path(path)
        self.project.name = Path(path).stem
        try:
            persistence.save_project(self.project, self.current_path)
        except Exception as exc:  # noqa: BLE001
            log.exception("Unable to save project")
            QMessageBox.critical(self, self.tr("action.save_as"), str(exc))
            return
        self.view.mark_saved()
        self._refresh_all()
        self.statusBar().showMessage(self.tr("message.saved"), 3000)
    def _maybe_save(self) -> bool:
        if self.project is None or not self.view.is_dirty():
            return True
        answer = QMessageBox.question(
            self, self.tr("message.unsaved"),
            self.tr("message.unsaved_question"),
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Save:
            self._save()
            return True
        if answer == QMessageBox.StandardButton.Discard:
            return True
        return False
    def _autosave_tick(self) -> None:
        if self.project is None or not self.view.is_dirty():
            return
        try:
            self._sync_layout()
            manager = persistence.AutosaveManager(autosave_dir())
            manager.save(self.project, str(self.current_path) if self.current_path else "untitled")
            self.statusBar().showMessage(self.tr("message.autosaved"), 3000)
        except Exception:  # noqa: BLE001 - autosave must never crash the app
            log.exception("Autosave failed")
    def _sync_layout(self) -> None:
        """Keep the project's layout list pointing at the canvas document (undo swaps it).

        A document that is not one of this project's layouts is left alone.
        That happens for a moment while a project is being replaced (the new
        project is set before the canvas is switched to it), and the document
        on the canvas then still belongs to the previous project.
        """
        if self.project is None or self.view.document is None:
            return
        current = self.view.document
        for index, layout in enumerate(self.project.layouts):
            if layout.id == current.id:
                self.view.capture_camera()
                self.project.layouts[index] = current
                self.project.active_layout_id = current.id
                return
