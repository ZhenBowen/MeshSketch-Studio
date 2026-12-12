"""Main application window: docks, menus, actions and document lifecycle."""

from __future__ import annotations

import json
import math
from pathlib import Path

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QGuiApplication, QKeySequence, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QStatusBar,
    QToolBar,
)

from .. import __version__
from ..core.checks import measure_refs, run_checks
from ..core.document import HighlightGroup, Layout, Project, Ref, SelectionSet
from ..core.entities import Shape
from ..core.ids import new_id
from ..core.mathutil import Vec2
from ..core.mesh import Mesh
from ..core.style import StyleBrush, shape_preset
from ..core.undo import UndoStack
from ..core.transform_ops import (
    ScaleConversionRequired,
    align_objects,
    array_objects,
    distribute_objects,
    mirror_objects,
    polar_array_objects,
    scale_objects,
)
from ..services import persistence
from ..services.export import ExportOptions, export_document
from ..services.i18n import Translator
from ..services.logging_setup import get_logger
from ..services.paths import autosave_dir, recent_file
from ..services.settings import Settings
from .dialogs.array_dialog import ArrayDialog
from .dialogs.command_palette import CommandPalette
from .dialogs.export_dialog import ExportDialog
from .dialogs.help_dialogs import ExampleLibraryDialog, QuickStartDialog

from .dialogs.settings_dialog import SettingsDialog
from .panels.layers_panel import LayersPanel
from .panels.project_panel import ProjectPanel
from .panels.navigator_panel import NavigatorPanel
from .panels.properties_panel import PropertiesPanel
from .theme import apply_theme

log = get_logger(__name__)
FILE_FILTER = "MeshSketch project (*.msketch);;All files (*)"

# SEL-01: the selection target has two explicit layers. 1/2/3 address the first
# three sub-types of the active category; the whole-mesh target has its own
# command because it is not part of the point/edge/face triple.
FILTER_SUBTYPES: dict[str, tuple[str, ...]] = {
    "geometry": ("point", "edge", "object"),
    "grid": ("node", "edge", "cell"),
}


class MainWindow(QMainWindow):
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
        self.view.setObjectName("Canvas")
        self.setCentralWidget(self.view)

        # -- docks ------------------------------------------------------
        self.project_panel = ProjectPanel(self.view, self.tr, self)
        self.layers_panel = LayersPanel(self.view, self.tr, self)
        self.properties_panel = PropertiesPanel(self.view, self.tr, self)
        for dock in (self.project_panel, self.layers_panel, self.properties_panel):
            dock.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.project_panel)
        self.splitDockWidget(self.project_panel, self.layers_panel, Qt.Orientation.Vertical)
        self._dock_properties_beside_project()
        self.navigator_panel = NavigatorPanel(self.view, self.tr, self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.navigator_panel)
        self.navigator_panel.hide()
        self.resizeDocks([self.project_panel, self.layers_panel], [330, 260], Qt.Orientation.Vertical)
        self.resizeDocks([self.project_panel, self.properties_panel], [220, 300], Qt.Orientation.Horizontal)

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

    # ------------------------------------------------------------------
    # settings helpers
    # ------------------------------------------------------------------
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

    # ------------------------------------------------------------------
    # action construction
    # ------------------------------------------------------------------
    def _act(self, key: str, slot=None, shortcut: str | None = None, checkable: bool = False,
             checked: bool = False) -> QAction:
        action = QAction(self.tr(key), self)
        action.setObjectName(key)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.setCheckable(checkable)
        if checkable:
            action.setChecked(checked)
        if slot is not None:
            action.triggered.connect(slot)
        self._actions[key] = action
        self.addAction(action)
        return action

    def _build_actions(self) -> None:
        act = self._act
        # File
        act("action.new", self._new_project, "Ctrl+N")
        act("action.open", self._open_project, "Ctrl+O")
        act("action.save", self._save, "Ctrl+S")
        act("action.save_as", self._save_as, "Ctrl+Shift+S")
        act("action.export", self._export, "Ctrl+E")
        act("action.close_project", self._close_project, "Ctrl+W")
        act("action.exit", self.close, "Ctrl+Q")
        # Edit
        act("action.undo", self._undo, "Ctrl+Z")
        act("action.redo", self._redo, "Ctrl+Y")
        act("action.cut", self._cut, "Ctrl+X")
        act("action.copy", self._copy, "Ctrl+C")
        act("action.paste", self._paste, "Ctrl+V")
        act("action.duplicate", self._duplicate, "Ctrl+D")
        act("action.delete", self._delete_selected, "Delete")
        act("action.select_all", self._select_all, "Ctrl+A")
        act("action.deselect", lambda: self.view.clear_selection(), "Esc")
        # Geometry tools
        self._tool_group = QActionGroup(self)
        self._tool_group.setExclusive(True)
        tool_keys = {
            "tool.select": "select", "tool.rect": "rect", "tool.square": "square",
            "tool.circle": "circle", "tool.ellipse": "ellipse", "tool.triangle": "triangle",
            "tool.line": "line", "tool.arrow": "arrow", "tool.polyline": "polyline",
            "tool.polygon": "polygon", "tool.arc": "arc", "tool.point": "point",
            "tool.resize": "resize", "tool.rotate": "rotate",
        }
        self._tool_ids: dict[str, str] = {}
        for key, tool in tool_keys.items():
            action = act(key, lambda _checked=False, name=tool: self.view.tools.set_tool(name),
                         None, True, tool == "select")
            self._tool_group.addAction(action)
            self._tool_ids[key] = tool
        act("action.new_mesh", self._new_mesh, "Ctrl+M")
        # Selection filters: two explicit layers (SEL-01).
        # G toggles the category, 1/2/3 pick the sub-type inside it, and the
        # whole-mesh target has its own command.
        act("action.filter_toggle", self._toggle_filter_category, "G")
        for index, shortcut in ((0, "1"), (1, "2"), (2, "3")):
            act(f"action.filter_subtype_{index + 1}",
                lambda _c=False, i=index: self._set_filter_subtype_index(i), shortcut)
        act("action.filter_whole_mesh", self._set_filter_whole_mesh, "4")
        act("action.snap_toggle", self._toggle_snap, "Ctrl+Shift+G", True, True)
        # View
        act("action.zoom_in", self.view.zoom_in, "Ctrl+=")
        act("action.zoom_out", self.view.zoom_out, "Ctrl+-")
        act("action.fit", self.view.zoom_to_fit, "F")
        act("action.zoom_selection", self.view.zoom_to_selection, "Ctrl+Shift+F")
        act("action.canvas_only", self._toggle_canvas_only, "Tab")
        act("action.toggle_rulers", self._toggle_rulers, checkable=True,
            checked=bool(self.settings.get("canvas.show_rulers", True)))
        act("action.toggle_toolbar", self._toggle_toolbar, checkable=True, checked=True)
        act("action.toggle_navigator", self._toggle_navigator, checkable=True, checked=False)
        act("action.reset_layout", self._apply_default_layout, "Ctrl+Shift+R")
        # Extras
        act("action.settings", self._open_settings, "Ctrl+,")
        act("action.quick_search", self._command_palette, "Ctrl+K")
        act("action.new_layout", self._new_layout)
        act("action.add_text", self._add_text_annotation)
        for kind in ("text", "arrow", "dimension", "numbering", "magnifier"):
            act(f"action.annotation.{kind}",
                lambda _c=False, k=kind: self.view.tools.set_annotation_tool(k))
        act("action.attach_annotation", self._attach_annotation)
        act("action.detach_annotation", self._detach_annotation)
        act("action.reset_prefs", self._reset_preferences)
        for preset in ("comsol", "full", "mesh", "research", "canvas", "dual"):
            act(f"action.preset.{preset}",
                lambda _c=False, name=preset: self._apply_preset(name))
        act("action.selection_set_save", self._save_selection_set)
        act("action.highlight_add", self._highlight_selection)
        act("action.highlight_clear", self._clear_highlights)
        act("action.highlight_toggle", self._toggle_highlights)
        act("action.about", self._about)
        act("action.shortcuts", self._show_shortcuts)
        act("action.quick_start", self._show_quick_start)
        act("action.example_library", self._show_example_library)
        # nudge
        for key, dx, dy in (("nudge.left", -1, 0), ("nudge.right", 1, 0),
                            ("nudge.up", 0, 1), ("nudge.down", 0, -1)):
            self._act(key, lambda _c=False, a=dx, b=dy: self._nudge(a, b), None)

        # Object-level transforms
        for mode in ("left", "right", "hcenter", "top", "bottom", "vcenter"):
            act(f"action.align.{mode}", lambda _c=False, m=mode: self._align(m))
        act("action.distribute.horizontal", lambda: self._distribute("horizontal"))
        act("action.distribute.vertical", lambda: self._distribute("vertical"))
        act("action.mirror.x", lambda: self._mirror("x"))
        act("action.mirror.y", lambda: self._mirror("y"))
        act("action.scale", self._scale_selection, "Ctrl+Shift+T")
        act("action.array", self._array_selection, "Ctrl+Shift+A")
        act("action.group", self._group_selection, "Ctrl+G")
        act("action.ungroup", self._ungroup_selection, "Ctrl+Shift+U")
        # Styles and checks
        act("action.style_fill", self._style_fill)
        act("action.style_stroke", self._style_stroke)
        act("action.style_copy", self._style_copy, "Ctrl+Alt+C")
        act("action.style_paste", self._style_paste, "Ctrl+Alt+V")
        for preset in ("sketch", "solid", "outline"):
            act(f"action.style_preset.{preset}",
                lambda _c=False, name=preset: self._apply_style_preset(name))
        act("action.check", self._check_geometry)
        act("action.measure", self._measure_selection)

    def _build_menus(self) -> None:
        bar = self.menuBar()
        files = self._menu(bar, "menu.file")
        files.addAction(self._actions["action.new"])
        files.addAction(self._actions["action.open"])
        self._recent_menu = files.addMenu(self.tr("menu.recent"))
        files.addSeparator()
        files.addAction(self._actions["action.save"])
        files.addAction(self._actions["action.save_as"])
        files.addAction(self._actions["action.close_project"])
        files.addSeparator()
        files.addAction(self._actions["action.exit"])

        edit = self._menu(bar, "menu.edit")
        for key in ("action.undo", "action.redo"):
            edit.addAction(self._actions[key])
        edit.addSeparator()
        for key in ("action.cut", "action.copy", "action.paste", "action.duplicate", "action.delete"):
            edit.addAction(self._actions[key])
        edit.addSeparator()
        edit.addAction(self._actions["action.select_all"])
        edit.addAction(self._actions["action.deselect"])

        geometry = self._menu(bar, "menu.geometry")
        for key in ("tool.rect", "tool.square", "tool.circle", "tool.ellipse", "tool.triangle",
                    "tool.line", "tool.arrow", "tool.polyline", "tool.polygon", "tool.arc",
                    "tool.point"):
            geometry.addAction(self._actions[key])

        mesh = self._menu(bar, "menu.mesh")
        mesh.addAction(self._actions["action.new_mesh"])

        selection = self._menu(bar, "menu.selection")
        for key in ("action.select_all", "action.deselect", "action.delete"):
            selection.addAction(self._actions[key])
        selection.addSeparator()
        for key in ("action.filter_toggle", "action.filter_subtype_1", "action.filter_subtype_2",
                    "action.filter_subtype_3", "action.filter_whole_mesh"):
            selection.addAction(self._actions[key])
        selection.addSeparator()
        selection.addAction(self._actions["action.selection_set_save"])
        self._selection_sets_menu = selection.addMenu(self.tr("menu.selection_sets"))
        self._highlight_menu = selection.addMenu(self.tr("menu.highlight"))
        self._highlight_menu.addAction(self._actions["action.highlight_add"])
        self._highlight_menu.addAction(self._actions["action.highlight_toggle"])
        self._highlight_menu.addAction(self._actions["action.highlight_clear"])

        transform = self._menu(bar, "menu.transform")
        for key in ("tool.select", "tool.resize", "tool.rotate"):
            transform.addAction(self._actions[key])
        transform.addSeparator()
        align_menu = transform.addMenu(self.tr("menu.align"))
        for mode in ("left", "right", "hcenter", "top", "bottom", "vcenter"):
            align_menu.addAction(self._actions[f"action.align.{mode}"])
        distribute_menu = transform.addMenu(self.tr("menu.distribute"))
        distribute_menu.addAction(self._actions["action.distribute.horizontal"])
        distribute_menu.addAction(self._actions["action.distribute.vertical"])
        mirror_menu = transform.addMenu(self.tr("menu.mirror"))
        mirror_menu.addAction(self._actions["action.mirror.x"])
        mirror_menu.addAction(self._actions["action.mirror.y"])
        transform.addAction(self._actions["action.scale"])
        transform.addAction(self._actions["action.array"])
        transform.addSeparator()
        transform.addAction(self._actions["action.group"])
        transform.addAction(self._actions["action.ungroup"])
        transform.addSeparator()
        for key in ("nudge.left", "nudge.right", "nudge.up", "nudge.down"):
            transform.addAction(self._actions[key])

        style = self._menu(bar, "menu.style")
        style.addAction(self._actions["action.style_fill"])
        style.addAction(self._actions["action.style_stroke"])
        style.addAction(self._actions["action.style_copy"])
        style.addAction(self._actions["action.style_paste"])
        self._style_presets_menu = style.addMenu(self.tr("menu.style_presets"))
        for preset in ("sketch", "solid", "outline"):
            self._style_presets_menu.addAction(self._actions[f"action.style_preset.{preset}"])
        style.addSeparator()
        style.addAction(self._actions["action.highlight_add"])
        style.addAction(self._actions["action.highlight_toggle"])
        style.addAction(self._actions["action.highlight_clear"])

        annotation = self._menu(bar, "menu.annotation")
        annotation.addAction(self._actions["action.add_text"])
        annotation.addSeparator()
        for kind in ("text", "arrow", "dimension", "numbering", "magnifier"):
            annotation.addAction(self._actions[f"action.annotation.{kind}"])
        annotation.addSeparator()
        annotation.addAction(self._actions["action.attach_annotation"])
        annotation.addAction(self._actions["action.detach_annotation"])

        view = self._menu(bar, "menu.view")
        for key in ("action.zoom_in", "action.zoom_out", "action.fit", "action.zoom_selection"):
            view.addAction(self._actions[key])
        view.addSeparator()
        for dock in (self.project_panel, self.layers_panel, self.properties_panel):
            view.addAction(dock.toggleViewAction())
        view.addSeparator()
        view.addAction(self._actions["action.canvas_only"])
        view.addAction(self._actions["action.toggle_rulers"])
        view.addAction(self._actions["action.toggle_toolbar"])
        view.addAction(self._actions["action.toggle_navigator"])
        view.addAction(self._actions["action.reset_layout"])
        self._presets_menu = view.addMenu(self.tr("menu.presets"))
        for preset in ("comsol", "full", "mesh", "research", "canvas", "dual"):
            self._presets_menu.addAction(self._actions[f"action.preset.{preset}"])
        self._layouts_menu = view.addMenu(self.tr("menu.layouts"))
        view.addAction(self._actions["action.new_layout"])

        export = self._menu(bar, "menu.export")
        export.addAction(self._actions["action.export"])

        tools = self._menu(bar, "menu.tools")
        tools.addAction(self._actions["action.measure"])
        tools.addAction(self._actions["action.check"])
        tools.addSeparator()
        tools.addAction(self._actions["action.snap_toggle"])
        tools.addAction(self._actions["action.quick_search"])

        settings = self._menu(bar, "menu.settings")
        settings.addAction(self._actions["action.settings"])
        settings.addSeparator()
        settings.addAction(self._actions["action.reset_layout"])
        settings.addAction(self._actions["action.reset_prefs"])

        help_menu = self._menu(bar, "menu.help")
        help_menu.addAction(self._actions["action.quick_start"])
        help_menu.addAction(self._actions["action.example_library"])
        help_menu.addAction(self._actions["action.shortcuts"])
        help_menu.addAction(self._actions["action.about"])
        self._rebuild_recent_menu()

    def _menu(self, bar, key: str):
        menu = bar.addMenu(self.tr(key))
        self._menus[key] = menu
        return menu

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Main", self)
        toolbar.setObjectName("MainToolbar")
        toolbar.setMovable(False)
        toolbar.setObjectName("MainToolBar")
        toolbar.setMovable(True)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)
        self._toolbar = toolbar

        for key in ("action.new", "action.open", "action.save"):
            toolbar.addAction(self._actions[key])
        toolbar.addSeparator()
        for key in ("action.undo", "action.redo"):
            toolbar.addAction(self._actions[key])
        toolbar.addSeparator()
        for key in ("tool.select", "tool.rect", "tool.circle", "tool.line", "tool.polyline"):
            toolbar.addAction(self._actions[key])
        toolbar.addAction(self._actions["action.new_mesh"])
        toolbar.addSeparator()
        # SEL-01: the current selection category and sub-type are always visible.
        toolbar.addWidget(QLabel(self.tr("filter.category") + " ", toolbar))
        self._filter_category_combo = QComboBox(toolbar)
        self._filter_category_combo.addItem(self.tr("filter.category.geometry"), "geometry")
        self._filter_category_combo.addItem(self.tr("filter.category.grid"), "grid")
        self._filter_category_combo.currentIndexChanged.connect(
            lambda _i: self._apply_selection_filter(
                self._filter_category_combo.currentData(),
                self._filter_last.get(self._filter_category_combo.currentData(), "object"),
            )
        )
        toolbar.addWidget(self._filter_category_combo)
        self._filter_subtype_combo = QComboBox(toolbar)
        self._filter_subtype_combo.currentIndexChanged.connect(
            lambda _i: self._apply_selection_filter(
                self._filter_category, self._filter_subtype_combo.currentData()
            )
        )
        toolbar.addWidget(self._filter_subtype_combo)
        self._sync_filter_widgets()

    def _build_layout_tabs(self) -> None:
        """A tab per layout, placed between the toolbar and the docks."""
        from PySide6.QtWidgets import QTabBar

        holder = QToolBar("Layouts", self)
        holder.setObjectName("LayoutTabs")
        holder.setMovable(False)
        holder.setFloatable(False)
        holder.setStyleSheet("QToolBar { border: none; }")
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, holder)
        self._layout_tabs = QTabBar(holder)
        self._layout_tabs.setDrawBase(False)
        self._layout_tabs.setExpanding(False)
        self._layout_tabs.setMovable(False)
        self._layout_tabs.setTabsClosable(True)
        self._layout_tabs.currentChanged.connect(self._on_layout_tab_changed)
        self._layout_tabs.tabCloseRequested.connect(self._on_layout_tab_closed)
        holder.addWidget(self._layout_tabs)
        holder.addWidget(QLabel("  ", holder))

    def _rebuild_layout_tabs(self) -> None:
        tabs = getattr(self, "_layout_tabs", None)
        if tabs is None or self.project is None:
            return
        tabs.blockSignals(True)
        try:
            while tabs.count():
                tabs.removeTab(0)
            active = 0
            for index, layout in enumerate(self.project.layouts):
                tabs.addTab(layout.name)
                if layout.id == self.project.active_layout_id:
                    active = index
            tabs.setCurrentIndex(active)
        finally:
            tabs.blockSignals(False)

    def _on_layout_tab_changed(self, index: int) -> None:
        if self.project is None or index < 0:
            return
        if index >= len(self.project.layouts):
            return
        layout = self.project.layouts[index]
        if layout.id == self.project.active_layout_id:
            return
        self._activate_layout(layout)

    def _on_layout_tab_closed(self, index: int) -> None:
        if self.project is None or len(self.project.layouts) <= 1:
            self.statusBar().showMessage(self.tr("message.last_layout"), 3000)
            return
        layout = self.project.layouts[index]
        self.project.layouts = [l for l in self.project.layouts if l.id != layout.id]
        self.project.active_layout_id = self.project.layouts[0].id
        self._undo_stacks.pop(layout.id, None)
        self._activate_layout(self.project.layouts[0])

    def _build_statusbar(self) -> None:
        from PySide6.QtWidgets import QPushButton, QSlider

        bar = QStatusBar(self)
        self.setStatusBar(bar)
        self.coords_label = QLabel("X 0.000   Y 0.000 mm", bar)
        self.coords_label.setMinimumWidth(220)
        self.objects_label = QLabel("", bar)
        self.objects_label.setMinimumWidth(220)

        self.snap_label = QLabel("", bar)
        self.snap_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.snap_label.mousePressEvent = lambda _event: self._toggle_snap(
            not bool(self.view.settings.get("snap_enabled", True))
        )
        self._sync_snap_label()

        self.zoom_out_button = QPushButton("−", bar)
        self.zoom_out_button.setFixedWidth(26)
        self.zoom_out_button.clicked.connect(self.view.zoom_out)
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal, bar)
        self.zoom_slider.setFixedWidth(130)
        self.zoom_slider.setRange(0, 1000)
        self.zoom_slider.valueChanged.connect(self._on_zoom_slider)
        self.zoom_in_button = QPushButton("+", bar)
        self.zoom_in_button.setFixedWidth(26)
        self.zoom_in_button.clicked.connect(self.view.zoom_in)
        self.zoom_label = QLabel("100%", bar)
        self.zoom_label.setMinimumWidth(56)
        self.fit_button = QPushButton(self.tr("action.fit"), bar)
        self.fit_button.clicked.connect(self.view.zoom_to_fit)

        bar.addWidget(self.coords_label)
        bar.addWidget(self.objects_label)
        bar.addPermanentWidget(self.snap_label)
        bar.addPermanentWidget(self.zoom_out_button)
        bar.addPermanentWidget(self.zoom_slider)
        bar.addPermanentWidget(self.zoom_in_button)
        bar.addPermanentWidget(self.zoom_label)
        bar.addPermanentWidget(self.fit_button)

    def _sync_snap_label(self) -> None:
        on = bool(self.view.settings.get("snap_enabled", True))
        self.snap_label.setText(self.tr("status.snap_on" if on else "status.snap_off"))

    def _on_zoom_slider(self, value: int) -> None:
        # The slider is logarithmic between 1 % and 10000 %.
        self.view.set_zoom(10 ** (value / 250.0))

    # ------------------------------------------------------------------
    # retranslation / theme
    # ------------------------------------------------------------------
    def retranslate(self) -> None:
        tr = self.tr
        self.setWindowTitle(self._title_text())
        for key, menu in self._menus.items():
            menu.setTitle(tr(key))
        if getattr(self, "_presets_menu", None) is not None:
            self._presets_menu.setTitle(tr("menu.presets"))
        if getattr(self, "_selection_sets_menu", None) is not None:
            self._selection_sets_menu.setTitle(tr("menu.selection_sets"))
        if getattr(self, "_style_presets_menu", None) is not None:
            self._style_presets_menu.setTitle(tr("menu.style_presets"))
        if getattr(self, "_recent_menu", None) is not None:
            self._recent_menu.setTitle(tr("menu.recent"))
        for key, action in self._actions.items():
            action.setText(tr(key))
        for dock in (self.project_panel, self.layers_panel, self.properties_panel):
            dock.retranslate(tr)
        self._retranslate_filter_widgets()
        self.project_panel.setWindowTitle(tr("panel.project"))
        self.layers_panel.setWindowTitle(tr("panel.layers"))
        self.properties_panel.setWindowTitle(tr("panel.properties"))
        if hasattr(self, "navigator_panel"):
            self.navigator_panel.setWindowTitle(tr("panel.navigator"))
        self._rebuild_layouts_menu()
        self._rebuild_selection_sets_menu()
        if getattr(self, "_highlight_menu", None) is not None:
            self._highlight_menu.setTitle(tr("menu.highlight"))
        self._rebuild_highlight_menu()
        self._update_objects_label()

    # ------------------------------------------------------------------
    # Crash recovery
    # ------------------------------------------------------------------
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

    # ------------------------------------------------------------------
    # document lifecycle
    # ------------------------------------------------------------------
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
            action = menu.addAction(layout.name)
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
        """Keep the project's layout list pointing at the canvas document (undo swaps it)."""
        if self.project is None or self.view.document is None:
            return
        current = self.view.document
        self.view.capture_camera()
        for index, layout in enumerate(self.project.layouts):
            if layout.id == current.id:
                self.project.layouts[index] = current
                self.project.active_layout_id = current.id
                return
        self.project.layouts.append(current)
        self.project.active_layout_id = current.id

    # ------------------------------------------------------------------
    # edit commands
    # ------------------------------------------------------------------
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
        from ..core.document import Ref

        refs = set()
        layout = self.view.document
        for shape in layout.shapes:
            refs.add(Ref.shape(shape.id))
        for annotation in layout.annotations:
            refs.add(Ref.annotation(annotation.id))
        for mesh in layout.meshes:
            refs.add(Ref.mesh(mesh.id))
        self.view.set_selection(refs)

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
            from ..core.document import Annotation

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

    # -- object transforms --------------------------------------------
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

    # ------------------------------------------------------------------
    # creation
    # ------------------------------------------------------------------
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
        from ..core.document import Annotation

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

    # ------------------------------------------------------------------
    # export
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Style brush and checks
    # ------------------------------------------------------------------
    def _selected_shapes(self) -> list[Shape]:
        shapes, _meshes, _annotations = self._selected_objects()
        return shapes

    def _style_copy(self) -> None:
        shapes = self._selected_shapes()
        if not shapes:
            self.view.statusMessage.emit(self.tr("status.nothing_selected"))
            return
        from ..core.style import ShapeStyle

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

    def _export(self) -> None:
        if self.view.document is None:
            return
        defaults = {
            "dpi": int(self.settings.get("export.dpi", 300)),
            "transparent": bool(self.settings.get("export.transparent", False)),
            "path": str(self.current_path.with_suffix("")) if self.current_path else "",
        }
        dialog = ExportDialog(self.tr, defaults, self)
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
        viewport = self.view.mapToScene(self.view.viewport().rect()).boundingRect()
        viewport_tuple = (viewport.x(), viewport.y(), viewport.width(), viewport.height())
        rect = None
        try:
            from ..services.export import compute_export_rect

            selection_box = self.view.selection_bounds()
            rect = compute_export_rect(
                self.view.document, options.bounds_mode,
                viewport_tuple if options.bounds_mode == "view" else None,
                values.get("custom_bounds") if options.bounds_mode == "custom" else None,
                selection_box if options.bounds_mode == "selection" else None,
            )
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

            result = export_document(self.view.document, options, paint, viewport_tuple)
        except Exception as exc:  # noqa: BLE001 - show all export errors
            log.exception("Export failed")
            QMessageBox.critical(self, self.tr("action.export"), str(exc))
            return
        message = self.tr("message.exported", path=str(result.path))
        if result.width_px:
            message += f"  ({result.width_px}×{result.height_px} px)"
        self.statusBar().showMessage(message, 6000)

    # ------------------------------------------------------------------
    # view helpers
    # ------------------------------------------------------------------
    def _apply_selection_filter(self, category: str, subtype: str) -> None:
        """Set the selection target to one category and one sub-type (SEL-01)."""
        if category not in FILTER_SUBTYPES:
            return
        if subtype not in FILTER_SUBTYPES[category] and subtype != "mesh":
            return
        self._filter_category = category
        self._filter_subtype = subtype
        self._filter_last[category] = subtype
        filters = {
            "geo": {"object": False, "edge": False, "point": False},
            "grid": {"node": False, "edge": False, "cell": False, "mesh": False},
        }
        group = "geo" if category == "geometry" else "grid"
        filters[group][subtype] = True
        self.view.settings["selection_filters"] = filters
        self._drop_incompatible_selection()
        self._sync_filter_widgets()
        self.view.viewport().update()

    def _toggle_filter_category(self) -> None:
        """G switches between the geometry and grid categories (VIEW-04)."""
        category = "grid" if self._filter_category == "geometry" else "geometry"
        self._apply_selection_filter(category, self._filter_last[category])

    def _set_filter_subtype_index(self, index: int) -> None:
        """1/2/3 select the point / edge / face target of the current category."""
        subtypes = FILTER_SUBTYPES[self._filter_category]
        if 0 <= index < len(subtypes):
            self._apply_selection_filter(self._filter_category, subtypes[index])

    def _set_filter_whole_mesh(self) -> None:
        self._apply_selection_filter("grid", "mesh")

    def _filter_allows(self, ref: Ref) -> bool:
        filters = self.view.settings.get("selection_filters", {})
        geo = filters.get("geo", {})
        grid = filters.get("grid", {})
        if ref.kind == "shape":
            return bool(geo.get("object") or geo.get("edge") or geo.get("point"))
        if ref.kind == "annotation":
            return bool(geo.get("object"))
        if ref.kind == "node":
            return bool(grid.get("node"))
        if ref.kind in ("hedge", "vedge"):
            return bool(grid.get("edge"))
        if ref.kind == "cell":
            return bool(grid.get("cell"))
        if ref.kind == "mesh":
            return bool(grid.get("mesh"))
        return True

    def _drop_incompatible_selection(self) -> None:
        """Switching the target clears the incompatible temporary selection.

        Permanent highlights and named selection sets live in the document and
        are never touched here (SEL-01).
        """
        kept = {ref for ref in self.view.selection if self._filter_allows(ref)}
        if kept != set(self.view.selection):
            self.view.set_selection(kept)

    def _retranslate_filter_widgets(self) -> None:
        combo_category = getattr(self, "_filter_category_combo", None)
        if combo_category is not None:
            for index in range(combo_category.count()):
                data = combo_category.itemData(index)
                combo_category.setItemText(index, self.tr(f"filter.category.{data}"))
        combo_subtype = getattr(self, "_filter_subtype_combo", None)
        if combo_subtype is not None:
            for index in range(combo_subtype.count()):
                data = combo_subtype.itemData(index)
                combo_subtype.setItemText(index, self.tr(f"filter.subtype.{data}"))

    def _sync_filter_widgets(self) -> None:
        combo_category = getattr(self, "_filter_category_combo", None)
        combo_subtype = getattr(self, "_filter_subtype_combo", None)
        if combo_category is not None:
            index = combo_category.findData(self._filter_category)
            if index >= 0 and combo_category.currentIndex() != index:
                combo_category.blockSignals(True)
                combo_category.setCurrentIndex(index)
                combo_category.blockSignals(False)
        if combo_subtype is not None:
            subtypes = FILTER_SUBTYPES[self._filter_category]
            wanted = list(subtypes) + (["mesh"] if self._filter_category == "grid" else [])
            current = [combo_subtype.itemData(i) for i in range(combo_subtype.count())]
            if current != wanted:
                combo_subtype.blockSignals(True)
                combo_subtype.clear()
                for name in wanted:
                    combo_subtype.addItem(self.tr(f"filter.subtype.{name}"), name)
                combo_subtype.blockSignals(False)
            index = combo_subtype.findData(self._filter_subtype)
            if index >= 0 and combo_subtype.currentIndex() != index:
                combo_subtype.blockSignals(True)
                combo_subtype.setCurrentIndex(index)
                combo_subtype.blockSignals(False)

    def _toggle_snap(self, checked: bool) -> None:
        self.view.settings["snap_enabled"] = bool(checked)
        self.settings.set("snap.enabled", bool(checked))
        action = self._actions.get("action.snap_toggle")
        if action is not None:
            action.setChecked(bool(checked))
        if hasattr(self, "snap_label"):
            self._sync_snap_label()

    def _toggle_rulers(self, checked: bool) -> None:
        self.settings.set("canvas.show_rulers", bool(checked))
        self.view.settings["show_rulers"] = bool(checked)
        self.view.viewport().update()

    def _toggle_toolbar(self, checked: bool) -> None:
        self._toolbar.setVisible(bool(checked))

    def _toggle_navigator(self, checked: bool) -> None:
        self.navigator_panel.setVisible(bool(checked))
        if checked:
            self.navigator_panel.raise_()
            self.navigator_panel.refresh()

    def _toggle_canvas_only(self) -> None:
        self._canvas_only = not self._canvas_only
        for dock in (self.project_panel, self.layers_panel, self.properties_panel):
            dock.setVisible(not self._canvas_only)
        self.menuBar().setVisible(not self._canvas_only)
        self._toolbar.setVisible(not self._canvas_only)
        self.statusBar().setVisible(not self._canvas_only)

    def _dock_properties_beside_project(self) -> None:
        """Put Properties immediately right of the Project/Layers column (UI-01).

        UI-01 requires Project/Layers leftmost, Properties next to them and the
        canvas to the right of both; Properties must never default to the right
        edge of the window.
        """
        self.properties_panel.setFloating(False)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.properties_panel)
        self.splitDockWidget(self.project_panel, self.properties_panel,
                             Qt.Orientation.Horizontal)

    def _apply_default_layout(self) -> None:
        for dock in (self.project_panel, self.layers_panel, self.properties_panel):
            dock.setFloating(False)
            dock.setVisible(True)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.project_panel)
        self.splitDockWidget(self.project_panel, self.layers_panel, Qt.Orientation.Vertical)
        self._dock_properties_beside_project()
        self.resizeDocks([self.project_panel, self.layers_panel], [260, 260], Qt.Orientation.Vertical)
        self.resizeDocks([self.project_panel, self.properties_panel], [220, 300], Qt.Orientation.Horizontal)
        self.project_panel.setWindowTitle(self.tr("panel.project"))
        self.layers_panel.setWindowTitle(self.tr("panel.layers"))
        self.properties_panel.setWindowTitle(self.tr("panel.properties"))

    def _apply_preset(self, name: str) -> None:
        """Apply a built-in workspace preset (UI-04)."""
        presets = {
            "comsol": (True, True, True, "right"),
            "full": (True, True, True, "right"),
            "mesh": (True, False, True, "right"),
            "research": (True, False, True, "right"),
            "canvas": (False, False, False, "right"),
            "dual": (True, True, True, "float"),
        }
        project, layers, properties, where = presets.get(name, presets["full"])
        for dock in (self.project_panel, self.layers_panel, self.properties_panel):
            dock.setFloating(False)
            dock.setVisible(True)
        self.project_panel.setVisible(project)
        self.layers_panel.setVisible(layers)
        self.properties_panel.setVisible(properties)
        if project:
            self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.project_panel)
            if layers:
                self.splitDockWidget(self.project_panel, self.layers_panel,
                                     Qt.Orientation.Vertical)
        if properties and where == "right":
            self._dock_properties_beside_project()
        elif properties:
            self.properties_panel.setFloating(True)
            screens = QApplication.screens()
            if len(screens) > 1:
                self.properties_panel.move(screens[1].availableGeometry().topLeft()
                                           + QPoint(60, 60))
        self._canvas_only = name == "canvas"
        chrome = not self._canvas_only
        self.menuBar().setVisible(chrome)
        self._toolbar.setVisible(chrome)
        self.statusBar().setVisible(chrome)

    def _save_selection_set(self) -> None:
        refs = sorted(self.view.selection, key=lambda r: (r.kind, r.mesh_id, r.shape_id,
                                                          r.annotation_id, r.i, r.j))
        if not refs:
            self.view.statusMessage.emit(self.tr("No selection"))
            return
        name, ok = QInputDialog.getText(self, self.tr("action.selection_set_save"),
                                        self.tr("Selection set name"))
        if not ok or not name.strip():
            return
        layout = self.view.document
        self.view.begin_edit()
        layout.selection_sets = [s for s in layout.selection_sets if s.name != name.strip()]
        layout.selection_sets.append(SelectionSet(name=name.strip(), refs=refs))
        self.view.commit_edit(self.tr("Save selection set"))
        self._rebuild_selection_sets_menu()

    def _apply_selection_set(self, selection_set: SelectionSet) -> None:
        self.view.set_selection(selection_set.refs)
        self.view.zoom_to_selection()

    def _delete_selection_set(self, selection_set: SelectionSet) -> None:
        layout = self.view.document
        self.view.begin_edit()
        layout.selection_sets = [s for s in layout.selection_sets if s.id != selection_set.id]
        self.view.commit_edit(self.tr("Delete selection set"))
        self._rebuild_selection_sets_menu()

    def _rebuild_selection_sets_menu(self) -> None:
        menu = self._selection_sets_menu
        menu.clear()
        layout = self.view.document
        if layout is None:
            return
        for selection_set in layout.selection_sets:
            action = menu.addAction(selection_set.name)
            action.triggered.connect(
                lambda _c=False, s=selection_set: self._apply_selection_set(s))
        menu.addSeparator()
        delete = menu.addAction(self.tr("action.selection_set_delete"))
        delete.triggered.connect(
            lambda: self._delete_selection_set(layout.selection_sets[-1])
            if layout.selection_sets else None)

    # ------------------------------------------------------------------
    # highlight groups
    # ------------------------------------------------------------------
    def _group(self, group_id: str) -> HighlightGroup | None:
        layout = self.view.document
        if layout is None or not group_id:
            return None
        return next((g for g in layout.highlights if g.id == group_id), None)

    def _on_highlight_group_selected(self, group_id: str) -> None:
        """Selecting a group node puts the canvas into highlight picking."""
        self._active_highlight_group = group_id or ""
        tool = self.view.tools.tools.get("highlight")
        if group_id:
            if tool is not None:
                tool.group_id = group_id
            self.view.tools.set_tool("highlight")
            self.view.clear_selection()
        elif self.view.tools.active_name == "highlight":
            self.view.tools.set_tool("select")
        self.properties_panel.refresh(self.view.document, set(self.view.selection),
                                      self._active_highlight_group)

    def _new_highlight_group(self, shape_id: str = "") -> None:
        layout = self.view.document
        if layout is None:
            return
        manual = [g for g in layout.highlights if g.kind != "shape"]
        name = layout.unique_name(f"{self.tr('panel.highlight_group')} {len(manual) + 1}")
        group = HighlightGroup(name=name, kind="shape" if shape_id else "manual",
                               shape_id=shape_id)
        if shape_id:
            shape = layout.shape(shape_id)
            if shape is not None:
                group.name = layout.unique_name(f"{self.tr('panel.highlight_group')}：{shape.name}")
                group.color = shape.style.stroke_color
        self.view.begin_edit()
        layout.highlights.append(group)
        self.view.commit_edit("New highlight group")
        self._refresh_all()
        self._on_highlight_group_selected(group.id)

    def _on_highlight_action(self, action: str, group_id: str) -> None:
        group = self._group(group_id)
        if group is None:
            return
        layout = self.view.document
        if action == "toggle":
            self.view.begin_edit()
            group.visible = not group.visible
            self.view.commit_edit("Toggle highlight group")
        elif action == "colour":
            colour = QColorDialog.getColor(QColor(group.color), self,
                                           self.tr("action.highlight_colour"))
            if not colour.isValid():
                return
            self.view.begin_edit()
            group.color = colour.name()
            self.view.commit_edit("Highlight colour")
        elif action == "rename":
            name, ok = QInputDialog.getText(self, self.tr("action.highlight_rename"),
                                            self.tr("property.highlight_name"), text=group.name)
            if not ok or not name.strip():
                return
            self.view.begin_edit()
            group.name = layout.unique_name(name.strip())
            self.view.commit_edit("Rename highlight group")
        elif action == "clear":
            self.view.begin_edit()
            group.refs = []
            self.view.commit_edit("Clear highlight group")
        elif action == "delete":
            self.view.begin_edit()
            layout.highlights = [g for g in layout.highlights if g.id != group_id]
            self.view.commit_edit("Delete highlight group")
            if self._active_highlight_group == group_id:
                self._on_highlight_group_selected("")
        self._refresh_all()

    def _on_category_action(self, action: str, value: str) -> None:
        if action == "new_highlight":
            self._new_highlight_group()
        elif action == "disable_all_highlights":
            layout = self.view.document
            if layout is None or not layout.highlights:
                return
            self.view.begin_edit()
            for group in layout.highlights:
                group.visible = False
            self.view.commit_edit("Disable all highlights")
            self._refresh_all()
        elif action == "new_selection_set":
            self._save_selection_set()
        elif action == "new_shape":
            self.view.tools.set_tool(value)
        elif action == "new_annotation":
            self.view.tools.set_annotation_tool(value)
        elif action == "new_layout":
            self._new_layout()
        elif action == "export":
            self._export()

    def _on_shape_action(self, action: str, shape_id: str) -> None:
        if action == "new_highlight":
            self._new_highlight_group(shape_id)
            return
        layout = self.view.document
        shape = layout.shape(shape_id) if layout is not None else None
        if shape is None:
            return
        self.view.begin_edit()
        if action == "to_top":
            layout.shapes.remove(shape)
            layout.shapes.append(shape)
        elif action == "to_bottom":
            layout.shapes.remove(shape)
            layout.shapes.insert(0, shape)
        self.view.commit_edit("Reorder")
        self._refresh_all()

    def _on_selection_set_action(self, action: str, set_id: str) -> None:
        layout = self.view.document
        if layout is None:
            return
        target = next((s for s in layout.selection_sets if s.id == set_id), None)
        if target is None:
            return
        if action == "reselect":
            self._apply_selection_set(target)
        elif action == "delete":
            self.view.begin_edit()
            layout.selection_sets = [s for s in layout.selection_sets if s.id != set_id]
            self.view.commit_edit("Delete selection set")
            self._refresh_all()

    def _highlight_selection(self) -> None:
        layout = self.view.document
        if layout is None:
            return
        refs = sorted(
            self.view.selection,
            key=lambda r: (r.kind, r.mesh_id, r.shape_id, r.annotation_id, r.i, r.j),
        )
        if not refs:
            self.statusBar().showMessage(self.tr("status.nothing_selected"), 3000)
            return
        color = QColorDialog.getColor(
            QColor(self.settings.get("selection.highlight_color", "#FFC000")),
            self,
            self.tr("action.highlight_add"),
        )
        if not color.isValid():
            return
        self.settings.set("selection.highlight_color", color.name())
        self.view.begin_edit()
        group = HighlightGroup(
            name=layout.unique_name(f"{self.tr('highlight.name')} {len(layout.highlights) + 1}"),
            color=color.name(),
            refs=list(refs),
        )
        layout.highlights.append(group)
        self.view.commit_edit("Highlight selection")
        self._rebuild_highlight_menu()
        self.statusBar().showMessage(
            self.tr("status.highlight_added", count=len(refs)), 3000
        )

    def _clear_highlights(self) -> None:
        layout = self.view.document
        if layout is None or not layout.highlights:
            return
        self.view.begin_edit()
        layout.highlights.clear()
        self.view.commit_edit("Clear highlights")
        self._rebuild_highlight_menu()
        self.statusBar().showMessage(self.tr("status.highlight_cleared"), 3000)

    def _toggle_highlights(self) -> None:
        layout = self.view.document
        if layout is None or not layout.highlights:
            return
        visible = not any(group.visible for group in layout.highlights)
        for group in layout.highlights:
            group.visible = visible
        self.view.viewport().update()
        self._rebuild_highlight_menu()

    def _rebuild_highlight_menu(self) -> None:
        menu = self._highlight_menu
        menu.clear()
        layout = self.view.document
        menu.addAction(self._actions["action.highlight_add"])
        visible = bool(layout and any(g.visible for g in layout.highlights))
        toggle = menu.addAction(self.tr("action.highlight_hide" if visible else "action.highlight_show"))
        toggle.triggered.connect(self._toggle_highlights)
        menu.addAction(self._actions["action.highlight_clear"])
        if layout and layout.highlights:
            menu.addSeparator()
            for group in layout.highlights:
                label = f"{group.name} ({len(group.refs)})"
                if not group.visible:
                    label = f"○ {label}"
                entry = menu.addAction(label)
                entry.triggered.connect(
                    lambda _c=False, g=group: self._highlight_group_visibility(g))
                remove = menu.addAction(f"  {self.tr('action.highlight_delete')}: {group.name}")
                remove.triggered.connect(
                    lambda _c=False, g=group: self._delete_highlight_group(g))

    def _highlight_group_visibility(self, group: HighlightGroup) -> None:
        group.visible = not group.visible
        self.view.viewport().update()
        self._rebuild_highlight_menu()

    def _delete_highlight_group(self, group: HighlightGroup) -> None:
        layout = self.view.document
        if layout is None:
            return
        self.view.begin_edit()
        layout.highlights = [g for g in layout.highlights if g.id != group.id]
        self.view.commit_edit("Delete highlight")
        self._rebuild_highlight_menu()

    def _restore_workspace(self) -> None:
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
        palette = CommandPalette(list(self._actions.values()), self, favorites=favorites)

        def _remember(keys: list[str]) -> None:
            self.settings.set("general.command_favorites", list(keys))
            self.settings.save()

        palette.favoritesChanged.connect(_remember)
        palette.exec()

    def _show_shortcuts(self) -> None:
        lines = [
            "Ctrl+N  New project", "Ctrl+O  Open", "Ctrl+S  Save", "Ctrl+Shift+S  Save As",
            "Ctrl+E  Export", "Ctrl+Z / Ctrl+Y  Undo / Redo", "Ctrl+C/V/X/D  Copy/Paste/Cut/Duplicate",
            "Del  Delete", "Ctrl+A  Select all", "Esc  Deselect / cancel tool",
            "F  Zoom to fit", "Ctrl+Shift+F  Zoom to selection", "Tab  Canvas only",
            "Ctrl+Shift+R  Reset layout", "Ctrl+K  Command palette", "Ctrl+,  Settings",
            "1 / 2 / 3  Geometry / Grid / All selection filters", "G  Toggle snapping",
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
        QMessageBox.about(
            self, self.tr("action.about"),
            f"MeshSketch Studio {__version__}\n\n"
            "Technical sketch and mesh documentation for research and engineering.\n"
            "PySide6 · pure-Python geometry · JSON project format.",
        )

    # ------------------------------------------------------------------
    # state sync
    # ------------------------------------------------------------------
    def _on_document_changed(self, label: str = "") -> None:
        self._sync_layout()
        self._refresh_all()
        self.statusBar().showMessage(label, 2000)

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
        return f"{self.project.name}{marker} — MeshSketch Studio"

    def _update_objects_label(self) -> None:
        layout = self.view.document
        if layout is None:
            self.objects_label.setText("")
            return
        nodes = sum((mesh.nx + 1) * (mesh.ny + 1) for mesh in layout.meshes)
        cells = sum(mesh.nx * mesh.ny for mesh in layout.meshes)
        self.objects_label.setText(
            f"{len(layout.meshes)} meshes · {nodes} nodes · {cells} cells · "
            f"{len(layout.shapes)} shapes"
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

    # ------------------------------------------------------------------
    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if not self._maybe_save():
            event.ignore()
            return
        self._save_canvas_settings()
        self.save_workspace()
        event.accept()
