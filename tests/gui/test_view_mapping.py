from __future__ import annotations

from PySide6.QtCore import QPointF

from meshsketch_studio.canvas.view import CanvasView
from meshsketch_studio.core.document import Document
from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2


def test_view_round_trip_preserves_world_point(qtbot) -> None:
    view = CanvasView({})
    qtbot.addWidget(view)
    view.resize(800, 600)
    layout = Document()
    layout.add_shape(Shape.from_world_rect(Vec2(-20, -30), Vec2(180, 120), "rect"))
    view.set_document(layout)
    view.show()
    view.zoom_to_fit()
    for point in (Vec2(-20, -30), Vec2(80, 45), Vec2(180, 120)):
        screen = view.mapFromScene(QPointF(point.x, point.y))
        back = view.mapToScene(screen)
        assert abs(back.x() - point.x) < 0.5
        assert abs(back.y() - point.y) < 0.5
    assert view.transform().m22() < 0
