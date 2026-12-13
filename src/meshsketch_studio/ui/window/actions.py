"""Main-window actions behaviour."""

from __future__ import annotations

from ...services.naming import display_name

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtGui import QActionGroup
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QComboBox
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QStatusBar
from PySide6.QtWidgets import QToolBar


class ActionsMixin:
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
        # (menu entry, preset in core.style.SHAPE_PRESETS)
        for entry, preset in (("sketch", "sketch"), ("solid", "solid"), ("outline", "hollow")):
            act(f"action.style_preset.{entry}",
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
        # Give the tab bar its own row instead of sharing the main toolbar's.
        self.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)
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
                tabs.addTab(display_name(self.tr, layout.name))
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
        # A narrow button has no room for the theme's 12 px side padding; the
        # sign would be clipped away and the button would look empty.
        self.zoom_out_button.setProperty("compact", True)
        self.zoom_out_button.clicked.connect(self.view.zoom_out)
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal, bar)
        self.zoom_slider.setFixedWidth(130)
        self.zoom_slider.setRange(0, 1000)
        self.zoom_slider.valueChanged.connect(self._on_zoom_slider)
        self.zoom_in_button = QPushButton("+", bar)
        self.zoom_in_button.setFixedWidth(26)
        self.zoom_in_button.setProperty("compact", True)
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
        self.view.tr = tr
        self.project_panel.setWindowTitle(tr("panel.project"))
        self.layers_panel.setWindowTitle(tr("panel.layers"))
        self.properties_panel.setWindowTitle(tr("panel.properties"))
        if hasattr(self, "navigator_panel"):
            self.navigator_panel.setWindowTitle(tr("panel.navigator"))
        self._rebuild_layouts_menu()
        self._rebuild_layout_tabs()
        self._rebuild_selection_sets_menu()
        if getattr(self, "_highlight_menu", None) is not None:
            self._highlight_menu.setTitle(tr("menu.highlight"))
        self._rebuild_highlight_menu()
        self._update_objects_label()
