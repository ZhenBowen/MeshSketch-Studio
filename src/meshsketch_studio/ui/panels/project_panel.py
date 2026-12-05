"""Project tree dock: layouts, meshes, geometry and annotations."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDockWidget, QHBoxLayout, QMenu, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ...core.document import Layout, Project, Ref
from ...core.entities import Shape
from ...canvas.view import CanvasView


ROLE_REF = Qt.ItemDataRole.UserRole
ROLE_KIND = Qt.ItemDataRole.UserRole + 1


class ProjectPanel(QDockWidget):
    meshRequested = Signal()
    deleteRequested = Signal(object)
    zoomRequested = Signal()

    def __init__(self, view: CanvasView, tr, parent=None) -> None:
        super().__init__(tr("panel.project"), parent)
        self.view = view
        self.tr = tr
        self._project: Project | None = None
        self._refreshing = False
        self.setObjectName("ProjectDock")
        self.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )

        container = QWidget(self)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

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

        self.tree = QTreeWidget(container)
        self.tree.setHeaderHidden(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        layout.addWidget(self.tree, 1)
        self.setWidget(container)

    # ------------------------------------------------------------------
    def refresh(self, project: Project | None, active: Layout | None = None) -> None:
        self._project = project
        self._refreshing = True
        self.tree.clear()
        if project is None:
            self._refreshing = False
            return
        active = active or project.layouts[0] if project.layouts else None
        for layout in project.layouts:
            root = QTreeWidgetItem([layout.name])
            root.setData(0, ROLE_KIND, "layout")
            root.setData(0, ROLE_REF, layout.id)
            root.setExpanded(True)
            self.tree.addTopLevelItem(root)
            if active is not None and layout.id == active.id:
                font = root.font(0)
                font.setBold(True)
                root.setFont(0, font)

            meshes_item = QTreeWidgetItem([f"{self.tr('panel.mesh')} ({len(layout.meshes)})"])
            meshes_item.setData(0, ROLE_KIND, "group")
            root.addChild(meshes_item)
            meshes_item.setExpanded(True)
            for mesh in layout.meshes:
                item = QTreeWidgetItem([mesh.name])
                item.setData(0, ROLE_KIND, "ref")
                item.setData(0, ROLE_REF, Ref.mesh(mesh.id))
                if not mesh.visible:
                    item.setForeground(0, Qt.GlobalColor.gray)
                meshes_item.addChild(item)

            shapes_item = QTreeWidgetItem([f"{self.tr('panel.shape')} ({len(layout.shapes)})"])
            shapes_item.setData(0, ROLE_KIND, "group")
            root.addChild(shapes_item)
            shapes_item.setExpanded(True)
            for shape in layout.shapes:
                item = QTreeWidgetItem([shape.name])
                item.setData(0, ROLE_KIND, "ref")
                item.setData(0, ROLE_REF, Ref.shape(shape.id))
                if not shape.visible:
                    item.setForeground(0, Qt.GlobalColor.gray)
                shapes_item.addChild(item)

            ann_item = QTreeWidgetItem(
                [f"{self.tr('panel.annotation')} ({len(layout.annotations)})"]
            )
            ann_item.setData(0, ROLE_KIND, "group")
            root.addChild(ann_item)
            ann_item.setExpanded(False)
            for annotation in layout.annotations:
                label = annotation.text or annotation.kind
                item = QTreeWidgetItem([label])
                item.setData(0, ROLE_KIND, "ref")
                item.setData(0, ROLE_REF, Ref.annotation(annotation.id))
                ann_item.addChild(item)
        self._restore_selection()
        self._refreshing = False

    def _restore_selection(self) -> None:
        selected = self.view.selection
        if not selected:
            return
        self.tree.blockSignals(True)
        try:
            self._walk_select(self.tree.invisibleRootItem(), selected)
        finally:
            self.tree.blockSignals(False)

    def _walk_select(self, item: QTreeWidgetItem, selected: set[Ref]) -> None:
        for index in range(item.childCount()):
            child = item.child(index)
            ref = child.data(0, ROLE_REF)
            if isinstance(ref, Ref) and ref in selected:
                child.setSelected(True)
            self._walk_select(child, selected)

    # ------------------------------------------------------------------
    def _current_refs(self) -> list[Ref]:
        refs: list[Ref] = []
        for item in self.tree.selectedItems():
            ref = item.data(0, ROLE_REF)
            if isinstance(ref, Ref):
                refs.append(ref)
        return refs

    def _on_selection_changed(self) -> None:
        if self._refreshing:
            return
        refs = self._current_refs()
        if refs:
            self.view.set_selection(set(refs))

    def _on_double_click(self, item: QTreeWidgetItem, _column: int) -> None:
        ref = item.data(0, ROLE_REF)
        if isinstance(ref, Ref):
            self.view.set_selection({ref})
            self.zoomRequested.emit()

    def _delete_current(self) -> None:
        refs = self._current_refs()
        if refs:
            self.deleteRequested.emit(refs)

    def _context_menu(self, position) -> None:
        item = self.tree.itemAt(position)
        menu = QMenu(self)
        menu.addAction(self.tr("panel.add_mesh"), self.meshRequested.emit)
        refs = self._current_refs()
        if refs:
            menu.addSeparator()
            menu.addAction(self.tr("action.delete"), lambda: self.deleteRequested.emit(refs))
            if any(ref.kind == "shape" for ref in refs):
                menu.addAction(self.tr("action.to_top"), lambda: self._move_order(refs, True))
                menu.addAction(self.tr("action.to_bottom"), lambda: self._move_order(refs, False))
        menu.exec(self.tree.viewport().mapToGlobal(position))

    def _move_order(self, refs: list[Ref], to_top: bool) -> None:
        layout = self.view.document
        if layout is None:
            return
        shapes = [layout.shape(ref.shape_id) for ref in refs if ref.kind == "shape"]
        shapes = [shape for shape in shapes if shape is not None]
        if not shapes:
            return
        self.view.begin_edit()
        if to_top:
            for shape in shapes:
                layout.shapes.remove(shape)
                layout.shapes.append(shape)
        else:
            for shape in reversed(shapes):
                layout.shapes.remove(shape)
                layout.shapes.insert(0, shape)
        self.view.commit_edit("Reorder")
        self.view.viewport().update()

    def retranslate(self, tr) -> None:
        self.tr = tr
        self.setWindowTitle(tr("panel.project"))
        if self._project is not None:
            self.refresh(self._project)
