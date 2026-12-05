"""Single root graphics item: the whole document is painted by the renderer."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QGraphicsItem, QStyleOptionGraphicsItem, QWidget

if TYPE_CHECKING:  # pragma: no cover
    from .view import CanvasView


class DocumentItem(QGraphicsItem):
    def __init__(self, view: "CanvasView", rect: QRectF) -> None:
        super().__init__()
        self._view = view
        self._rect = QRectF(rect)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemUsesExtendedStyleOption, True)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setZValue(0)

    def set_rect(self, rect: QRectF) -> None:
        self.prepareGeometryChange()
        self._rect = QRectF(rect)
        self.update()

    def boundingRect(self) -> QRectF:  # noqa: N802
        return self._rect

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:  # noqa: N802
        view = self._view
        if view.document is None:
            return
        painter.setClipRect(option.exposedRect)
        view.renderer.state.y_up = True
        view.renderer.draw(
            painter,
            option.exposedRect,
            view.pixels_per_mm,
            export_mode=False,
            include_annotations=True,
            include_highlights=True,
            include_selection=True,
            draw_handles=True,
        )
