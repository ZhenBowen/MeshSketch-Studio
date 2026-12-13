"""Overview navigator with a clickable viewport rectangle."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QTransform
from PySide6.QtWidgets import QDockWidget, QWidget

from ...canvas.renderer import qcolor
from ...core.document import Layout


class NavigatorWidget(QWidget):
    """Miniature of the drawing with a draggable viewport indicator."""

    def __init__(self, view, parent=None, tr=None) -> None:
        super().__init__(parent)
        self.view = view
        self.tr = tr or (lambda text, **kwargs: text)
        self.setObjectName("NavigatorWidget")
        self.setMinimumSize(QSize(180, 120))
        self.setToolTip(self.tr("panel.navigator"))
        self._transform = QTransform()

    # ------------------------------------------------------------------
    def _bounds(self) -> tuple[float, float, float, float]:
        layout: Layout | None = self.view.document
        if layout is not None:
            bounds = layout.content_bounds(include_annotations=True)
            if bounds is not None:
                x0, y0, x1, y1 = bounds
                if x1 > x0 and y1 > y0:
                    pad = max(x1 - x0, y1 - y0) * 0.04
                    return (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
        return (0.0, 0.0, 100.0, 100.0)

    def _build_transform(self) -> QTransform:
        x0, y0, x1, y1 = self._bounds()
        width = max(self.width() - 8, 1)
        height = max(self.height() - 8, 1)
        scale = min(width / max(x1 - x0, 1e-9), height / max(y1 - y0, 1e-9))
        ox = 4 + (width - (x1 - x0) * scale) * 0.5
        oy = 4 + (height - (y1 - y0) * scale) * 0.5
        # world Y is up; widget Y is down.
        return QTransform(scale, 0.0, 0.0, -scale, ox, oy + (y1 - y0) * scale)

    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        layout: Layout | None = self.view.document
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#FFFFFF"))
        if layout is None:
            return
        transform = self._build_transform()
        self._transform = transform
        painter.save()
        painter.setTransform(transform)
        mesh_pen = QPen(QColor("#AEB9CA"), 0.0)
        mesh_pen.setCosmetic(True)
        shape_pen = QPen(QColor("#38506E"), 0.0)
        shape_pen.setCosmetic(True)
        for mesh in layout.meshes:
            if not mesh.visible:
                continue
            x0, y0, x1, y1 = mesh.bounding_box_world()
            painter.setPen(mesh_pen)
            painter.setBrush(QColor(220, 231, 243, 140))
            painter.drawRect(QRectF(x0, y0, x1 - x0, y1 - y0))
        for shape in layout.shapes:
            if not shape.visible:
                continue
            x0, y0, x1, y1 = shape.bounding_box()
            painter.setPen(shape_pen)
            painter.setBrush(QColor(190, 210, 235, 170))
            painter.drawRect(QRectF(x0, y0, x1 - x0, y1 - y0))
        painter.restore()
        # viewport rectangle in widget space
        scene_rect = self.view.mapToScene(self.view.viewport().rect()).boundingRect()
        rect = self._scene_rect_to_widget(scene_rect, transform)
        pen = QPen(qcolor("#2F80ED", 0.9), 1.2)
        painter.setPen(pen)
        painter.setBrush(QColor(47, 128, 237, 26))
        painter.drawRect(rect)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def _scene_rect_to_widget(self, scene_rect: QRectF, transform: QTransform) -> QRectF:
        top_left = transform.map(QPointF(scene_rect.left(), scene_rect.top()))
        bottom_right = transform.map(QPointF(scene_rect.right(), scene_rect.bottom()))
        return QRectF(top_left, bottom_right).normalized()

    # ------------------------------------------------------------------
    def _widget_to_scene(self, point: QPointF) -> QPointF:
        inverse, ok = self._build_transform().inverted()
        if not ok:
            return QPointF(0.0, 0.0)
        return inverse.map(point)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            point = self._widget_to_scene(event.position())
            self.view.centerOn(point.x(), point.y())
            self.view.viewport().update()
            self.update()


class NavigatorPanel(QDockWidget):
    """Dock wrapper around :class:`NavigatorWidget`."""

    def __init__(self, view, tr, parent=None) -> None:
        super().__init__(tr("panel.navigator"), parent)
        self.setObjectName("NavigatorDock")
        self.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea
            | Qt.DockWidgetArea.RightDockWidgetArea
        )
        self.widget = NavigatorWidget(view, self, tr)
        self.setWidget(self.widget)
        view.zoomChanged.connect(lambda _z: self.widget.update())
        view.documentChanged.connect(lambda _l: self.widget.update())
        view.documentReplaced.connect(self.widget.update)

    def refresh(self) -> None:
        self.widget.update()
