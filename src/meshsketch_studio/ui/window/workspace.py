"""Main-window workspace behaviour."""

from __future__ import annotations

from PySide6.QtCore import QPoint
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication


class WorkspaceMixin:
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
    def _dock_left_column(self, layers: bool = True) -> None:
        """Project over Layers in the leftmost column, Properties beside them.

        The order of the two splits matters.  Project | Properties is split
        first and Project / Layers second, so Layers sits under Project alone.
        Splitting the other way round leaves Layers under the whole left
        area, spanning both columns.
        """
        self.project_panel.setFloating(False)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.project_panel)
        if layers:
            self.layers_panel.setFloating(False)
            self._dock_properties_beside_project()
            self.splitDockWidget(self.project_panel, self.layers_panel,
                                 Qt.Orientation.Vertical)
        else:
            self._dock_properties_beside_project()
    def _apply_default_layout(self) -> None:
        for dock in (self.project_panel, self.layers_panel, self.properties_panel):
            dock.setFloating(False)
            dock.setVisible(True)
        self._dock_left_column(layers=True)
        self.resizeDocks([self.project_panel, self.layers_panel], [330, 260], Qt.Orientation.Vertical)
        self.resizeDocks([self.project_panel, self.properties_panel], [260, 300], Qt.Orientation.Horizontal)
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
            self._dock_left_column(layers=layers)
        # Where Properties goes is decided after the left column is built:
        # _dock_left_column docks it beside Project, and a preset that wants
        # it floating has to float it afterwards.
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
