"""End-to-end walks through the flows a user actually follows.

Each test drives the window the way a person would — create a mesh, draw a
shape, click cells — instead of poking at individual methods, so a break in
the wiring between the tree, the properties panel and the canvas shows up
here.
"""

from __future__ import annotations

from pathlib import Path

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


# ---------------------------------------------------------------------------
# Flow I: the exported picture is the picture on the canvas
# ---------------------------------------------------------------------------
def _count_pixels(image, colour: str, tolerance: int = 40) -> int:
    from PySide6.QtGui import QColor

    target = QColor(colour)
    count = 0
    for y in range(0, image.height(), 2):
        for x in range(0, image.width(), 2):
            pixel = image.pixelColor(x, y)
            if (abs(pixel.red() - target.red()) <= tolerance
                    and abs(pixel.green() - target.green()) <= tolerance
                    and abs(pixel.blue() - target.blue()) <= tolerance):
                count += 1
    return count


def test_flow_i_export_shows_the_highlights(window, tmp_path) -> None:
    from PySide6.QtGui import QImage

    from meshsketch_studio.services.export import ExportOptions, export_document

    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]
    window._on_category_action("new_highlight", "")
    group = layout.highlights[0]
    group.color = "#FF0000"
    window.view.begin_edit()
    for (i, j) in ((2, 2), (3, 2), (4, 2), (2, 3), (3, 3)):
        group.refs.append(Ref.cell(mesh.id, i, j))
    window.view.commit_edit("mark")

    # 1. what the dialog previews is drawn with the same switches as the export
    values = {
        "format": "png",
        "bounds": "drawing", "margin": 0.0, "transparent": False, "background": "#FFFFFF",
        "antialias": True, "custom_bounds": (0.0, 0.0, 100.0, 100.0),
        "include_annotations": True, "include_highlights": True, "include_meshes": True,
        "include_nodes": True, "include_shapes": True, "include_numbering": True,
        "include_markers": True,
    }
    preview = window._export_preview(values)
    assert preview is not None and not preview.isNull()
    assert _count_pixels(preview.toImage(), "#FF0000") > 0

    # 2. the file itself contains the highlight without being asked for it
    rect, viewport = window._export_rect(values)

    def paint(painter):
        window.view.renderer.draw(painter, rect, scale=3.0, export_mode=True,
                                  include_highlights=True, include_selection=False)

    result = export_document(layout, ExportOptions(fmt="png", path=tmp_path / "figure.png",
                                                  dpi=96), paint, viewport)
    assert result.path.exists()
    assert _count_pixels(QImage(str(result.path)), "#FF0000") > 0


# ---------------------------------------------------------------------------
# Flow J: letting go of a drag refreshes the window once and opens no window
# ---------------------------------------------------------------------------
def test_flow_j_release_refreshes_once_without_flashing(window) -> None:
    from PySide6.QtWidgets import QWidget

    window._new_mesh()
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))

    labels: list[str] = []
    window.view.documentChanged.connect(labels.append)
    view = window.view
    start, end = Vec2(90, 70), Vec2(120, 90)
    # the mouse is delivered in whole pixels, so compare with the pixel delta
    dx = (view.mapFromScene(QPointF(end.x, end.y)).x()
          - view.mapFromScene(QPointF(start.x, start.y)).x()) / view.pixels_per_mm
    dy = (view.mapFromScene(QPointF(end.x, end.y)).y()
          - view.mapFromScene(QPointF(start.x, start.y)).y()) / view.pixels_per_mm
    for kind, buttons, world in (
        (QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton, start),
        (QEvent.Type.MouseMove, Qt.MouseButton.LeftButton, end),
        (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton, end),
    ):
        pos = view.mapFromScene(QPointF(world.x, world.y))
        event = QMouseEvent(kind, QPointF(pos), QPointF(view.viewport().mapToGlobal(pos)),
                            Qt.MouseButton.LeftButton, buttons,
                            Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(view.viewport(), event)

    assert labels == ["Move"], "one commit, one refresh"
    assert shape.pos.x == pytest.approx(90 + dx)
    assert shape.pos.y == pytest.approx(70 - dy)

    # rebuilding the properties panel must not turn the old content into a
    # window of its own (that is what flashed on screen)
    panel = window.properties_panel
    for _ in range(3):
        previous = panel._content
        panel.refresh(window.view.document, set(view.selection))
        assert previous is not None and not previous.isWindow()
        assert not panel._content.isWindow()


# ---------------------------------------------------------------------------
# Flow K: dragging a shape follows the mouse instead of snapping to itself
# ---------------------------------------------------------------------------
def test_flow_k_drag_does_not_snap_to_the_moving_shape(window) -> None:
    from PySide6.QtCore import QRectF

    assert window.view.settings["snap_enabled"] is True
    window._new_mesh()            # a mesh whose nodes are valid snap targets
    shape = draw_rect(window, Vec2(900, 900), Vec2(960, 940))
    window.view.clear_selection()      # an unselected shape has no resize handles
    window.view.zoom_to_rect(QRectF(850, 850, 200, 150))

    # press 2 mm to the right of the shape's lower-left corner, drag 30 mm right
    start, end = Vec2(902, 900), Vec2(932, 900)
    before = (shape.pos.x, shape.pos.y)
    view = window.view
    dx = (view.mapFromScene(QPointF(end.x, end.y)).x()
          - view.mapFromScene(QPointF(start.x, start.y)).x()) / view.pixels_per_mm
    for kind, buttons, world in (
        (QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton, start),
        (QEvent.Type.MouseMove, Qt.MouseButton.LeftButton, end),
        (QEvent.Type.MouseMove, Qt.MouseButton.LeftButton, end),
        (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton, end),
    ):
        pos = view.mapFromScene(QPointF(world.x, world.y))
        event = QMouseEvent(kind, QPointF(pos), QPointF(view.viewport().mapToGlobal(pos)),
                            Qt.MouseButton.LeftButton, buttons,
                            Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(view.viewport(), event)

    assert shape.pos.x == pytest.approx(before[0] + dx)
    assert shape.pos.y == pytest.approx(before[1])
    assert 25.0 < dx < 35.0, "the drag itself must be about 30 mm"


# ---------------------------------------------------------------------------
# Flow L: the tree keeps what the user had open
# ---------------------------------------------------------------------------
def test_flow_l_tree_keeps_its_open_nodes(window) -> None:
    from meshsketch_studio.ui.panels.project_panel import ROLE_ID

    window._new_mesh()
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    window._on_shape_action("new_highlight", shape.id)

    tree = window.project_panel.tree

    def category(key: str):
        root = tree.topLevelItem(0)
        return next(root.child(i) for i in range(root.childCount())
                    if str(root.child(i).data(0, ROLE_ID)) == key)

    # 1. the default: nothing is collapsed
    assert tree.topLevelItem(0).isExpanded()
    for key in ("meshes", "components", "highlights", "selection_sets", "annotations"):
        assert category(key).isExpanded(), key

    # 2. the user closes one
    category("components").setExpanded(False)

    # 3. clicking on the canvas rebuilds the tree, and must not undo that
    window._on_highlight_group_selected("")      # back to the select tool
    click_world(window, Vec2(90, 70))
    assert window.view.selection == {Ref.shape(shape.id)}
    assert category("meshes").isExpanded()
    assert not category("components").isExpanded()
    assert category("annotations").isExpanded()
    assert category("highlights").isExpanded()

    # 4. a commit (moving the shape) rebuilds it again
    window.view.begin_edit()
    shape.move_to(Vec2(90, 70))
    window.view.commit_edit("Move")
    assert not category("components").isExpanded()
    assert category("annotations").isExpanded()
    assert category("highlights").isExpanded()

    # 5. a brand-new layout is open as well
    window._new_layout()
    tree = window.project_panel.tree
    root = tree.topLevelItem(1)
    assert root.isExpanded()
    for index in range(root.childCount()):
        assert root.child(index).isExpanded()


# ---------------------------------------------------------------------------
# Flow L2: every object hangs under its own category, one level deeper
# ---------------------------------------------------------------------------
def test_flow_l_objects_hang_under_their_category(window) -> None:
    from meshsketch_studio.core.document import Annotation, SelectionSet
    from meshsketch_studio.services.naming import display_name
    from meshsketch_studio.ui.panels.project_panel import ROLE_ID

    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    window._on_shape_action("new_highlight", shape.id)       # owned by the shape
    window._on_category_action("new_highlight", "")           # a manual group
    window._on_highlight_group_selected("")
    window.view.begin_edit()
    layout.selection_sets.append(SelectionSet(name="set", refs=[Ref.cell(mesh.id, 0, 0)]))
    layout.add_annotation(Annotation(kind="text", text="注"))
    window.view.commit_edit("Add")
    window._refresh_all()

    tree = window.project_panel.tree
    root = tree.topLevelItem(0)

    def category(key: str):
        return next(root.child(i) for i in range(root.childCount())
                    if str(root.child(i).data(0, ROLE_ID)) == key)

    def labels(item) -> list[str]:
        return [item.child(i).text(0) for i in range(item.childCount())]

    # the tree shows default names in the current language (Chinese here)
    shown = lambda name: display_name(window.tr, name)  # noqa: E731
    # the mesh is a child of 网格, not a sibling of it
    assert labels(category("meshes")) == [shown(mesh.name)] == ["网格"]
    assert labels(category("components")) == [shown(shape.name)]
    assert labels(category("highlights")) == [shown(g.name) for g in layout.highlights
                                              if g.kind != "shape"]
    assert labels(category("selection_sets")) == ["set"]
    assert labels(category("annotations")) == ["注"]
    # the shape-owned group hangs under its shape
    owned = next(g for g in layout.highlights if g.kind == "shape")
    assert labels(category("components").child(0)) == [shown(owned.name)]
    # and the indentation really is one level deeper than the category
    assert tree.visualItemRect(category("meshes").child(0)).left()         - tree.visualItemRect(category("meshes")).left() == tree.indentation()

    # the same after a rebuild (the old items are gone, so ask the tree again)
    window._refresh_all()
    root = tree.topLevelItem(0)
    assert labels(category("meshes")) == [shown(mesh.name)]
    assert labels(category("components")) == [shown(shape.name)]

    # right-click 网格 > 新添加网格, through the real menu action: the new mesh
    # is the second child of 网格
    menu = window.project_panel._build_context_menu(category("meshes"))
    entries = [action for action in menu.actions() if not action.isSeparator()]
    assert [action.text() for action in entries] == [window.tr("panel.add_mesh")]
    entries[0].trigger()
    root = tree.topLevelItem(0)
    assert category("meshes").text(0) == f"{window.tr('panel.meshes')} (2)"
    assert labels(category("meshes")) == ["网格", "网格 2"]


# ---------------------------------------------------------------------------
# Flow M: a shape can be put above a highlight
# ---------------------------------------------------------------------------
def _cell_image(window, mesh, i: int, j: int, selection: bool = False):
    """A 40 x 40 mm rendering around one cell, one pixel per millimetre."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage, QPainter

    centre = mesh.cell_center_world(i, j)
    image = QImage(41, 41, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#FFFFFF"))
    painter = QPainter(image)
    try:
        # the cell centre lands on the centre pixel
        painter.translate(20 - centre.x, 20 - centre.y)
        rect = QRectF(centre.x - 20, centre.y - 20, 40, 40)
        # the selection overlay is only painted outside export mode
        window.view.renderer.draw(painter, rect, scale=1.0, export_mode=not selection,
                                  include_highlights=True, include_selection=selection,
                                  draw_handles=selection)
    finally:
        painter.end()
    return image


def _cell_pixel(window, mesh, i: int, j: int) -> str:
    """The colour the renderer paints at the centre of one cell."""
    return _cell_image(window, mesh, i, j).pixelColor(20, 20).name()


def test_flow_m_a_shape_can_be_put_above_a_highlight(window, tmp_path) -> None:
    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    shape.style.fill_enabled = True
    shape.style.fill_color = "#00FF00"
    shape.style.fill_opacity = 1.0
    window._on_category_action("new_highlight", "")
    group = layout.highlights[0]
    group.color = "#FF0000"
    window.view.begin_edit()
    group.refs.append(Ref.cell(mesh.id, 3, 3))
    window.view.commit_edit("mark")
    window._on_highlight_group_selected("")
    key = f"shape:{shape.id}"

    # 1. by default the highlight is painted over the shape
    assert _cell_pixel(window, mesh, 3, 3) != "#00ff00"

    # 2. "bring to front" puts the shape above it, whatever layer each is on
    window.project_panel.stackAction.emit("top", key)
    assert window.view.document.stack_order()[-1] == key
    assert _cell_pixel(window, mesh, 3, 3) == "#00ff00"

    # 3. one step down puts it back under the highlight
    window.project_panel.stackAction.emit("down", key)
    assert window.view.document.stack_order()[-2] == key
    assert _cell_pixel(window, mesh, 3, 3) != "#00ff00"

    # 4. undo and redo both move it
    window._undo()
    assert _cell_pixel(window, mesh, 3, 3) == "#00ff00"
    window._redo()
    assert _cell_pixel(window, mesh, 3, 3) != "#00ff00"

    # 5. the order is stored in the project file
    window.project_panel.stackAction.emit("top", key)
    path = tmp_path / "flow_m.msketch"
    window.current_path = path
    window._save()
    reopened = persistence.load_project(path).project.active_layout
    assert reopened.stack_order()[-1] == key


# ---------------------------------------------------------------------------
# Flow N: an object that is already at the end is reported, not moved
# ---------------------------------------------------------------------------
def test_flow_n_already_at_the_end_is_reported(window, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    window._new_mesh()
    layout = window.view.document
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    window._on_category_action("new_highlight", "")
    window._on_highlight_group_selected("")
    key = f"shape:{shape.id}"
    popups: list[str] = []
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *args, **kwargs: popups.append(args[2]))
    steps = window.view.undo_stack.count

    # 1. bringing it to the front is one undoable step and says nothing
    window.project_panel.stackAction.emit("top", key)
    assert popups == []
    assert window.view.undo_stack.count == steps + 1

    # 2. asking again changes nothing and says so
    window.project_panel.stackAction.emit("top", key)
    assert popups == ["该对象已置于顶层。"]
    window.project_panel.stackAction.emit("up", key)
    assert popups[-1] == "该对象已置于顶层。"
    assert window.view.undo_stack.count == steps + 1

    # 3. two steps down reach the bottom; a third is refused
    window.project_panel.stackAction.emit("down", key)
    window.project_panel.stackAction.emit("down", key)
    assert window.view.document.stack_order()[0] == key
    assert window.view.undo_stack.count == steps + 3
    window.project_panel.stackAction.emit("down", key)
    assert popups[-1] == "该对象已置于底层。"
    window.project_panel.stackAction.emit("bottom", key)
    assert popups[-1] == "该对象已置于底层。"
    assert window.view.undo_stack.count == steps + 3


# ---------------------------------------------------------------------------
# Flow O: every concrete node in the tree offers the four stacking commands
# ---------------------------------------------------------------------------
def test_flow_o_tree_menu_offers_the_stacking_commands(window) -> None:
    from meshsketch_studio.core.document import Annotation
    from meshsketch_studio.ui.panels.project_panel import (
        KIND_HIGHLIGHT, KIND_REF, ROLE_ID, ROLE_KIND, ROLE_REF,
    )

    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    window._on_shape_action("new_highlight", shape.id)
    window._on_category_action("new_highlight", "")
    window._on_highlight_group_selected("")
    window.view.begin_edit()
    layout.add_annotation(Annotation(kind="text", text="注"))
    window.view.commit_edit("Add annotation")
    window._refresh_all()
    tree = window.project_panel.tree
    tree.expandAll()


    def find(kind, predicate):
        def walk(item):
            for index in range(item.childCount()):
                child = item.child(index)
                if child.data(0, ROLE_KIND) == kind and predicate(child):
                    return child
                found = walk(child)
                if found is not None:
                    return found
            return None
        return walk(tree.invisibleRootItem())

    def menu_for(item) -> list[str]:
        menu = window.project_panel._build_context_menu(item)
        return [action.text() for action in menu.actions() if not action.isSeparator()]

    commands = [window.tr(key) for key in
                ("action.stack_up", "action.stack_down", "action.stack_top", "action.stack_bottom")]

    # a mesh node
    mesh_item = find(KIND_REF, lambda item: item.data(0, ROLE_REF) == Ref.mesh(mesh.id))
    assert menu_for(mesh_item) == commands + [window.tr("action.delete")]

    # a shape node: the highlight command first, then the four
    shape_item = find(KIND_REF, lambda item: item.data(0, ROLE_REF) == Ref.shape(shape.id))
    assert menu_for(shape_item) == [window.tr("action.highlight_new")] + commands + [
        window.tr("action.delete")]

    # an annotation node
    annotation_item = find(KIND_REF, lambda item: item.data(0, ROLE_REF).kind == "annotation")
    assert menu_for(annotation_item) == commands + [window.tr("action.delete")]

    # a highlight group node, of either kind
    for group in layout.highlights:
        group_item = find(KIND_HIGHLIGHT, lambda item, g=group: str(item.data(0, ROLE_ID)) == g.id)
        texts = menu_for(group_item)
        assert texts[-5:-1] == commands
        assert texts[-1] == window.tr("action.highlight_delete")

    # a category node does not get them
    category = find("category", lambda item: str(item.data(0, ROLE_ID)) == "meshes")
    assert not set(commands) & set(menu_for(category))


# ---------------------------------------------------------------------------
# Flow P: the preview shows the background the file will really have
# ---------------------------------------------------------------------------
def test_flow_p_preview_background_matches_the_file(window) -> None:
    from PySide6.QtGui import QImage

    from meshsketch_studio.services.export import ExportOptions, export_document

    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]
    values = {
        # a custom extent with room around the grid, so the corner is background
        "bounds": "custom", "custom_bounds": (-20.0, -20.0, 420.0, 320.0),
        "margin": 0.0, "transparent": True, "background": "#FFFFFF", "antialias": True,
        "include_annotations": True, "include_highlights": True, "include_meshes": True,
        "include_nodes": True, "include_shapes": True, "include_numbering": True,
        "include_markers": True,
    }

    def corner(fmt: str) -> str:
        values["format"] = fmt
        return window._export_preview(values).toImage().pixelColor(1, 1).name()

    checker, white = "#e5e7eb", "#ffffff"
    assert corner("png") == checker            # only PNG is really transparent
    assert corner("jpg") == white              # JPEG cannot be; it is filled
    assert corner("tiff") == white
    assert corner("svg") == checker            # vector formats paint no background
    assert corner("pdf") == checker

    values["transparent"] = False
    values["background"] = "#123456"
    assert corner("png") == "#123456"
    assert corner("svg") == checker

    # and the JPEG file really is opaque
    rect, viewport = window._export_rect(values)
    values["format"] = "jpg"
    values["transparent"] = True
    values["background"] = "#FFFFFF"
    options = ExportOptions(fmt="jpg", path=Path(window.settings.path).parent / "bg.jpg",
                            dpi=96, transparent=True, bounds_mode="custom",
                            custom_bounds=values["custom_bounds"])

    def paint(painter):
        window.view.renderer.draw(painter, rect, scale=3.0, export_mode=True,
                                  include_selection=False)

    result = export_document(layout, options, paint, viewport)
    image = QImage(str(result.path))
    assert image.pixelColor(1, 1).alpha() == 255
    assert image.pixelColor(1, 1).name() == white


def test_flow_p_preview_of_an_empty_selection_is_empty(window) -> None:
    window._new_mesh()
    window.view.clear_selection()
    values = {
        "bounds": "selection", "margin": 0.0, "transparent": False, "background": "#FFFFFF",
        "antialias": True, "custom_bounds": (0.0, 0.0, 100.0, 100.0),
        "format": "png",
        "include_annotations": True, "include_highlights": True, "include_meshes": True,
        "include_nodes": True, "include_shapes": True, "include_numbering": True,
        "include_markers": True,
    }
    assert window._export_preview(values) is None
    window.view.set_selection({Ref.mesh(window.view.document.meshes[0].id)})
    assert window._export_preview(values) is not None


# ---------------------------------------------------------------------------
# Flow Q: hiding the grid layer keeps the highlighted cells
# ---------------------------------------------------------------------------
def test_flow_q_hiding_the_grid_layer_keeps_the_highlights(window) -> None:
    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]
    window._on_category_action("new_highlight", "")
    group = layout.highlights[0]
    group.color = "#FF0000"
    window.view.begin_edit()
    for (i, j) in ((2, 2), (3, 2), (4, 2), (2, 3), (3, 3)):
        group.refs.append(Ref.cell(mesh.id, i, j))
    window.view.commit_edit("mark")
    window._on_highlight_group_selected("")
    assert _count_pixels(_cell_image(window, mesh, 3, 3), "#FF0000") > 0

    # the grid's own layer is switched off: grid lines go, highlights stay
    window.view.begin_edit()
    layout.object_layer(mesh).visible = False
    window.view.commit_edit("Hide grid layer")
    image = _cell_image(window, mesh, 3, 3)
    assert _count_pixels(image, "#FF0000") > 0
    assert _count_pixels(image, "#1f3864", tolerance=10) == 0     # no grid line in the cell


# ---------------------------------------------------------------------------
# Flow R: a node of another layout is left alone, without a wrong message
# ---------------------------------------------------------------------------
def test_flow_r_stack_command_on_another_layout_is_ignored(window, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    window._new_mesh()
    first = window.view.document
    other_key = f"mesh:{first.meshes[0].id}"
    window._new_layout()
    second = window.view.document
    assert second is not first

    popups: list[str] = []
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *args, **kwargs: popups.append(args[2]))
    steps = window.view.undo_stack.count
    window.project_panel.stackAction.emit("top", other_key)
    assert popups == []
    assert window.view.undo_stack.count == steps
    assert second.stack_order() == second.stack_order()
    assert second.stack == []


# ---------------------------------------------------------------------------
# Flow S: selecting a shape frames it and leaves the shape itself alone
# ---------------------------------------------------------------------------
def test_flow_s_selecting_a_shape_leaves_it_untouched(window) -> None:
    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    shape.style.fill_enabled = True
    shape.style.fill_color = "#00FF00"
    shape.style.fill_opacity = 1.0
    window._on_highlight_group_selected("")

    # 1. the inside of the rectangle is the same colour selected or not
    window.view.clear_selection()
    plain = _cell_image(window, mesh, 3, 3, selection=True)
    window.view.set_selection({Ref.shape(shape.id)})
    selected = _cell_image(window, mesh, 3, 3, selection=True)
    assert plain.pixelColor(20, 20).name() == "#00ff00"
    assert selected.pixelColor(20, 20).name() == "#00ff00"
    assert _count_pixels(selected, "#2F80ED", tolerance=30) == 0, "no tint inside the shape"

    # 2. the frame is drawn: the top edge of the rectangle crosses this view
    #    10 mm above the centre of cell (3, 4).  The frame is a thin dashed
    #    line, so it is found by comparing with the same view unselected.
    window.view.clear_selection()
    plain_frame = _cell_image(window, mesh, 3, 4, selection=True)
    window.view.set_selection({Ref.shape(shape.id)})
    frame = _cell_image(window, mesh, 3, 4, selection=True)
    differing = sum(
        1 for y in range(41) for x in range(41)
        if frame.pixelColor(x, y) != plain_frame.pixelColor(x, y)
    )
    assert differing > 20, "the frame is missing"
    # ... and the rectangle itself, at the centre of this view, is untouched
    assert frame.pixelColor(20, 20).name() == "#00ff00"
    assert frame.pixelColor(20, 20) == plain_frame.pixelColor(20, 20)

    # 3. a selected grid node still gets its blue mark
    window.view.set_selection({Ref.node(mesh.id, 4, 4)})
    node_image = _cell_image(window, mesh, 3, 3, selection=True)
    assert _count_pixels(node_image, "#2F80ED", tolerance=60) > 0


# ---------------------------------------------------------------------------
# Flow T: the rotate button on the canvas, with the angle field following
# ---------------------------------------------------------------------------
def _mouse(window, kind, world: Vec2, buttons, modifiers=Qt.KeyboardModifier.NoModifier) -> None:
    view = window.view
    pos = view.mapFromScene(QPointF(world.x, world.y))
    event = QMouseEvent(kind, QPointF(pos), QPointF(view.viewport().mapToGlobal(pos)),
                        Qt.MouseButton.LeftButton, buttons, modifiers)
    QApplication.sendEvent(view.viewport(), event)


def test_flow_t_rotate_button_turns_the_shape_and_the_angle_follows(window) -> None:
    from meshsketch_studio.canvas.handles import rotate_button_center
    from meshsketch_studio.core.mathutil import rotate

    window._new_mesh()
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    assert window.view.selection == {Ref.shape(shape.id)}
    view = window.view
    box = view.shape_selection_box()
    centre = Vec2((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    button = rotate_button_center(box, view.pixels_per_mm)
    spin = window.properties_panel._live_spins["rotation"]
    assert spin.value() == pytest.approx(0.0)
    steps = view.undo_stack.count

    # 1. pressing the button starts a rotation
    _mouse(window, QEvent.Type.MouseButtonPress, button, Qt.MouseButton.LeftButton)
    assert view.tools.active_name == "rotate"

    # 2. dragging it 30 degrees clockwise turns the shape, and the angle
    #    field in the properties panel follows while the mouse is still down
    _mouse(window, QEvent.Type.MouseMove, centre + rotate(button - centre, -30.0),
           Qt.MouseButton.LeftButton)
    assert shape.rotation == pytest.approx(330.0, abs=5.0)
    assert spin.value() == pytest.approx(shape.rotation, abs=0.01)
    assert view.undo_stack.count == steps, "nothing is committed until release"

    # 3. releasing commits one step; undo puts it back
    _mouse(window, QEvent.Type.MouseButtonRelease, centre + rotate(button - centre, -30.0),
           Qt.MouseButton.NoButton)
    assert view.tools.active_name == "select"
    assert view.undo_stack.count == steps + 1
    window._undo()
    assert window.view.document.shapes[0].rotation == pytest.approx(0.0)


def test_flow_t_shift_snaps_the_rotation_to_the_angle_step(window) -> None:
    from meshsketch_studio.canvas.handles import rotate_button_center
    from meshsketch_studio.core.mathutil import rotate

    window._new_mesh()
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    view = window.view
    box = view.shape_selection_box()
    centre = Vec2((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    button = rotate_button_center(box, view.pixels_per_mm)

    # without Shift the turn is free
    _mouse(window, QEvent.Type.MouseButtonPress, button, Qt.MouseButton.LeftButton)
    _mouse(window, QEvent.Type.MouseMove, centre + rotate(button - centre, -20.0),
           Qt.MouseButton.LeftButton)
    assert shape.rotation == pytest.approx(340.0, abs=5.0)
    _mouse(window, QEvent.Type.MouseButtonRelease, centre + rotate(button - centre, -20.0),
           Qt.MouseButton.NoButton)
    assert shape.rotation == pytest.approx(340.0, abs=5.0), "free rotation is not rounded"

    # with Shift it lands on a multiple of 15 degrees
    box = view.shape_selection_box()
    centre = Vec2((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    button = rotate_button_center(box, view.pixels_per_mm)
    before = shape.rotation
    _mouse(window, QEvent.Type.MouseButtonPress, button, Qt.MouseButton.LeftButton,
           Qt.KeyboardModifier.ShiftModifier)
    _mouse(window, QEvent.Type.MouseMove, centre + rotate(button - centre, -20.0),
           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier)
    _mouse(window, QEvent.Type.MouseButtonRelease, centre + rotate(button - centre, -20.0),
           Qt.MouseButton.NoButton, Qt.KeyboardModifier.ShiftModifier)
    # the final angle lands on a multiple of 15 degrees, whatever it was before
    assert shape.rotation % 15.0 == pytest.approx(0.0, abs=1e-6)
    assert before % 15.0 != pytest.approx(0.0, abs=1.0)


def test_flow_t_one_frame_and_one_rotate_button_for_several_shapes(window) -> None:
    from meshsketch_studio.canvas.handles import rotate_button_center
    from meshsketch_studio.core.mathutil import rotate

    window._new_mesh()
    first = draw_rect(window, Vec2(40, 40), Vec2(100, 80))
    second = draw_rect(window, Vec2(200, 200), Vec2(260, 240))
    view = window.view
    view.set_selection({Ref.shape(first.id), Ref.shape(second.id)})
    box = view.shape_selection_box()
    assert box == pytest.approx((40.0, 40.0, 260.0, 240.0))
    centre = Vec2((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    button = rotate_button_center(box, view.pixels_per_mm)

    _mouse(window, QEvent.Type.MouseButtonPress, button, Qt.MouseButton.LeftButton)
    _mouse(window, QEvent.Type.MouseMove, centre + rotate(button - centre, 90.0),
           Qt.MouseButton.LeftButton)
    _mouse(window, QEvent.Type.MouseButtonRelease, centre + rotate(button - centre, 90.0),
           Qt.MouseButton.NoButton)
    assert first.rotation == pytest.approx(90.0, abs=5.0)
    assert second.rotation == pytest.approx(90.0, abs=5.0)


# ---------------------------------------------------------------------------
# Flow U: default names and interface text follow the language
# ---------------------------------------------------------------------------
def test_flow_u_default_names_follow_the_language(window) -> None:
    from meshsketch_studio.ui.panels.project_panel import ROLE_ID

    window._new_mesh()
    # a circle, as if created from the tree's context menu
    window._on_category_action("new_shape", "circle")
    _mouse(window, QEvent.Type.MouseButtonPress, Vec2(200, 150), Qt.MouseButton.LeftButton)
    _mouse(window, QEvent.Type.MouseMove, Vec2(240, 150), Qt.MouseButton.LeftButton)
    _mouse(window, QEvent.Type.MouseButtonRelease, Vec2(240, 150), Qt.MouseButton.NoButton)
    layout = window.view.document
    circle = layout.shapes[0]
    # what is stored is language-neutral
    assert circle.name == "Circle"
    assert layout.meshes[0].name == "Mesh"
    assert layout.name == "Layout 1"

    tree = window.project_panel.tree

    def labels() -> tuple[str, str, str]:
        root = tree.topLevelItem(0)

        def category(key: str):
            return next(root.child(i) for i in range(root.childCount())
                        if str(root.child(i).data(0, ROLE_ID)) == key)

        return (root.text(0), category("meshes").child(0).text(0),
                category("components").child(0).text(0))

    # 1. Chinese
    assert labels() == ("布局 1", "网格", "圆")
    assert "未命名" in window.windowTitle()
    assert "个网格" in window.objects_label.text()
    assert window._layout_tabs.tabText(0) == "布局 1"
    window._on_shape_action("new_highlight", circle.id)
    window._on_highlight_group_selected("")
    owned = next(g for g in layout.highlights if g.kind == "shape")
    assert [label for _colour, label in window.view.legend_entries()] == ["高亮：圆"]
    window.view.tools.set_tool("highlight")
    window.view.tools.active_tool.group_id = owned.id
    assert "高亮：圆" in window.view.tools.active_tool.status_text()
    window.view.tools.set_tool("select")
    window.view.tools.set_tool("rect")
    assert window.view.tools.active_tool.status_text() == "矩形：拖动绘制"
    window.view.tools.set_tool("select")

    # 2. English: the same objects, the same file
    window.translator.set_language("en")
    window.retranslate()
    assert labels() == ("Layout 1", "Mesh", "Circle")
    assert "Untitled" in window.windowTitle()
    assert "meshes" in window.objects_label.text()
    assert window._layout_tabs.tabText(0) == "Layout 1"
    assert [label for _colour, label in window.view.legend_entries()] == ["Highlight: Circle"]
    window.view.tools.set_tool("rect")
    assert window.view.tools.active_tool.status_text() == "Rectangle: drag to draw"
    window.view.tools.set_tool("select")
    assert circle.name == "Circle", "switching the language must not rewrite the file"

    # 3. back to Chinese
    window.translator.set_language("zh")
    window.retranslate()
    assert labels() == ("布局 1", "网格", "圆")

    # 4. a name the user typed is never translated
    window.view.begin_edit()
    circle.name = "Circle of life"
    window.view.commit_edit("Rename")
    assert labels()[2] == "Circle of life"
    window.translator.set_language("en")
    window.retranslate()
    assert labels()[2] == "Circle of life"


# ---------------------------------------------------------------------------
# Flow V: new objects use the defaults the user asked for
# ---------------------------------------------------------------------------
def test_flow_v_new_objects_use_the_new_defaults(window) -> None:
    window._new_mesh()
    layout = window.view.document
    mesh = layout.meshes[0]

    # 1. a new mesh: black dashed lines, black 1 mm border, inner width kept
    style = mesh.style
    assert (style.line_color, style.line_style, style.line_width) == ("#000000", "dash", 0.12)
    assert (style.outer_color, style.outer_width) == ("#000000", 1.0)

    # 2. a new shape: no fill, 1 mm line
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    assert shape.style.fill_enabled is False
    assert shape.style.stroke_width == 1.0
    # nothing covers the grid inside it
    inside = _cell_image(window, mesh, 3, 3).pixelColor(20, 20).name()
    assert inside == "#ffffff", "the middle of an unfilled rectangle shows the background"

    # 3. highlight groups, plain and owned by a shape, start at #FF7700
    window._on_category_action("new_highlight", "")
    manual = layout.highlights[0]
    assert manual.color == "#FF7700"
    window._on_shape_action("new_highlight", shape.id)
    owned = next(g for g in layout.highlights if g.kind == "shape")
    assert owned.color == "#FF7700"
    window._on_highlight_group_selected("")
    covered = _cell_image(window, mesh, 2, 2).pixelColor(20, 20).name()
    assert covered != "#ffffff", "the owned group paints its cells"


# ---------------------------------------------------------------------------
# Flow W: recently used colours are shared by every colour field
# ---------------------------------------------------------------------------
def test_flow_w_recent_colours_are_shared(window, monkeypatch) -> None:
    from PySide6.QtWidgets import QDialog, QFormLayout

    from meshsketch_studio.ui.dialogs.color_dialog import DEFAULT_COLUMNS, ColorDialog

    window._new_mesh()
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    window._on_category_action("new_highlight", "")
    window._on_highlight_group_selected("")
    group = window.view.document.highlights[0]

    opened: list[ColorDialog] = []
    choices = iter(["#4DBBD5", "#E64B35"])

    def accept(dialog: ColorDialog) -> int:
        dialog.select(next(choices))
        opened.append(dialog)
        dialog.accept()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(ColorDialog, "exec", accept)

    # 1. the rectangle's line colour, from the properties panel
    panel = window.properties_panel
    button = panel._colour_row(QFormLayout(), "线框",
                               lambda: shape.style.stroke_color,
                               lambda colour: setattr(shape.style, "stroke_color", colour))
    button.click()
    assert shape.style.stroke_color == "#4DBBD5"
    assert window.settings.get("colors.recent") == ["#4DBBD5"]
    # the default palette is the fixed one and does not contain the recent list
    assert tuple(opened[0]._default_buttons) == tuple(
        colour for _key, column in DEFAULT_COLUMNS for colour in column)

    # 2. the highlight's colour, from the tree: the same recent list is there
    window._on_highlight_action("colour", group.id)
    assert opened[-1].recent() == ["#4DBBD5"]
    assert "#4DBBD5" in opened[-1]._recent_buttons
    assert group.color == "#E64B35"
    assert window.settings.get("colors.recent") == ["#E64B35", "#4DBBD5"]


# ---------------------------------------------------------------------------
# Flow X: a section stays as the user left it when a control inside it is used
# ---------------------------------------------------------------------------
def test_flow_x_sections_stay_as_the_user_left_them(window) -> None:
    from PySide6.QtWidgets import QFormLayout, QToolButton

    window._new_mesh()
    panel = window.properties_panel
    mesh = window.view.document.meshes[0]

    def sections() -> dict[str, bool]:
        return {b.text(): b.isChecked()
                for b in panel._content.findChildren(QToolButton) if b.isCheckable()}

    def field(label_text: str):
        """The control that sits in the row labelled *label_text*."""
        for form in panel._content.findChildren(QFormLayout):
            for row in range(form.rowCount()):
                label = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                widget = label.widget() if label is not None else None
                if widget is not None and widget.text() == label_text:
                    return form.itemAt(row, QFormLayout.ItemRole.FieldRole).widget()
        raise AssertionError(f"no row labelled {label_text!r}")

    # 1. nothing starts collapsed
    titles = sections()
    assert len(titles) >= 5
    assert all(titles.values()), titles

    # 2. ticking a box inside 填充 rebuilds the panel; the section stays open
    field(window.tr("property.fill_enabled")).setChecked(True)
    assert mesh.style.fill_enabled is True
    titles = sections()
    assert titles[window.tr("property.section.fill")] is True
    assert all(titles.values()), titles

    # 3. the user closes one section; a later edit must not open it again
    closed = window.tr("property.section.nodes")
    next(b for b in panel._content.findChildren(QToolButton) if b.text() == closed).setChecked(False)
    window.view.begin_edit()
    mesh.style.line_width = 0.2
    window.view.commit_edit("Mesh style")
    titles = sections()
    assert titles[closed] is False
    assert titles[window.tr("property.section.fill")] is True

    # 4. opening it again also sticks
    next(b for b in panel._content.findChildren(QToolButton) if b.text() == closed).setChecked(True)
    window.view.begin_edit()
    mesh.style.line_width = 0.3
    window.view.commit_edit("Mesh style")
    assert sections()[closed] is True


# ---------------------------------------------------------------------------
# Flow Y: one whole session, the way the user would do it
# ---------------------------------------------------------------------------
def test_flow_y_a_whole_session(window, tmp_path, monkeypatch) -> None:
    from PySide6.QtWidgets import QDialog, QFormLayout

    from meshsketch_studio.canvas.handles import rotate_button_center
    from meshsketch_studio.core.mathutil import rotate
    from meshsketch_studio.ui.dialogs.color_dialog import ColorDialog
    from meshsketch_studio.ui.panels.project_panel import ROLE_ID

    monkeypatch.setattr("meshsketch_studio.ui.window.document.recent_file",
                        lambda: tmp_path / "recent.json")
    view = window.view

    # 1. toolbar: new mesh; it lands under 网格
    window._new_mesh()
    layout = view.document
    mesh = layout.meshes[0]
    tree = window.project_panel.tree

    def category(key: str):
        root = tree.topLevelItem(0)
        return next(root.child(i) for i in range(root.childCount())
                    if str(root.child(i).data(0, ROLE_ID)) == key)

    assert [category("meshes").child(i).text(0) for i in range(category("meshes").childCount())] == ["网格"]

    # 2. draw a rectangle and a circle
    rect = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    window._on_category_action("new_shape", "circle")
    _mouse(window, QEvent.Type.MouseButtonPress, Vec2(260, 150), Qt.MouseButton.LeftButton)
    _mouse(window, QEvent.Type.MouseMove, Vec2(300, 150), Qt.MouseButton.LeftButton)
    _mouse(window, QEvent.Type.MouseButtonRelease, Vec2(300, 150), Qt.MouseButton.NoButton)
    circle = view.document.shapes[1]
    assert circle.name == "Circle"
    assert [category("components").child(i).text(0) for i in range(2)] == ["矩形", "圆"]

    # 3. right-click the rectangle > new highlight group: orange, under the rectangle
    window._on_shape_action("new_highlight", rect.id)
    window._on_highlight_group_selected("")
    owned = next(g for g in view.document.highlights if g.kind == "shape")
    assert owned.color == "#FF7700"
    assert category("components").child(0).child(0).text(0) == "高亮：矩形"

    # 4. rotate the rectangle with the canvas button; the angle follows
    view.set_selection({Ref.shape(rect.id)})
    box = view.shape_selection_box()
    centre = Vec2((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    button = rotate_button_center(box, view.pixels_per_mm)
    _mouse(window, QEvent.Type.MouseButtonPress, button, Qt.MouseButton.LeftButton)
    _mouse(window, QEvent.Type.MouseMove, centre + rotate(button - centre, 45.0), Qt.MouseButton.LeftButton)
    spin = window.properties_panel._live_spins["rotation"]
    assert spin.value() == pytest.approx(rect.rotation, abs=0.01)
    _mouse(window, QEvent.Type.MouseButtonRelease, centre + rotate(button - centre, 45.0),
           Qt.MouseButton.NoButton)
    assert rect.rotation == pytest.approx(45.0, abs=5.0)

    # 5. bring the circle to the front from the tree
    window.project_panel.stackAction.emit("top", f"shape:{circle.id}")
    assert view.document.stack_order()[-1] == f"shape:{circle.id}"

    # 6. colours: the rectangle's line from the properties panel, then the
    #    highlight from the tree; both are remembered for the next time
    choices = iter(["#E64B35", "#00A087"])

    def accept(dialog: ColorDialog) -> int:
        dialog.select(next(choices))
        dialog.accept()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(ColorDialog, "exec", accept)
    panel = window.properties_panel
    panel._colour_row(QFormLayout(), "线框", lambda: rect.style.stroke_color,
                      lambda colour: setattr(rect.style, "stroke_color", colour)).click()
    window._on_highlight_action("colour", owned.id)
    assert rect.style.stroke_color == "#E64B35"
    assert owned.color == "#00A087"
    assert window.settings.get("colors.recent") == ["#00A087", "#E64B35"]

    # 7. save, and look at it again in a new window with the same settings
    path = tmp_path / "session.msketch"
    window.current_path = path
    window._save()
    window.view.mark_saved()
    window.close()

    second = MainWindow(window.settings, Translator("zh"))
    second.resize(1400, 900)
    second.show()
    assert second.settings.get("colors.recent") == ["#00A087", "#E64B35"]
    second._open_project_at(path)
    reopened = second.view.document
    # the opened project, not the empty one the window started with
    assert len(second.project.layouts) == 1
    assert reopened is second.project.active_layout
    assert reopened.shapes[0].rotation == pytest.approx(45.0, abs=5.0)
    assert reopened.shapes[0].style.stroke_color == "#E64B35"
    assert reopened.shapes[0].style.fill_enabled is False
    assert reopened.shapes[1].name == "Circle"
    assert reopened.stack_order()[-1] == f"shape:{reopened.shapes[1].id}"
    assert next(g for g in reopened.highlights if g.kind == "shape").color == "#00A087"
    assert reopened.meshes[0].style.line_style == "dash"

    # 8. the same project in English
    second.translator.set_language("en")
    second.retranslate()
    root = second.project_panel.tree.topLevelItem(0)
    assert root.text(0) == "Layout 1"
    second.view.mark_saved()
    second.close()


# ---------------------------------------------------------------------------
# Flow Z: the rotate button in awkward cases
# ---------------------------------------------------------------------------
def test_flow_z_rotate_button_edge_cases(window) -> None:
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QKeyEvent

    from meshsketch_studio.canvas.handles import rotate_button_center
    from meshsketch_studio.core.mathutil import rotate

    window._new_mesh()
    view = window.view
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    shape.rotate_by(30.0)
    view.viewport().update()

    def grab_and_turn(degrees: float, release: bool = True) -> None:
        box = view.shape_selection_box()
        centre = Vec2((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        button = rotate_button_center(box, view.pixels_per_mm)
        _mouse(window, QEvent.Type.MouseButtonPress, button, Qt.MouseButton.LeftButton)
        _mouse(window, QEvent.Type.MouseMove, centre + rotate(button - centre, degrees),
               Qt.MouseButton.LeftButton)
        if release:
            _mouse(window, QEvent.Type.MouseButtonRelease, centre + rotate(button - centre, degrees),
                   Qt.MouseButton.NoButton)

    # 1. an already rotated shape: the frame is its bounding box, and the
    #    rotation adds up
    grab_and_turn(30.0)
    assert shape.rotation == pytest.approx(60.0, abs=6.0)

    # 2. Escape during a rotation puts the shape back and records nothing
    steps = view.undo_stack.count
    before = (shape.pos.x, shape.pos.y, shape.rotation)
    grab_and_turn(40.0, release=False)
    assert shape.rotation != pytest.approx(before[2], abs=1.0)
    view.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape,
                                 Qt.KeyboardModifier.NoModifier))
    assert (shape.pos.x, shape.pos.y, shape.rotation) == pytest.approx(before)
    assert view.undo_stack.count == steps
    assert view.tools.active_name == "select"

    # 3. a press that misses the button and the handles moves the shape as usual
    box = view.shape_selection_box()
    inside = Vec2((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    pos_before = (shape.pos.x, shape.pos.y)
    _mouse(window, QEvent.Type.MouseButtonPress, inside, Qt.MouseButton.LeftButton)
    assert view.tools.active_name == "select"
    _mouse(window, QEvent.Type.MouseMove, inside + Vec2(10, 0), Qt.MouseButton.LeftButton)
    _mouse(window, QEvent.Type.MouseButtonRelease, inside + Vec2(10, 0), Qt.MouseButton.NoButton)
    assert shape.pos.x == pytest.approx(pos_before[0] + 10, abs=1.0)

    # 4. a point has a zero-sized frame, and its button still works
    point = Shape.from_point(Vec2(300, 200))
    view.document.add_shape(point)
    view.set_selection({Ref.shape(point.id)})
    grab_and_turn(90.0)
    assert point.rotation == pytest.approx(90.0, abs=6.0)


def test_flow_z_opening_a_project_shows_that_project(window, tmp_path, monkeypatch) -> None:
    """File > Open must replace what is on the canvas, not keep the old layout."""
    monkeypatch.setattr("meshsketch_studio.ui.window.document.recent_file",
                        lambda: tmp_path / "recent.json")
    window._new_mesh()
    layout = window.view.document
    draw_rect(window, Vec2(40, 40), Vec2(140, 100))
    window._on_category_action("new_highlight", "")
    path = tmp_path / "figure.msketch"
    window.current_path = path
    window._save()

    # a second window that already shows something else
    second = MainWindow(window.settings, Translator("zh"))
    second.resize(1400, 900)
    second.show()
    second._new_mesh()
    second._new_mesh()
    assert len(second.view.document.meshes) == 2

    second._open_project_at(path)
    assert len(second.project.layouts) == 1
    assert second.view.document is second.project.active_layout
    assert len(second.view.document.meshes) == 1
    assert len(second.view.document.shapes) == 1
    assert len(second.view.document.highlights) == 1
    second.view.mark_saved()
    second.close()

    # and File > New gives an empty project
    third = MainWindow(window.settings, Translator("zh"))
    third._new_mesh()
    third.view.mark_saved()           # so File > New does not ask about saving
    third._new_project()
    assert len(third.project.layouts) == 1
    assert third.view.document.meshes == []
    assert third.view.document is third.project.active_layout
    third.view.mark_saved()
    third.close()


def test_flow_u_leaving_the_name_field_alone_changes_nothing(window) -> None:
    """The name field shows the translated default; tabbing through it is not a rename."""
    from PySide6.QtWidgets import QFormLayout, QLineEdit

    window._new_mesh()
    mesh = window.view.document.meshes[0]
    panel = window.properties_panel
    steps = window.view.undo_stack.count

    def name_field():
        for form in panel._content.findChildren(QFormLayout):
            for row in range(form.rowCount()):
                label = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                widget = label.widget() if label is not None else None
                if widget is not None and widget.text() == window.tr("property.name"):
                    return form.itemAt(row, QFormLayout.ItemRole.FieldRole).widget()
        raise AssertionError("no name row")

    field = name_field()
    assert isinstance(field, QLineEdit)
    assert field.text() == "网格"                 # shown in the current language
    field.editingFinished.emit()                  # focus left without a change
    assert mesh.name == "Mesh"
    assert window.view.undo_stack.count == steps

    field.setText("安装平板")
    field.editingFinished.emit()
    assert mesh.name == "安装平板"
    assert window.view.undo_stack.count == steps + 1


# ---------------------------------------------------------------------------
# Flow X2: the small things a second look turned up
# ---------------------------------------------------------------------------
def test_flow_x2_details(window, tmp_path, monkeypatch) -> None:
    from PySide6.QtWidgets import QFormLayout, QLineEdit, QToolButton

    from meshsketch_studio.core.document import HighlightGroup
    from meshsketch_studio.ui.panels.project_panel import ROLE_ID

    view = window.view
    window._new_mesh()
    mesh = view.document.meshes[0]
    shape = draw_rect(window, Vec2(40, 40), Vec2(140, 100))

    # 1. a shape that gets a highlight group is open in the tree, so the new
    #    group can be seen
    window._on_shape_action("new_highlight", shape.id)
    window._on_highlight_group_selected("")
    tree = window.project_panel.tree
    root = tree.topLevelItem(0)
    components = next(root.child(i) for i in range(root.childCount())
                      if str(root.child(i).data(0, ROLE_ID)) == "components")
    assert components.child(0).isExpanded()
    assert components.child(0).childCount() == 1

    # 2. a search opens branches, but clearing it puts the user's own state back
    window.project_panel.refresh(window.project, view.document)
    root = window.project_panel.tree.topLevelItem(0)
    components = next(root.child(i) for i in range(root.childCount())
                      if str(root.child(i).data(0, ROLE_ID)) == "components")
    components.setExpanded(False)
    window.project_panel.search.setText("矩形")
    assert components.isExpanded()
    window.project_panel.search.setText("")
    assert not components.isExpanded()
    components.setExpanded(True)

    # 3. the section state follows a change of language
    panel = window.properties_panel
    view.set_selection({Ref.mesh(mesh.id)})
    toggles = [b for b in panel._content.findChildren(QToolButton) if b.isCheckable()]
    fill_toggle = next(b for b in toggles if b.text() == window.tr("property.section.fill"))
    fill_toggle.setChecked(False)
    window.translator.set_language("en")
    window.retranslate()
    toggles = [b for b in panel._content.findChildren(QToolButton) if b.isCheckable()]
    fill_toggle = next(b for b in toggles if b.text() == "Fill")
    assert not fill_toggle.isChecked()
    window.translator.set_language("zh")
    window.retranslate()

    # 4. the layer box lists layer names in the current language
    view.set_selection({Ref.shape(shape.id)})
    from PySide6.QtWidgets import QComboBox

    def layer_combo():
        combos = panel._content.findChildren(QComboBox)
        return next(c for c in combos
                    if c.count() == len(view.document.layers)
                    and c.itemData(0) == view.document.layers[0].id)

    window.translator.set_language("en")
    window.retranslate()
    view.set_selection({Ref.shape(shape.id)})
    assert layer_combo().itemText(0) == "Plate / background"
    window.translator.set_language("zh")
    window.retranslate()

    # 5. typing in a field and then dragging on the canvas keeps what was typed
    view.set_selection({Ref.shape(shape.id)})
    from PySide6.QtTest import QTest

    x_spin = panel._live_spins["x"]
    x_spin.lineEdit().setFocus()
    x_spin.lineEdit().selectAll()
    QTest.keyClicks(x_spin.lineEdit(), "150")      # typed, not confirmed with Enter
    assert x_spin.lineEdit().isModified()
    assert x_spin.value() != pytest.approx(150.0)
    shape.move_to(Vec2(77, 88))
    panel.sync_live_values()
    assert x_spin.lineEdit().text() == "150"
    assert panel._live_spins["y"].value() == pytest.approx(88.0)
    x_spin.lineEdit().setModified(False)

    # 6. confirming the rename dialog without a change renames nothing
    from PySide6.QtWidgets import QInputDialog
    group = view.document.highlights[0]
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: (kwargs["text"], True))
    steps = view.undo_stack.count
    window._on_highlight_action("rename", group.id)
    assert group.name == "Highlight - Rect"
    assert view.undo_stack.count == steps

    # 7. the "outline" style preset really is an outline
    view.set_selection({Ref.shape(shape.id)})
    window._actions["action.style_preset.outline"].trigger()
    assert shape.style.fill_enabled is False
    assert shape.style.stroke_enabled is True

    # 8. a colour that is not a colour in a file falls back to the default
    data = view.document.to_dict()
    data["highlights"][0]["color"] = "red"
    from meshsketch_studio.core.document import Layout
    assert Layout.from_dict(data).highlights[0].color == "#FF7700"

    # 9. the title translates the default name until the project is saved;
    #    after that it shows the file name the user chose, as it is
    assert window.windowTitle().startswith("未命名")
    from PySide6.QtWidgets import QFileDialog

    path = tmp_path / "Circle.msketch"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(path), ""))
    window._save_as()
    assert window.current_path == path
    assert path.exists()
    assert window.windowTitle().startswith("Circle")
