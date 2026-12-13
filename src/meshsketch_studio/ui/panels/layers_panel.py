"""Layers dock: one row per layer with its four independent switches.

Columns are 图层 / 显示 / 锁定 / 可选 / 导出, so every layer's state is visible
at a glance instead of only for the selected row.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSlider,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...canvas.view import CanvasView
from ...core.document import Layout
from ...core.layers import Layer
from ...services.naming import display_name

COLUMN_NAME = 0
COLUMN_VISIBLE = 1
COLUMN_LOCKED = 2
COLUMN_SELECTABLE = 3
COLUMN_EXPORT = 4

# column -> Layer attribute
COLUMN_ATTRS = {
    COLUMN_VISIBLE: "visible",
    COLUMN_LOCKED: "edit_locked",
    COLUMN_SELECTABLE: "selectable",
    COLUMN_EXPORT: "export_enabled",
}


class LayersPanel(QDockWidget):
    def __init__(self, view: CanvasView, tr, parent=None) -> None:
        super().__init__(tr("panel.layers"), parent)
        self.view = view
        self.tr = tr
        self._layout: Layout | None = None
        self._refreshing = False
        self._committing = False
        self.setObjectName("LayersDock")
        self.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )

        container = QWidget(self)
        root = QVBoxLayout(container)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        self.table = QTreeWidget(container)
        self.table.setColumnCount(5)
        self.table.setHeaderLabels([
            tr("panel.layer_name"), tr("panel.layer_visible"), tr("panel.layer_locked"),
            tr("panel.layer_selectable"), tr("panel.layer_export"),
        ])
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        self.table.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        header = self.table.header()
        # The last section stretches by default, which pushes the table wider
        # than the dock; the name column is the one that should take the
        # spare width.
        header.setStretchLastSection(False)
        header.setSectionResizeMode(COLUMN_NAME, QHeaderView.ResizeMode.Stretch)
        for column in (COLUMN_VISIBLE, COLUMN_LOCKED, COLUMN_SELECTABLE, COLUMN_EXPORT):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.currentItemChanged.connect(lambda *_: self._sync_controls())
        root.addWidget(self.table, 1)

        opacity_row = QHBoxLayout()
        opacity_row.addWidget(QLabel(tr("panel.opacity"), container))
        self.opacity = QSlider(Qt.Orientation.Horizontal, container)
        self.opacity.setRange(0, 100)
        self.opacity.valueChanged.connect(self._on_opacity_changed)
        opacity_row.addWidget(self.opacity, 1)
        self.opacity_label = QLabel("100%", container)
        opacity_row.addWidget(self.opacity_label)
        root.addLayout(opacity_row)

        buttons = QHBoxLayout()
        self.add_button = QPushButton(tr("panel.layer_add"), container)
        self.add_button.clicked.connect(self._add_layer)
        buttons.addWidget(self.add_button)
        self.remove_button = QPushButton(tr("panel.layer_remove"), container)
        self.remove_button.clicked.connect(self._remove_layer)
        buttons.addWidget(self.remove_button)
        root.addLayout(buttons)

        self.setWidget(container)

    # ------------------------------------------------------------------
    def refresh(self, layout: Layout | None) -> None:
        # A rebuild is normally triggered from an item's own signal, so the
        # outer _commit refreshes once the handler has unwound.
        if self._committing:
            return
        self._layout = layout
        self._refreshing = True
        self.table.clear()
        if layout is None:
            self.setEnabled(False)
            self._refreshing = False
            return
        self.setEnabled(True)
        for layer in sorted(layout.layers, key=lambda item: item.order, reverse=True):
            item = QTreeWidgetItem(self.table, [display_name(self.tr, layer.name), "", "", "", ""])
            item.setData(COLUMN_NAME, Qt.ItemDataRole.UserRole, layer.id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            for column, attr in COLUMN_ATTRS.items():
                item.setCheckState(
                    column,
                    Qt.CheckState.Checked if getattr(layer, attr) else Qt.CheckState.Unchecked,
                )
            if layer.edit_locked:
                item.setForeground(COLUMN_NAME, Qt.GlobalColor.gray)
        if self.table.topLevelItemCount():
            self.table.setCurrentItem(self.table.topLevelItem(0))
        self._refreshing = False
        self._sync_controls()

    def _current_layer(self) -> Layer | None:
        item = self.table.currentItem()
        if item is None or self._layout is None:
            return None
        layer_id = item.data(COLUMN_NAME, Qt.ItemDataRole.UserRole)
        return self._layout.layer(layer_id) if layer_id else None

    def _sync_controls(self) -> None:
        layer = self._current_layer()
        enabled = layer is not None
        self.opacity.setEnabled(enabled)
        self.remove_button.setEnabled(enabled)
        if layer is None:
            return
        self._refreshing = True
        try:
            self.opacity.setValue(int(round(layer.opacity * 100)))
            self.opacity_label.setText(f"{self.opacity.value()}%")
        finally:
            self._refreshing = False

    # ------------------------------------------------------------------
    def _commit(self, label: str) -> None:
        self._committing = True
        try:
            self.view.commit_edit(label)
            self.view.viewport().update()
        finally:
            self._committing = False
        self.refresh(self._layout)

    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._refreshing or column not in COLUMN_ATTRS:
            return
        layer_id = item.data(COLUMN_NAME, Qt.ItemDataRole.UserRole)
        if self._layout is None or not layer_id:
            return
        layer = self._layout.layer(layer_id)
        if layer is None:
            return
        attr = COLUMN_ATTRS[column]
        value = item.checkState(column) == Qt.CheckState.Checked
        if getattr(layer, attr) == value:
            return
        self.view.begin_edit()
        setattr(layer, attr, value)
        self._commit("Layer setting")

    def _on_opacity_changed(self, value: int) -> None:
        self.opacity_label.setText(f"{value}%")
        if self._refreshing:
            return
        layer = self._current_layer()
        if layer is None:
            return
        self.view.begin_edit()
        layer.opacity = value / 100.0
        self._commit("Layer opacity")

    # ------------------------------------------------------------------
    def _add_layer(self) -> None:
        if self._layout is None:
            return
        self.view.begin_edit()
        order = max((layer.order for layer in self._layout.layers), default=-1) + 1
        name = self._layout.unique_name(f"Layer {order + 1}")
        self._layout.layers.append(Layer(name=name, order=order))
        self.view.commit_edit("Add layer")
        self.view.viewport().update()
        self.refresh(self._layout)

    def _remove_layer(self) -> None:
        layer = self._current_layer()
        if layer is None or self._layout is None:
            return
        if len(self._layout.layers) <= 1:
            self.view.statusMessage.emit(self.tr("message.last_layer"))
            return
        self.view.begin_edit()
        self._layout.layers = [l for l in self._layout.layers if l.id != layer.id]
        fallback = self._layout.default_layer().id
        for obj in [*self._layout.meshes, *self._layout.shapes, *self._layout.annotations]:
            if obj.layer_id == layer.id:
                obj.layer_id = fallback
        self.view.commit_edit("Remove layer")
        self.view.viewport().update()
        self.refresh(self._layout)

    def retranslate(self, tr) -> None:
        self.tr = tr
        self.setWindowTitle(tr("panel.layers"))
        self.table.setHeaderLabels([
            tr("panel.layer_name"), tr("panel.layer_visible"), tr("panel.layer_locked"),
            tr("panel.layer_selectable"), tr("panel.layer_export"),
        ])
        self.add_button.setText(tr("panel.layer_add"))
        self.remove_button.setText(tr("panel.layer_remove"))
        if self._layout is not None:
            self.refresh(self._layout)
