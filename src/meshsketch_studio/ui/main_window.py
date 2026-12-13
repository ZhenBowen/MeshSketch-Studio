"""Main application window: docks, menus, actions and document lifecycle."""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QDockWidget, QMainWindow, QMessageBox

from .. import __version__
from ..core.document import Project
from ..core.undo import UndoStack
from ..services.i18n import Translator
from ..services.naming import display_name
from ..services.logging_setup import get_logger
from ..services.settings import Settings
from .dialogs.command_palette import CommandPalette
from .dialogs.help_dialogs import ExampleLibraryDialog, QuickStartDialog
from .panels.layers_panel import LayersPanel
from .panels.navigator_panel import NavigatorPanel
from .panels.project_panel import ProjectPanel
from .panels.properties_panel import PropertiesPanel
from .window.actions import ActionsMixin
from .window.document import DocumentMixin
from .window.edit import EditMixin
from .window.highlight import HighlightMixin
from .window.workspace import WorkspaceMixin

log = get_logger(__name__)


class MainWindow(ActionsMixin, DocumentMixin, EditMixin, HighlightMixin,
                  WorkspaceMixin, QMainWindow):
    def __init__(self, settings: Settings, translator: Translator) -> None:
        super().__init__()
        self.settings = settings
        self.translator = translator
        self.tr = translator
        self.project: Project | None = None
        self.current_path: Path | None = None
        self._saved_layout_state: bytes | None = None
        self._canvas_only = False
        # SEL-01 default target: Geometry + Object.
        self._filter_category = "geometry"
        self._filter_subtype = "object"
        self._filter_last = {"geometry": "object", "grid": "node"}
        # ARC-01: every layout owns its undo history.
        self._undo_stacks: dict[str, UndoStack] = {}
        # The highlight group whose node is selected in the tree; while it is
        # set the canvas clicks add/remove elements in that group.
        self._active_highlight_group = ""

        self.setObjectName("MainWindow")
        self.resize(1440, 900)
        self.setDockNestingEnabled(True)
        self.setDockOptions(
            QMainWindow.DockOption.AllowNestedDocks
            | QMainWindow.DockOption.AllowTabbedDocks
            | QMainWindow.DockOption.AnimatedDocks
        )

        # -- canvas -----------------------------------------------------
        from ..canvas.view import CanvasView

        self.view = CanvasView(self._canvas_settings())
        # The canvas was built without a translator; give it one so the tool
        # status messages are not shown as raw keys.
        self.view.tr = self.tr
        self.view.setObjectName("Canvas")
        self.setCentralWidget(self.view)

        # -- docks ------------------------------------------------------
        self.project_panel = ProjectPanel(self.view, self.tr, self)
        self.layers_panel = LayersPanel(self.view, self.tr, self)
        self.properties_panel = PropertiesPanel(self.view, self.tr, self, settings=self.settings)
        for dock in (self.project_panel, self.layers_panel, self.properties_panel):
            dock.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        self._dock_left_column(layers=True)
        self.navigator_panel = NavigatorPanel(self.view, self.tr, self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.navigator_panel)
        self.navigator_panel.hide()
        self.resizeDocks([self.project_panel, self.layers_panel], [330, 260], Qt.Orientation.Vertical)
        self.resizeDocks([self.project_panel, self.properties_panel], [260, 300], Qt.Orientation.Horizontal)

        # -- actions / menus -------------------------------------------
        self._actions: dict[str, QAction] = {}
        self._menus: dict[str, object] = {}
        self._build_actions()
        from ..services.shortcuts import find_shortcut_conflicts

        self._shortcut_conflicts = find_shortcut_conflicts(self._actions.values())
        self._build_menus()
        self._build_toolbar()
        self._build_layout_tabs()
        self._build_statusbar()

        # -- signals ----------------------------------------------------
        self.view.documentChanged.connect(self._on_document_changed)
        self.view.documentReplaced.connect(self._refresh_all)
        self.view.selectionChanged.connect(self._on_selection_changed)
        self.view.liveEdit.connect(self.properties_panel.sync_live_values)
        self.view.zoomChanged.connect(self._update_zoom_label)
        self.view.mouseWorldMoved.connect(self._update_coordinates)
        self.view.statusMessage.connect(lambda msg: self.statusBar().showMessage(msg, 4000))
        self.project_panel.deleteRequested.connect(self._delete_refs)
        self.project_panel.zoomRequested.connect(self.view.zoom_to_selection)
        self.project_panel.meshRequested.connect(lambda: self._new_mesh())
        self.project_panel.highlightGroupSelected.connect(self._on_highlight_group_selected)
        self.project_panel.highlightAction.connect(self._on_highlight_action)
        self.project_panel.selectionSetAction.connect(self._on_selection_set_action)
        self.project_panel.shapeAction.connect(self._on_shape_action)
        self.project_panel.stackAction.connect(self._on_stack_action)
        self.project_panel.categoryAction.connect(self._on_category_action)

        # -- autosave ----------------------------------------------------
        self._autosave = QTimer(self)
        self._autosave.timeout.connect(self._autosave_tick)
        minutes = int(self.settings.get("files.autosave_minutes", 5))
        self._autosave.setInterval(max(1, minutes) * 60_000)
        if bool(self.settings.get("files.autosave_enabled", True)) and minutes > 0:
            self._autosave.start()

        self._apply_default_layout()
        self._restore_workspace()
        self._new_project()
        self.retranslate()
        self._update_title()
    def _canvas_settings(self) -> dict:
        s = self.settings
        return {
            "background": str(s.get("canvas.background", "#F5F7FA")),
            "grid_spacing_mm": float(s.get("snap.grid_step", 10.0)),
            "selection_color": str(s.get("canvas.selection_color", "#2F80ED")),
            "hover_color": str(s.get("canvas.hover_color", "#F2994A")),
            "snap_enabled": bool(s.get("snap.enabled", True)),
            "snap_threshold_px": float(s.get("snap.threshold_px", 8.0)),
            "snap_angle_deg": float(s.get("snap.angle_deg", 15.0)),
            "snap_to_grid": bool(s.get("snap.to_grid", False)),
            "snap_to_objects": bool(s.get("snap.to_objects", True)),
            "pick_tolerance_px": float(s.get("selection.pick_tolerance_px", 6.0)),
            "undo_capacity": int(s.get("undo.capacity", 100)),
            "selection_filters": {
                "geo": {"object": True, "edge": False, "point": False},
                "grid": {"node": False, "edge": False, "cell": False, "mesh": False},
            },
            "show_status": True,
            "show_rulers": bool(s.get("canvas.show_rulers", True)),
        }
    def _save_canvas_settings(self) -> None:
        s = self.settings
        view = self.view
        s.set("snap.grid_step", float(view.settings.get("grid_spacing_mm", 10.0)))
        s.set("snap.enabled", bool(view.settings.get("snap_enabled", True)))
        s.set("snap.threshold_px", float(view.settings.get("snap_threshold_px", 8.0)))
        s.set("snap.angle_deg", float(view.settings.get("snap_angle_deg", 15.0)))
        s.set("undo.capacity", int(view.settings.get("undo_capacity", 100)))
    def _restore_workspace(self) -> None:
        state = ""
        if bool(self.settings.get("general.restore_workspace", True)):
            state = self.settings.get("layout.state_b64", "")
        if state:
            try:
                import base64

                if self.restoreState(base64.b64decode(state.encode("ascii"))):
                    self._clamp_floating_docks()
                    return
            except Exception:  # noqa: BLE001
                log.exception("Unable to restore dock layout")
        self._apply_default_layout()
    def save_workspace(self) -> None:
        try:
            import base64

            state = bytes(self.saveState())
            self.settings.set("layout.state_b64", base64.b64encode(state).decode("ascii"))
            self.settings.save()
        except Exception:  # noqa: BLE001
            log.exception("Unable to save dock layout")
    def _command_palette(self) -> None:
        favorites = list(self.settings.get("general.command_favorites", []) or [])
        palette = CommandPalette(list(self._actions.values()), self, favorites=favorites,
                                 tr=self.tr)

        def _remember(keys: list[str]) -> None:
            self.settings.set("general.command_favorites", list(keys))
            self.settings.save()

        palette.favoritesChanged.connect(_remember)
        palette.exec()
    def _show_shortcuts(self) -> None:
        lines = [
            f"{keys}  {self.tr(item)}" for keys, item in (
                ("Ctrl+N", "shortcuts.item.new"), ("Ctrl+O", "shortcuts.item.open"),
                ("Ctrl+S", "shortcuts.item.save"), ("Ctrl+Shift+S", "shortcuts.item.save_as"),
                ("Ctrl+E", "shortcuts.item.export"), ("Ctrl+Z / Ctrl+Y", "shortcuts.item.undo_redo"),
                ("Ctrl+C/V/X/D", "shortcuts.item.clipboard"), ("Del", "shortcuts.item.delete"),
                ("Ctrl+A", "shortcuts.item.select_all"), ("Esc", "shortcuts.item.escape"),
                ("F", "shortcuts.item.fit"), ("Ctrl+Shift+F", "shortcuts.item.zoom_selection"),
                ("Tab", "shortcuts.item.canvas_only"), ("Ctrl+Shift+R", "shortcuts.item.reset_layout"),
                ("Ctrl+K", "shortcuts.item.palette"), ("Ctrl+,", "shortcuts.item.settings"),
                ("1 / 2 / 3", "shortcuts.item.filters"), ("G", "shortcuts.item.snap"),
            )
        ]
        if self._shortcut_conflicts:
            lines.append("")
            lines.append(self.tr("shortcuts.conflicts"))
            from ..services.shortcuts import describe_conflicts

            lines.append(describe_conflicts(self._shortcut_conflicts))
        QMessageBox.information(self, self.tr("action.shortcuts"), "\n".join(lines))
    def _show_quick_start(self) -> None:
        QuickStartDialog(self.tr, self).exec()
    def _show_example_library(self) -> None:
        examples = Path(__file__).resolve().parents[3] / "examples"
        dialog = ExampleLibraryDialog(self.tr, examples, self)
        if dialog.exec() == ExampleLibraryDialog.DialogCode.Accepted:
            path = dialog.selected_path()
            if path is not None and path.exists():
                self._open_project_at(path)
    def _clamp_floating_docks(self) -> None:
        screens = QGuiApplication.screens()
        if not screens:
            return
        primary = QGuiApplication.primaryScreen().availableGeometry()
        for dock in self.findChildren(QDockWidget):
            if not dock.isFloating():
                continue
            frame = dock.frameGeometry()
            if any(screen.availableGeometry().intersects(frame) for screen in screens):
                continue
            dock.move(primary.left() + 40, primary.top() + 40)
    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        QTimer.singleShot(0, self._clamp_floating_docks)
    def _about(self) -> None:
        QMessageBox.about(self, self.tr("action.about"), self.tr("about.text", version=__version__))
    def _on_document_changed(self, label: str = "") -> None:
        self._sync_layout()
        self._refresh_all()
        self.statusBar().showMessage(self.translator.undo_label(label), 2000)
    def _on_selection_changed(self) -> None:
        if getattr(self, "_refreshing", False):
            return
        self.project_panel.refresh(self.project, self.view.document)
        self.properties_panel.refresh(self.view.document, set(self.view.selection),
                                      self._active_highlight_group)
        self._update_objects_label()
    def _refresh_all(self) -> None:
        self._refreshing = True
        try:
            self._sync_layout()
            self.project_panel.refresh(self.project, self.view.document)
            self.layers_panel.refresh(self.view.document)
            self.properties_panel.refresh(self.view.document, set(self.view.selection),
                                          self._active_highlight_group)
            self._rebuild_layouts_menu()
            self._rebuild_layout_tabs()
            if getattr(self, "_selection_sets_menu", None) is not None:
                self._rebuild_selection_sets_menu()
            if getattr(self, "_highlight_menu", None) is not None:
                self._rebuild_highlight_menu()
            self._update_objects_label()
            self._update_title()
        finally:
            self._refreshing = False
    def _update_title(self) -> None:
        self.setWindowTitle(self._title_text())
    def _title_text(self) -> str:
        if self.project is None:
            return f"MeshSketch Studio {__version__}"
        marker = " *" if self.view.is_dirty() else ""
        # Once saved, the project's name is the file name the user chose.
        name = (self.project.name if self.current_path is not None
                else display_name(self.tr, self.project.name))
        return f"{name}{marker} — MeshSketch Studio"
    def _update_objects_label(self) -> None:
        layout = self.view.document
        if layout is None:
            self.objects_label.setText("")
            return
        nodes = sum((mesh.nx + 1) * (mesh.ny + 1) for mesh in layout.meshes)
        cells = sum(mesh.nx * mesh.ny for mesh in layout.meshes)
        self.objects_label.setText(
            self.tr("status.objects", meshes=len(layout.meshes), nodes=nodes,
                    cells=cells, shapes=len(layout.shapes))
        )
    def _update_zoom_label(self, value: float) -> None:
        self.zoom_label.setText(f"{value * 100:.0f}%")
        slider = getattr(self, "zoom_slider", None)
        if slider is not None:
            slider.blockSignals(True)
            slider.setValue(int(round(250.0 * math.log10(max(value, 1e-6)))))
            slider.blockSignals(False)
    def _update_coordinates(self, x: float, y: float) -> None:
        self.coords_label.setText(f"X {x:.3f}   Y {y:.3f} mm")
    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if not self._maybe_save():
            event.ignore()
            return
        self._save_canvas_settings()
        self.save_workspace()
        event.accept()
