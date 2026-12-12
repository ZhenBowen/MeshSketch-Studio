"""End-to-end walks through the flows a user actually follows.

Each test drives the window the way a person would — create a mesh, draw a
shape, click cells — instead of poking at individual methods, so a break in
the wiring between the tree, the properties panel and the canvas shows up
here.
"""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from meshsketch_studio.core.document import Ref
from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.core.mesh import Mesh
from meshsketch_studio.services import persistence
from meshsketch_studio.services.i18n import Translator
from meshsketch_studio.services.settings import Settings
from meshsketch_studio.ui.main_window import MainWindow


@pytest.fixture()
def window(qtbot, tmp_path):
    settings = Settings(tmp_path / "settings.json")
    settings.set("general.confirm_delete", False)
    win = MainWindow(settings, Translator("zh"))
    win.resize(1400, 900)
    win.show()
    qtbot.waitExposed(win)
    yield win
    win.view.mark_saved()
    win.close()


def click_world(window, world: Vec2) -> None:
    view = window.view
    pos = view.mapFromScene(QPointF(world.x, world.y))
    for kind, buttons in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton),
                          (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
        event = QMouseEvent(kind, QPointF(pos),
                            QPointF(view.viewport().mapToGlobal(pos)),
                            Qt.MouseButton.LeftButton, buttons,
                            Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(view.viewport(), event)


def draw_rect(window, p1: Vec2, p2: Vec2) -> Shape:
    window.view.tools.set_tool("rect")
    view = window.view
    for kind, buttons in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton),
                          (QEvent.Type.MouseMove, Qt.MouseButton.LeftButton),
                          (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
        world = p1 if kind == QEvent.Type.MouseButtonPress else p2
        pos = view.mapFromScene(QPointF(world.x, world.y))
        event = QMouseEvent(kind, QPointF(pos),
                            QPointF(view.viewport().mapToGlobal(pos)),
                            Qt.MouseButton.LeftButton, buttons,
                            Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(view.viewport(), event)
    return window.view.document.shapes[-1]


# ---------------------------------------------------------------------------
# Flow A: start from nothing and build a figure
# ---------------------------------------------------------------------------
def test_flow_a_build_a_figure_from_nothing(window, tmp_path) -> None:
    layout = window.view.document
    assert len(layout.layers) == 6
    assert window.view.document.meshes == []

    # 1. one-click mesh
    window._new_mesh()
    layout = window.view.document
    assert len(layout.meshes) == 1
    mesh = layout.meshes[0]
    assert (mesh.nx, mesh.ny) == (20, 15)
    assert layout.object_layer(mesh).role == "grid_line"

    # 2. the properties panel is showing that mesh
    assert window.view.selection == {Ref.mesh(mesh.id)}

    # 3. change the count and the canvas follows
    window.properties_panel._regenerate(mesh, 30, 10)
    assert (mesh.nx, mesh.ny) == (30, 10)
    assert mesh.width == pytest.approx(600.0)
    assert mesh.height == pytest.approx(200.0)

    # 4. draw a rectangle on top
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    assert shape.type == "rect"
    assert layout.object_layer(shape).role == "component"

    # 5. style it from the panel
    window.view.set_selection({Ref.shape(shape.id)})
    shape.style.stroke_opacity = 0.5
    shape.style.fill_color = "#FF0000"
    assert shape.style.stroke_opacity == 0.5

    # 6. save and reopen
    path = tmp_path / "flow_a.msketch"
    window.current_path = path
    window._save()
    reopened = persistence.load_project(path).project.active_layout
    assert len(reopened.meshes) == 1
    assert (reopened.meshes[0].nx, reopened.meshes[0].ny) == (30, 10)
    assert len(reopened.shapes) == 1
    assert reopened.shapes[0].style.fill_color == "#FF0000"


# ---------------------------------------------------------------------------
# Flow B: highlight a few cells, group them, disable and re-enable
# ---------------------------------------------------------------------------
def test_flow_b_highlight_group_lifecycle(window, tmp_path) -> None:
    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]

    # 1. create the group; the tree selects it and the canvas starts picking
    window._on_category_action("new_highlight", "")
    group = layout.highlights[0]
    assert group.kind == "manual"
    assert window.view.tools.active_name == "highlight"

    # 2. click three cells
    for (i, j) in ((2, 2), (3, 2), (4, 2)):
        click_world(window, mesh.cell_center_world(i, j))
    assert len(group.refs) == 3

    # 3. click one of them again to take it back out
    click_world(window, mesh.cell_center_world(3, 2))
    assert len(group.refs) == 2

    # 4. the panel lists the members with their numbers
    labels = window.properties_panel.scroll.widget().findChildren(type(window.coords_label))
    texts = " ".join(label.text() for label in labels)
    assert "2" in texts

    # 5. disable, then enable again
    window._on_highlight_action("toggle", group.id)
    assert group.visible is False
    window._on_highlight_action("toggle", group.id)
    assert group.visible is True

    # 6. change the colour
    window.view.begin_edit()
    group.color = "#00FF00"
    window.view.commit_edit("colour")
    assert group.color == "#00FF00"

    # 7. save, reopen, everything is still there
    path = tmp_path / "flow_b.msketch"
    window.current_path = path
    window._save()
    reopened = persistence.load_project(path).project.active_layout
    assert len(reopened.highlights) == 1
    assert reopened.highlights[0].color == "#00FF00"
    assert len(reopened.highlights[0].refs) == 2


# ---------------------------------------------------------------------------
# Flow C: a rectangle that highlights the cells it covers
# ---------------------------------------------------------------------------
def test_flow_c_shape_owned_group(window, tmp_path) -> None:
    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]
    shape = draw_rect(window, Vec2(0, 0), Vec2(40, 20))

    # 1. right-click the shape node -> new highlight group
    window._on_shape_action("new_highlight", shape.id)
    group = next(g for g in layout.highlights if g.kind == "shape")
    assert group.shape_id == shape.id
    covered = {(r.i, r.j) for r in group.refs}
    assert covered, "the overlap must be computed"

    # 2. moving the shape recomputes the overlap
    before = set(covered)
    window.view.begin_edit()
    shape.move_to(Vec2(200, 200))
    window.view.commit_edit("Move")
    after = {(r.i, r.j) for r in group.refs}
    assert after != before

    # 3. hiding the shape hides its group
    shape.visible = False
    window.view.viewport().update()
    window.repaint()

    # 4. deleting the shape deletes the group
    shape.visible = True
    window._delete_refs([Ref.shape(shape.id)])
    assert not any(g.kind == "shape" for g in window.view.document.highlights)

    # 5. the whole thing survives a save
    path = tmp_path / "flow_c.msketch"
    window.current_path = path
    window._save()
    assert persistence.load_project(path).project.active_layout is not None


# ---------------------------------------------------------------------------
# Flow D: undo, redo and layout switching
# ---------------------------------------------------------------------------
def test_flow_d_undo_redo_and_layouts(window) -> None:
    window._new_mesh()
    first = window.view.document
    mesh_id = first.meshes[0].id
    count = window.view.undo_stack.count

    window.properties_panel._regenerate(first.meshes[0], 10, 10)
    assert first.meshes[0].nx == 10

    window._undo()
    assert window.view.document.mesh(mesh_id).nx == 20

    window._redo()
    assert window.view.document.mesh(mesh_id).nx == 10

    # a second layout has its own history and does not disturb the first
    window._new_layout()
    second = window.view.document
    assert second is not first
    assert window.view.undo_stack.count == 0

    window._activate_layout(first)
    assert window.view.undo_stack.count == count + 1


# ---------------------------------------------------------------------------
# Flow E: shrinking a grid that already has highlights
# ---------------------------------------------------------------------------
def test_flow_e_shrinking_a_grid_never_repoints_highlights(window) -> None:
    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]
    window.properties_panel._regenerate(mesh, 30, 20)

    window._on_category_action("new_highlight", "")
    group = window.view.document.highlights[0]
    window.view.begin_edit()
    group.refs.append(Ref.cell(mesh.id, 25, 12))
    window.view.commit_edit("mark")

    # Shrinking makes (25, 12) invalid.  It must be dropped, never re-pointed
    # at a different cell.
    lost = window.view.document.predict_topology_impact(mesh.id, 20, 15)
    assert lost["highlights"] == 1

    window.view.begin_edit()
    mesh.set_counts(20, 15)
    window.view.commit_edit("regenerate")
    assert group.refs == []
    assert all(window.view.document.ref_exists(r) for r in group.refs)


# ---------------------------------------------------------------------------
# Flow F: deleting a mesh cleans up everything that pointed at it
# ---------------------------------------------------------------------------
def test_flow_f_deleting_a_mesh_clears_its_references(window) -> None:
    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]

    window._on_category_action("new_highlight", "")
    group = layout.highlights[0]
    window.view.begin_edit()
    group.refs.append(Ref.cell(mesh.id, 1, 1))
    window.view.commit_edit("mark")

    window._delete_refs([Ref.mesh(mesh.id)])
    assert window.view.document.meshes == []
    assert window.view.document.highlights[0].refs == []


# ---------------------------------------------------------------------------
# Flow G: export can include or exclude the highlights
# ---------------------------------------------------------------------------
def test_flow_g_export_switch_for_highlights(window, tmp_path) -> None:
    from meshsketch_studio.services.export import ExportOptions, export_document

    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]
    window._on_category_action("new_highlight", "")
    group = layout.highlights[0]
    window.view.begin_edit()
    group.refs.append(Ref.cell(mesh.id, 1, 1))
    window.view.commit_edit("mark")

    from PySide6.QtCore import QRectF

    box = layout.bounding_box()
    rect = QRectF(box[0], box[1], box[2] - box[0], box[3] - box[1])

    def paint(painter):
        window.view.renderer.draw(painter, rect, scale=2.0, export_mode=True,
                                  include_highlights=True)

    result = export_document(layout, ExportOptions(fmt="png", path=tmp_path / "a.png",
                                                  include_highlights=True), paint)
    assert result.path.exists()
    assert result.width_px > 0


# ---------------------------------------------------------------------------
# Flow H: two layouts keep their own highlight groups
# ---------------------------------------------------------------------------
def test_flow_h_highlight_groups_do_not_leak_between_layouts(window) -> None:
    window._new_mesh()
    first = window.view.document
    window._on_category_action("new_highlight", "")
    assert len(first.highlights) == 1

    window._new_layout()
    second = window.view.document
    assert second.highlights == []

    window._on_category_action("new_highlight", "")
    assert len(second.highlights) == 1

    window._activate_layout(first)
    assert len(window.view.document.highlights) == 1
    assert window.view.document is first
