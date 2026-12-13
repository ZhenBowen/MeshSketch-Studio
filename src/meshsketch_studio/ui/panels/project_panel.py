"""Project tree dock.

The tree mirrors the document: layouts contain meshes, components, highlight
groups, selection sets and annotations.  A highlight group owned by a shape
hangs under that shape's node.

Selecting a highlight group asks the window to switch the canvas into
highlight-picking mode for that group; selecting anything else switches back.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...canvas.view import CanvasView
from ...core.document import HighlightGroup, Layout, Project, Ref
from ...core.entities import Shape
from ...services.naming import display_name

ROLE_REF = Qt.ItemDataRole.UserRole
ROLE_KIND = Qt.ItemDataRole.UserRole + 1
ROLE_ID = Qt.ItemDataRole.UserRole + 2

# Node kinds used by the context menu.
KIND_LAYOUT = "layout"
KIND_CATEGORY = "category"
KIND_REF = "ref"
KIND_HIGHLIGHT = "highlight"

# Nothing collapses on its own: every category starts open, and a node only
# closes when the user clicks its arrow.


class GuidedTree(QTreeWidget):
    """A tree that draws a vertical guide line under every parent's arrow.

    The stock widget draws only the expand arrows, which leaves it hard to see
    which nodes belong together.  Each row gets one thin line per ancestor, in
    the column of that ancestor's own arrow, so the line starts directly below
    the arrow and runs down the whole subtree it opens.
    """

    GUIDE_COLOR = "#B8C4D2"

    def drawBranches(self, painter, rect, index) -> None:  # noqa: N802 - Qt naming
        super().drawBranches(painter, rect, index)
        indent = self.indentation()
        if indent <= 0 or not index.isValid():
            return
        # Depth: top-level rows are 0, their children 1, and so on.  Walking
        # up from the row ends at the invisible root, whose own parent is
        # invalid.
        depth = 0
        node = index
        while node.parent().isValid():
            depth += 1
            node = node.parent()
        if depth == 0:
            return
        painter.save()
        pen = QPen(QColor(self.GUIDE_COLOR))
        pen.setWidth(1)
        painter.setPen(pen)
        for level in range(depth):
            # A row at depth d has its own arrow in column d * indent; the
            # ancestors' arrows are in the columns to the left of it.
            line_x = rect.left() + (level + 0.5) * indent
            painter.drawLine(QPointF(line_x, rect.top()), QPointF(line_x, rect.bottom()))
        painter.restore()


class ProjectPanel(QDockWidget):
    meshRequested = Signal()
    deleteRequested = Signal(object)
    zoomRequested = Signal()
    highlightGroupSelected = Signal(str)
    highlightAction = Signal(str, str)      # (action, group id)
    selectionSetAction = Signal(str, str)   # (action, set id)
    shapeAction = Signal(str, str)          # (action, shape id)
    stackAction = Signal(str, str)          # (up | down | top | bottom, "<kind>:<id>")
    categoryAction = Signal(str, str)       # (action, category)

    def __init__(self, view: CanvasView, tr, parent=None) -> None:
        super().__init__(tr("panel.project"), parent)
        self.view = view
        self.tr = tr
        self._project: Project | None = None
        self._refreshing = False
        # The highlight group whose node should look selected after a rebuild.
        self._active_group_id = ""
        # True while this panel is driving the selection; rebuilding the tree
        # from inside its own selection handler would delete the item that is
        # currently emitting the signal.
        self._selecting = False
        # What the user had open before a search forced nodes open.
        self._pre_filter_expansion: dict[str, bool] | None = None
        self.setObjectName("ProjectDock")
        self.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )

        container = QWidget(self)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        self.search = QLineEdit(container)
        self.search.setPlaceholderText(tr("panel.search_placeholder"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._apply_filter)
        layout.addWidget(self.search)

        bar = QHBoxLayout()
        bar.setSpacing(2)
        self.add_button = QToolButton(container)
        self.add_button.setText("＋")
        self.add_button.setToolTip(tr("panel.add_mesh"))
        self.add_button.clicked.connect(self.meshRequested)
        bar.addWidget(self.add_button)
        self.delete_button = QToolButton(container)
        self.delete_button.setText("－")
        self.delete_button.setToolTip(tr("action.delete"))
        self.delete_button.clicked.connect(self._delete_current)
        bar.addWidget(self.delete_button)
        bar.addStretch(1)
        layout.addLayout(bar)

        self.tree = GuidedTree(container)
        self.tree.setHeaderHidden(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setIndentation(24)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        layout.addWidget(self.tree, 1)
        self.setWidget(container)

    # ------------------------------------------------------------------
    # building
    # ------------------------------------------------------------------
    def refresh(self, project: Project | None, active: Layout | None = None) -> None:
        if self._selecting:
            return
        self._project = project
        self._refreshing = True
        # The tree is rebuilt from scratch, so what the user had opened has to
        # be read off the old items first and put back afterwards.
        expanded = self._capture_expansion()
        self.tree.clear()
        if project is None:
            self._refreshing = False
            return
        active = active or (project.layouts[0] if project.layouts else None)
        for layout in project.layouts:
            root = QTreeWidgetItem([display_name(self.tr, layout.name)])
            root.setData(0, ROLE_KIND, KIND_LAYOUT)
            root.setData(0, ROLE_ID, layout.id)
            self.tree.addTopLevelItem(root)
            if active is not None and layout.id == active.id:
                font = root.font(0)
                font.setBold(True)
                root.setFont(0, font)

            meshes = self._add_category(root, "meshes", self.tr("panel.meshes"), len(layout.meshes))
            for mesh in layout.meshes:
                item = self._leaf(meshes, display_name(self.tr, mesh.name),
                                  KIND_REF, Ref.mesh(mesh.id))
                if not mesh.visible:
                    item.setForeground(0, Qt.GlobalColor.gray)

            components = self._add_category(
                root, "components", self.tr("panel.components"), len(layout.shapes)
            )
            for shape in layout.shapes:
                item = self._leaf(components, display_name(self.tr, shape.name),
                                  KIND_REF, Ref.shape(shape.id))
                if not shape.visible:
                    item.setForeground(0, Qt.GlobalColor.gray)
                for group in layout.highlights:
                    if group.kind == "shape" and group.shape_id == shape.id:
                        self._highlight_leaf(item, group)

            manual = [g for g in layout.highlights if g.kind != "shape"]
            highlights = self._add_category(
                root, "highlights", self.tr("panel.highlight_groups"), len(manual)
            )
            for group in manual:
                self._highlight_leaf(highlights, group)

            sets = self._add_category(
                root, "selection_sets", self.tr("panel.selection_sets"),
                len(layout.selection_sets),
            )
            for selection_set in layout.selection_sets:
                item = QTreeWidgetItem([display_name(self.tr, selection_set.name)])
                item.setData(0, ROLE_KIND, KIND_CATEGORY)
                item.setData(0, ROLE_ID, selection_set.id)
                sets.addChild(item)

            annotations = self._add_category(
                root, "annotations", self.tr("panel.annotations"), len(layout.annotations)
            )
            for annotation in layout.annotations:
                label = annotation.text or self.tr(f"annotation.kind.{annotation.kind}")
                self._leaf(annotations, label, KIND_REF, Ref.annotation(annotation.id))

        self._apply_expansion(expanded)
        self._restore_selection()
        self._refreshing = False
        self._apply_filter(self.search.text())

    # ------------------------------------------------------------------
    # expansion state
    # ------------------------------------------------------------------
    @staticmethod
    def _node_key(item: QTreeWidgetItem, layout_id: str) -> str:
        """A stable name for a node, so its open/closed state survives a rebuild."""
        kind = item.data(0, ROLE_KIND)
        if kind == KIND_REF:
            ref = item.data(0, ROLE_REF)
            return (f"{layout_id}/ref:{ref.kind}:{ref.mesh_id}:{ref.shape_id}:"
                    f"{ref.annotation_id}:{ref.i}:{ref.j}")
        return f"{layout_id}/{kind}:{item.data(0, ROLE_ID)}"

    def _capture_expansion(self) -> dict[str, bool]:
        state: dict[str, bool] = {}
        for index in range(self.tree.topLevelItemCount()):
            root = self.tree.topLevelItem(index)
            layout_id = str(root.data(0, ROLE_ID) or "")
            state[f"{layout_id}/{KIND_LAYOUT}:{layout_id}"] = root.isExpanded()
            self._capture_item(root, layout_id, state)
        return state

    def _capture_item(self, parent: QTreeWidgetItem, layout_id: str,
                      state: dict[str, bool]) -> None:
        for index in range(parent.childCount()):
            child = parent.child(index)
            # Only nodes that have something to open are recorded.  A node
            # that was a leaf has no state, so when it gains a child (a shape
            # gets a highlight group) it starts open instead of staying shut.
            if child.childCount() > 0:
                state[self._node_key(child, layout_id)] = child.isExpanded()
            self._capture_item(child, layout_id, state)

    @staticmethod
    def _default_expanded(item: QTreeWidgetItem) -> bool:
        """Whether a node the user has not touched starts open.

        Layouts and categories always start open, also while they are still
        empty: an empty category that started closed would be remembered as
        "the user closed it" and stay closed once it got its first object.
        Any other node (a shape with a highlight group under it) starts open
        when it has children.
        """
        if item.data(0, ROLE_KIND) in (KIND_LAYOUT, KIND_CATEGORY):
            return True
        return item.childCount() > 0

    def _apply_expansion(self, state: dict[str, bool]) -> None:
        """Restore the recorded state; nodes that are new keep their default.

        Expansion has to be set here, after every item is attached: calling
        ``setExpanded`` on an item that is not in the tree yet is silently
        ignored, which is why a rebuilt tree used to come back fully collapsed.
        """
        for index in range(self.tree.topLevelItemCount()):
            root = self.tree.topLevelItem(index)
            layout_id = str(root.data(0, ROLE_ID) or "")
            key = f"{layout_id}/{KIND_LAYOUT}:{layout_id}"
            root.setExpanded(state.get(key, True))
            self._apply_item(root, layout_id, state)

    def _apply_item(self, parent: QTreeWidgetItem, layout_id: str,
                    state: dict[str, bool]) -> None:
        for index in range(parent.childCount()):
            child = parent.child(index)
            key = self._node_key(child, layout_id)
            child.setExpanded(state[key] if key in state else self._default_expanded(child))
            self._apply_item(child, layout_id, state)

    def _add_category(self, root: QTreeWidgetItem, key: str, title: str,
                      count: int) -> QTreeWidgetItem:
        item = QTreeWidgetItem([f"{title} ({count})"])
        item.setData(0, ROLE_KIND, KIND_CATEGORY)
        item.setData(0, ROLE_ID, key)
        root.addChild(item)
        return item

    def _leaf(self, parent: QTreeWidgetItem, label: str, kind: str,
              ref: Ref | None = None) -> QTreeWidgetItem:
        item = QTreeWidgetItem([label])
        item.setData(0, ROLE_KIND, kind)
        if ref is not None:
            item.setData(0, ROLE_REF, ref)
        parent.addChild(item)
        return item

    def _highlight_leaf(self, parent: QTreeWidgetItem, group: HighlightGroup) -> QTreeWidgetItem:
        item = QTreeWidgetItem([display_name(self.tr, group.name)])
        item.setData(0, ROLE_KIND, KIND_HIGHLIGHT)
        item.setData(0, ROLE_ID, group.id)
        item.setToolTip(0, f"{len(group.refs)}")
        if not group.visible:
            item.setForeground(0, Qt.GlobalColor.gray)
        parent.addChild(item)
        return item

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().lower()
        if needle and self._pre_filter_expansion is None:
            # A search opens every branch that holds a match.  Remember what
            # the user had open, so clearing the search puts it back.
            self._pre_filter_expansion = self._capture_expansion()
        for index in range(self.tree.topLevelItemCount()):
            self._filter_item(self.tree.topLevelItem(index), needle)
        if not needle and self._pre_filter_expansion is not None:
            state, self._pre_filter_expansion = self._pre_filter_expansion, None
            self._apply_expansion(state)

    def _filter_item(self, item: QTreeWidgetItem, needle: str) -> bool:
        if not needle:
            item.setHidden(False)
            for i in range(item.childCount()):
                self._filter_item(item.child(i), needle)
            return True
        matched = needle in item.text(0).lower()
        child_matched = False
        for i in range(item.childCount()):
            if self._filter_item(item.child(i), needle):
                child_matched = True
        visible = matched or child_matched
        item.setHidden(not visible)
        if child_matched:
            item.setExpanded(True)
        return visible

    # ------------------------------------------------------------------
    # selection
    # ------------------------------------------------------------------
    def set_active_highlight_group(self, group_id: str) -> None:
        """Remember which highlight group node must stay selected."""
        self._active_group_id = group_id or ""

    def _restore_selection(self) -> None:
        selected = self.view.selection
        if not selected and not self._active_group_id:
            return
        self.tree.blockSignals(True)
        try:
            if selected:
                self._walk_select(self.tree.invisibleRootItem(), selected)
            if self._active_group_id:
                node = self._find_highlight_node(self.tree.invisibleRootItem())
                if node is not None:
                    node.setSelected(True)
        finally:
            self.tree.blockSignals(False)

    def _find_highlight_node(self, item: QTreeWidgetItem) -> QTreeWidgetItem | None:
        for index in range(item.childCount()):
            child = item.child(index)
            if (child.data(0, ROLE_KIND) == KIND_HIGHLIGHT
                    and str(child.data(0, ROLE_ID)) == self._active_group_id):
                return child
            found = self._find_highlight_node(child)
            if found is not None:
                return found
        return None

    def _walk_select(self, item: QTreeWidgetItem, selected: set[Ref]) -> None:
        for index in range(item.childCount()):
            child = item.child(index)
            ref = child.data(0, ROLE_REF)
            if isinstance(ref, Ref) and ref in selected:
                child.setSelected(True)
            self._walk_select(child, selected)

    def _current_refs(self) -> list[Ref]:
        refs: list[Ref] = []
        for item in self.tree.selectedItems():
            ref = item.data(0, ROLE_REF)
            if isinstance(ref, Ref):
                refs.append(ref)
        return refs

    def _current_item(self) -> QTreeWidgetItem | None:
        items = self.tree.selectedItems()
        return items[0] if len(items) == 1 else None

    def _on_selection_changed(self) -> None:
        if self._refreshing or self._selecting:
            return
        self._selecting = True
        try:
            item = self._current_item()
            if item is not None and item.data(0, ROLE_KIND) == KIND_HIGHLIGHT:
                self.highlightGroupSelected.emit(str(item.data(0, ROLE_ID)))
                return
            self.highlightGroupSelected.emit("")
            refs = self._current_refs()
            if refs:
                self.view.set_selection(set(refs))
        finally:
            self._selecting = False

    def _on_double_click(self, item: QTreeWidgetItem, _column: int) -> None:
        ref = item.data(0, ROLE_REF)
        if isinstance(ref, Ref):
            self._selecting = True
            try:
                self.view.set_selection({ref})
            finally:
                self._selecting = False
            self.zoomRequested.emit()

    def _delete_current(self) -> None:
        refs = self._current_refs()
        if refs:
            self.deleteRequested.emit(refs)

    # ------------------------------------------------------------------
    # context menu
    # ------------------------------------------------------------------
    def _context_menu(self, position) -> None:
        item = self.tree.itemAt(position)
        menu = self._build_context_menu(item)
        if menu is not None and not menu.isEmpty():
            menu.exec(self.tree.viewport().mapToGlobal(position))

    def _build_context_menu(self, item: QTreeWidgetItem | None) -> QMenu | None:
        """The menu for one node, without showing it."""
        if item is None:
            return None
        menu = QMenu(self)
        kind = item.data(0, ROLE_KIND)
        node_id = str(item.data(0, ROLE_ID) or "")

        if kind == KIND_LAYOUT:
            menu.addAction(self.tr("action.export"), lambda: self.categoryAction.emit("export", node_id))
            menu.addAction(self.tr("action.new_layout"), lambda: self.categoryAction.emit("new_layout", node_id))
        elif kind == KIND_HIGHLIGHT:
            group_id = node_id
            group = self._group(group_id)
            if group is not None and group.kind == "shape":
                menu.addAction(self.tr("action.highlight_enable" if not group.visible
                                       else "action.highlight_disable"),
                               lambda: self.highlightAction.emit("toggle", group_id))
            else:
                menu.addAction(self.tr("action.highlight_enable" if group is None or not group.visible
                                       else "action.highlight_disable"),
                               lambda: self.highlightAction.emit("toggle", group_id))
            menu.addAction(self.tr("action.highlight_colour"),
                           lambda: self.highlightAction.emit("colour", group_id))
            menu.addAction(self.tr("action.highlight_rename"),
                           lambda: self.highlightAction.emit("rename", group_id))
            if group is not None and group.kind != "shape":
                menu.addAction(self.tr("action.highlight_clear"),
                               lambda: self.highlightAction.emit("clear", group_id))
            menu.addSeparator()
            self._add_stack_actions(menu, f"highlight:{group_id}")
            menu.addSeparator()
            menu.addAction(self.tr("action.highlight_delete"),
                           lambda: self.highlightAction.emit("delete", group_id))
        elif kind == KIND_CATEGORY:
            if node_id == "meshes":
                menu.addAction(self.tr("panel.add_mesh"), self.meshRequested.emit)
            elif node_id == "components":
                for key in ("rect", "square", "circle", "ellipse", "triangle",
                            "line", "polyline", "polygon", "arc", "point"):
                    menu.addAction(self.tr(f"shape.{key}"),
                                   lambda _c=False, k=key: self.categoryAction.emit("new_shape", k))
            elif node_id == "highlights":
                menu.addAction(self.tr("action.highlight_new"),
                               lambda: self.categoryAction.emit("new_highlight", ""))
                menu.addAction(self.tr("action.highlight_disable_all"),
                               lambda: self.categoryAction.emit("disable_all_highlights", ""))
            elif node_id == "selection_sets":
                menu.addAction(self.tr("action.selection_set_from_current"),
                               lambda: self.categoryAction.emit("new_selection_set", ""))
            elif node_id == "annotations":
                for key in ("text", "arrow", "dimension", "numbering", "magnifier"):
                    menu.addAction(self.tr(f"action.annotation.{key}"),
                                   lambda _c=False, k=key: self.categoryAction.emit("new_annotation", k))
            else:
                menu.addAction(self.tr("action.selection_set_reselect"),
                               lambda: self.selectionSetAction.emit("reselect", node_id))
                menu.addAction(self.tr("action.delete"),
                               lambda: self.selectionSetAction.emit("delete", node_id))
        elif kind == KIND_REF:
            ref = item.data(0, ROLE_REF)
            if isinstance(ref, Ref):
                if ref.kind == "shape":
                    menu.addAction(self.tr("action.highlight_new"),
                                   lambda: self.shapeAction.emit("new_highlight", ref.shape_id))
                    menu.addSeparator()
                self._add_stack_actions(menu, self._stack_key(ref))
                menu.addSeparator()
                menu.addAction(self.tr("action.delete"),
                               lambda: self.deleteRequested.emit([ref]))

        return menu

    @staticmethod
    def _stack_key(ref: Ref) -> str:
        """The stacking-order key of the object a node stands for."""
        if ref.kind == "shape":
            return f"shape:{ref.shape_id}"
        if ref.kind == "annotation":
            return f"annotation:{ref.annotation_id}"
        return f"mesh:{ref.mesh_id}"

    def _add_stack_actions(self, menu: QMenu, key: str) -> None:
        """The four stacking commands for one object, lowest step first."""
        for action, name in (("up", "action.stack_up"), ("down", "action.stack_down"),
                             ("top", "action.stack_top"), ("bottom", "action.stack_bottom")):
            menu.addAction(
                self.tr(name),
                lambda _checked=False, a=action, k=key: self.stackAction.emit(a, k),
            )

    def _group(self, group_id: str) -> HighlightGroup | None:
        document = self.view.document
        if document is None:
            return None
        return next((g for g in document.highlights if g.id == group_id), None)

    def retranslate(self, tr) -> None:
        self.tr = tr
        self.setWindowTitle(tr("panel.project"))
        self.search.setPlaceholderText(tr("panel.search_placeholder"))
        if self._project is not None:
            self.refresh(self._project)
