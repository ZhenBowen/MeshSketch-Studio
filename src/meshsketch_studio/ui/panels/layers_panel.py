"""Layers dock: stacking, visibility, locking and opacity."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...canvas.view import CanvasView
from ...core.document import Layout
from ...core.layers import Layer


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

        bar = QHBoxLayout()
        bar.setSpacing(2)
        self.add_button = QToolButton(container)
        self.add_button.setText("＋")
        self.add_button.setToolTip(tr("panel.add_layer"))
        self.add_button.clicked.connect(self._add_layer)
        bar.addWidget(self.add_button)
        self.remove_button = QToolButton(container)
        self.remove_button.setText("－")
        self.remove_button.setToolTip(tr("panel.remove_layer"))
        self.remove_button.clicked.connect(self._remove_layer)
        bar.addWidget(self.remove_button)
        self.up_button = QToolButton(container)
        self.up_button.setText("↑")
        self.up_button.setToolTip(tr("panel.layer_up"))
        self.up_button.clicked.connect(lambda: self._move_layer(+1))
        bar.addWidget(self.up_button)
        self.down_button = QToolButton(container)
        self.down_button.setText("↓")
        self.down_button.setToolTip(tr("panel.layer_down"))
        self.down_button.clicked.connect(lambda: self._move_layer(-1))
        bar.addWidget(self.down_button)
        bar.addStretch(1)
        root.addLayout(bar)

        self.list = QListWidget(container)
        self.list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.list.currentItemChanged.connect(self._on_current_changed)
        self.list.itemChanged.connect(self._on_item_changed)
        root.addWidget(self.list, 1)

        flags = QHBoxLayout()
        self.visible_check = QCheckBox(tr("property.visible"), container)
        self.visible_check.toggled.connect(self._on_visible_toggled)
        flags.addWidget(self.visible_check)
        self.locked_check = QCheckBox(tr("property.locked"), container)
        self.locked_check.toggled.connect(self._on_locked_toggled)
        flags.addWidget(self.locked_check)
        flags.addStretch(1)
        root.addLayout(flags)

        self.selectable_check = QCheckBox("Selectable / 可选中", container)
        self.selectable_check.toggled.connect(self._on_selectable_toggled)
        root.addWidget(self.selectable_check)
        self.export_check = QCheckBox("Export / 参与导出", container)
        self.export_check.toggled.connect(self._on_export_toggled)
        root.addWidget(self.export_check)

        opacity_row = QHBoxLayout()
        opacity_row.addWidget(QLabel(tr("panel.opacity"), container))
        self.opacity = QSlider(Qt.Orientation.Horizontal, container)
        self.opacity.setRange(0, 100)
        self.opacity.setValue(100)
        self.opacity.valueChanged.connect(self._on_opacity_changed)
        opacity_row.addWidget(self.opacity, 1)
        self.opacity_label = QLabel("100%", container)
        opacity_row.addWidget(self.opacity_label)
        root.addLayout(opacity_row)

        self.setWidget(container)
        self.setEnabled(False)

    # ------------------------------------------------------------------
    def refresh(self, layout: Layout | None) -> None:
        # A rebuild is normally triggered from a list item's own signal, so
        # the outer _commit refreshes once the handler has unwound.
        if self._committing:
            return
        self._layout = layout
        self._refreshing = True
        self.list.clear()
        if layout is None:
            self.setEnabled(False)
            self._refreshing = False
            return
        self.setEnabled(True)
        for layer in sorted(layout.layers, key=lambda item: item.order, reverse=True):
            item = QListWidgetItem(self._layer_label(layer))
            item.setData(Qt.ItemDataRole.UserRole, layer.id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if layer.visible else Qt.CheckState.Unchecked
            )
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)
        self._refreshing = False
        self._sync_controls()

    def _layer_label(self, layer: Layer) -> str:
        marks = []
        if layer.edit_locked:
            marks.append("🔒")
        if not layer.selectable:
            marks.append("∅")
        suffix = f"  {' '.join(marks)}" if marks else ""
        return f"{layer.name}{suffix}"

    def _current_layer(self) -> Layer | None:
        if self._layout is None:
            return None
        item = self.list.currentItem()
        if item is None:
            return None
        layer_id = item.data(Qt.ItemDataRole.UserRole)
        return self._layout.layer(layer_id)

    def _on_current_changed(self, _current, _previous) -> None:
        self._sync_controls()

    def _sync_controls(self) -> None:
        layer = self._current_layer()
        enabled = layer is not None
        for widget in (
            self.visible_check,
            self.locked_check,
            self.selectable_check,
            self.export_check,
            self.opacity,
            self.remove_button,
            self.up_button,
            self.down_button,
        ):
            widget.setEnabled(enabled)
        if layer is None:
            return
        self._refreshing = True
        self.visible_check.setChecked(layer.visible)
        self.locked_check.setChecked(layer.edit_locked)
        self.selectable_check.setChecked(layer.selectable)
        self.export_check.setChecked(layer.export_enabled)
        self.opacity.setValue(int(round(layer.opacity * 100)))
        self.opacity_label.setText(f"{self.opacity.value()}%")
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

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        if self._refreshing or self._layout is None:
            return
        layer = self._layout.layer(item.data(Qt.ItemDataRole.UserRole))
        if layer is None:
            return
        visible = item.checkState() == Qt.CheckState.Checked
        if visible == layer.visible:
            return
        self.view.begin_edit()
        layer.visible = visible
        self._commit("Layer visibility")

    def _on_visible_toggled(self, checked: bool) -> None:
        if self._refreshing:
            return
        layer = self._current_layer()
        if layer is None or layer.visible == checked:
            return
        self.view.begin_edit()
        layer.visible = checked
        self._commit("Layer visibility")

    def _on_locked_toggled(self, checked: bool) -> None:
        if self._refreshing:
            return
        layer = self._current_layer()
        if layer is None or layer.edit_locked == checked:
            return
        self.view.begin_edit()
        layer.edit_locked = checked
        self._commit("Layer lock")

    def _on_selectable_toggled(self, checked: bool) -> None:
        if self._refreshing:
            return
        layer = self._current_layer()
        if layer is None or layer.selectable == checked:
            return
        self.view.begin_edit()
        layer.selectable = checked
        self._commit("Layer selectable")

    def _on_export_toggled(self, checked: bool) -> None:
        if self._refreshing:
            return
        layer = self._current_layer()
        if layer is None or layer.export_enabled == checked:
            return
        self.view.begin_edit()
        layer.export_enabled = checked
        self._commit("Layer export")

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
        self.refresh(self._layout)
        self.view.viewport().update()

    def _remove_layer(self) -> None:
        if self._layout is None:
            return
        layer = self._current_layer()
        if layer is None:
            return
        if len(self._layout.layers) <= 1:
            self.view.statusMessage.emit(self.tr("message.last_layout"))
            return
        used = any(
            obj.layer_id == layer.id
            for obj in (
                list(self._layout.meshes)
                + list(self._layout.shapes)
                + list(self._layout.annotations)
            )
        )
        if used:
            self.view.statusMessage.emit(self.tr("message.layer_in_use"))
            return
        self.view.begin_edit()
        self._layout.layers.remove(layer)
        for index, item in enumerate(sorted(self._layout.layers, key=lambda ly: ly.order)):
            item.order = index
        self.view.commit_edit("Remove layer")
        self.refresh(self._layout)
        self.view.viewport().update()

    def _move_layer(self, direction: int) -> None:
        if self._layout is None:
            return
        layer = self._current_layer()
        if layer is None:
            return
        ordered = sorted(self._layout.layers, key=lambda item: item.order)
        index = ordered.index(layer)
        target = index + direction
        if not 0 <= target < len(ordered):
            return
        self.view.begin_edit()
        ordered[index], ordered[target] = ordered[target], ordered[index]
        for position, item in enumerate(ordered):
            item.order = position
        self._layout.layers = ordered
        self.view.commit_edit("Reorder layers")
        self.refresh(self._layout)
        self.view.viewport().update()

    def retranslate(self, tr) -> None:
        self.tr = tr
        self.setWindowTitle(tr("panel.layers"))
        self.visible_check.setText(tr("property.visible"))
        self.locked_check.setText(tr("property.locked"))
