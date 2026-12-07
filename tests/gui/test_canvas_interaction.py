from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from meshsketch_studio.canvas.view import CanvasView
from meshsketch_studio.core.document import Document
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.core.mesh import Mesh


@pytest.fixture()
def view(qtbot):
    canvas = CanvasView(
        {
            "show_grid": True,
            "grid_spacing_mm": 20.0,
            "snap_enabled": False,
            "snap_threshold_px": 8.0,
            "snap_angle_deg": 15.0,
            "pick_tolerance_px": 6.0,
            "snap_to_grid": False,
            "snap_to_objects": False,
            "show_axes": True,
        }
    )
    qtbot.addWidget(canvas)
    canvas.resize(800, 600)
    canvas.show()
    qtbot.waitExposed(canvas)
    document = Document()
    document.add_mesh(Mesh(nx=20, ny=15, dx=20.0, dy=20.0))
    canvas.set_document(document)
    canvas.zoom_to_fit()
    return canvas


def _send(view: CanvasView, kind: str, world: Vec2, buttons=Qt.MouseButton.NoButton,
          modifiers=Qt.KeyboardModifier.NoModifier) -> None:
    pos = view.mapFromScene(QPointF(world.x, world.y))
    event = QMouseEvent(
        QEvent.Type.MouseButtonPress if kind == "press" else
        QEvent.Type.MouseMove if kind == "move" else
        QEvent.Type.MouseButtonRelease,
        QPointF(pos),
        QPointF(view.viewport().mapToGlobal(pos)),
        Qt.MouseButton.LeftButton,
        buttons,
        modifiers,
    )
    QApplication.sendEvent(view.viewport(), event)


def _click(view: CanvasView, world: Vec2, modifiers=Qt.KeyboardModifier.NoModifier) -> None:
    _send(view, "press", world, Qt.MouseButton.LeftButton, modifiers)
    _send(view, "release", world, Qt.MouseButton.NoButton, modifiers)


def _drag(view: CanvasView, start: Vec2, end: Vec2) -> None:
    _send(view, "press", start, Qt.MouseButton.LeftButton)
    _send(view, "move", end, Qt.MouseButton.LeftButton)
    _send(view, "release", end)


def test_create_rect_tool(view) -> None:
    view.tools.set_tool("rect")
    _drag(view, Vec2(40, 40), Vec2(140, 100))
    document = view.document
    assert len(document.shapes) == 1
    shape = document.shapes[0]
    assert shape.bounding_box() == pytest.approx((40, 40, 140, 100), abs=0.5)
    assert view.tools.active_name == "select"
    assert view.undo_stack.undo_label.startswith("Create")


def test_move_selected_shape_and_undo(view) -> None:
    view.tools.set_tool("rect")
    _drag(view, Vec2(40, 40), Vec2(140, 100))
    view.tools.set_tool("select")
    shape = view.document.shapes[0]
    before = shape.bounding_box()
    _drag(view, Vec2(90, 70), Vec2(120, 90))
    after = shape.bounding_box()
    assert after[0] > before[0]
    assert after[3] > before[3]
    view.undo()
    assert view.document.shapes[0].bounding_box() == pytest.approx(before, abs=1e-6)


def test_rubber_band_selects(view) -> None:
    view.tools.set_tool("rect")
    _drag(view, Vec2(40, 40), Vec2(80, 70))
    view.tools.set_tool("select")
    _drag(view, Vec2(10, 10), Vec2(120, 100))
    assert view.selection
    assert any(ref.kind == "shape" for ref in view.selection)


def test_hover_does_not_require_shape_fill_click(view) -> None:
    view.tools.set_tool("rect")
    _drag(view, Vec2(0, 0), Vec2(400, 300))
    view.tools.set_tool("select")
    _send(view, "move", Vec2(100, 100))
    # Opaque shape must still allow the grid node underneath to be hovered
    # when the grid filter is active.
    view.settings["selection_filters"] = {"grid": {"node": True}, "geo": {"object": False}}
    _send(view, "move", Vec2(100, 100))
    assert view.hover is None or view.hover.kind in ("node", "hedge", "vedge", "cell")


def test_selection_handle_starts_resize(view) -> None:
    view.tools.set_tool("rect")
    _drag(view, Vec2(40, 40), Vec2(140, 100))
    view.tools.set_tool("select")
    from meshsketch_studio.canvas.tools.transform import handle_points

    bounds = view.selection_bounds()
    assert bounds is not None
    handle = handle_points(bounds)["br"]
    _send(view, "press", handle, Qt.MouseButton.LeftButton)
    assert view.tools.active_name == "resize"
    _send(view, "move", handle + Vec2(20, 10), Qt.MouseButton.LeftButton)
    _send(view, "release", handle + Vec2(20, 10))
    assert view.tools.active_name == "select"
    box = view.document.shapes[0].bounding_box()
    assert box[2] > 140
    assert box[3] > 100


def test_annotation_tools_create_objects(view) -> None:
    view.tools.set_annotation_tool("text")
    _send(view, "press", Vec2(30, 40), Qt.MouseButton.LeftButton)
    assert [a.kind for a in view.document.annotations] == ["text"]

    for kind in ("arrow", "dimension", "magnifier"):
        view.tools.set_annotation_tool(kind)
        _drag(view, Vec2(50, 50), Vec2(120, 100))
    view.tools.set_annotation_tool("numbering")
    _send(view, "press", Vec2(70, 70), Qt.MouseButton.LeftButton)

    kinds = [a.kind for a in view.document.annotations]
    assert kinds == ["text", "arrow", "dimension", "magnifier", "numbering"]
    assert view.undo_stack.count == 5


def test_ctrl_click_adds_and_removes_from_selection(view) -> None:
    """VIEW-02: Ctrl+left click adds/removes; a plain click replaces."""
    view.tools.set_tool("rect")
    _drag(view, Vec2(40, 40), Vec2(80, 70))
    view.tools.set_tool("rect")
    _drag(view, Vec2(120, 40), Vec2(160, 70))
    view.tools.set_tool("select")

    _click(view, Vec2(60, 55))
    assert len([r for r in view.selection if r.kind == "shape"]) == 1

    _click(view, Vec2(140, 55), Qt.KeyboardModifier.ControlModifier)
    assert len([r for r in view.selection if r.kind == "shape"]) == 2

    _click(view, Vec2(140, 55), Qt.KeyboardModifier.ControlModifier)
    assert len([r for r in view.selection if r.kind == "shape"]) == 1


def test_plain_click_replaces_selection(view) -> None:
    view.tools.set_tool("rect")
    _drag(view, Vec2(40, 40), Vec2(80, 70))
    view.tools.set_tool("rect")
    _drag(view, Vec2(120, 40), Vec2(160, 70))
    view.tools.set_tool("select")

    _click(view, Vec2(60, 55))
    _click(view, Vec2(140, 55))
    assert len([r for r in view.selection if r.kind == "shape"]) == 1


def test_ctrl_drag_box_extends_selection(view) -> None:
    view.tools.set_tool("rect")
    _drag(view, Vec2(40, 40), Vec2(80, 70))
    view.tools.set_tool("rect")
    _drag(view, Vec2(200, 200), Vec2(240, 230))
    view.tools.set_tool("select")

    _click(view, Vec2(60, 55))
    ctrl = Qt.KeyboardModifier.ControlModifier
    _send(view, "press", Vec2(190, 190), Qt.MouseButton.LeftButton, ctrl)
    _send(view, "move", Vec2(250, 240), Qt.MouseButton.LeftButton, ctrl)
    _send(view, "release", Vec2(250, 240), Qt.MouseButton.NoButton, ctrl)
    assert len([r for r in view.selection if r.kind == "shape"]) == 2


def test_triangle_tool_creates_shape_from_three_clicks(view) -> None:
    """GEO-01: triangles are drawn with three clicks."""
    view.tools.set_tool("triangle")
    for point in (Vec2(40, 40), Vec2(140, 40), Vec2(90, 120)):
        _click(view, point)
    assert len(view.document.shapes) == 1
    shape = view.document.shapes[0]
    assert shape.type == "triangle"
    assert len(shape.outline_world()) == 3
    assert view.tools.active_name == "select"
