from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt

from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.core.document import Ref
from meshsketch_studio.core.mesh import Mesh
from meshsketch_studio.services.i18n import Translator
from meshsketch_studio.services.settings import Settings
from meshsketch_studio.ui.main_window import MainWindow


@pytest.fixture()
def window(qtbot, tmp_path):
    settings = Settings(tmp_path / "settings.json")
    settings.set("general.confirm_delete", False)
    translator = Translator("zh")
    win = MainWindow(settings, translator)
    win.resize(1400, 900)
    win.show()
    qtbot.waitExposed(win)
    yield win
    # Closing a dirty window opens a modal confirmation dialog, which would
    # block forever on the offscreen platform.
    win.view.mark_saved()
    win.close()


def test_default_docks(window) -> None:
    """UI-01: Project/Layers leftmost, Properties next to them, canvas rightmost."""
    assert window.project_panel.objectName() == "ProjectDock"
    assert window.layers_panel.objectName() == "LayersDock"
    assert window.properties_panel.objectName() == "PropertiesDock"
    left = Qt.DockWidgetArea.LeftDockWidgetArea
    assert window.dockWidgetArea(window.project_panel) == left
    assert window.dockWidgetArea(window.layers_panel) == left
    assert window.dockWidgetArea(window.properties_panel) == left
    assert not window.properties_panel.isFloating()


def test_properties_sits_between_project_column_and_canvas(window) -> None:
    """Properties must be to the right of Project/Layers but left of the canvas."""
    window.resize(1440, 900)
    project = window.project_panel.frameGeometry()
    properties = window.properties_panel.frameGeometry()
    canvas = window.view.frameGeometry()
    assert project.left() <= properties.left()
    assert properties.right() <= canvas.left() + 1
    assert canvas.width() > properties.width()


def test_add_mesh_and_delete(window, qtbot) -> None:
    mesh = Mesh(nx=20, ny=15, dx=20.0, dy=20.0)
    window._add_mesh(mesh)
    layout = window.view.document
    assert len(layout.meshes) == 1
    assert window.view.selection
    assert window.view.undo_stack.count >= 1
    window._delete_selected()
    assert len(window.view.document.meshes) == 0
    window._undo()
    assert len(window.view.document.meshes) == 1


def test_canvas_is_y_up(window) -> None:
    window._add_mesh(Mesh(nx=5, ny=5, dx=20.0, dy=20.0))
    transform = window.view.transform()
    assert transform.m22() < 0


def test_save_after_undo_persists_the_undone_state(window, tmp_path) -> None:
    """Undo replaces the canvas document object; saving must store what is shown."""
    from meshsketch_studio.services import persistence

    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    mesh_id = window.view.document.meshes[0].id
    original = window.view.document.mesh(mesh_id).origin
    window.view.clear_selection()

    window.view.begin_edit()
    window.view.document.mesh(mesh_id).origin = Vec2(50.0, 50.0)
    window.view.commit_edit("Move")
    assert window.view.document.mesh(mesh_id).origin.x == 50.0

    window._undo()
    assert window.view.document.mesh(mesh_id).origin.x == original.x

    path = tmp_path / "after_undo.msketch"
    window.current_path = path
    window._save()

    reloaded = persistence.load_project(path).project.active_layout
    assert reloaded.mesh(mesh_id) is not None
    assert reloaded.mesh(mesh_id).origin.x == original.x


def test_language_switch(window) -> None:
    window.settings.set("general.language", "en")
    window.translator.set_language("en")
    window.retranslate()
    assert "File" in window.menuBar().actions()[0].text()


def test_workspace_presets(window) -> None:
    window._apply_preset("canvas")
    assert not window.menuBar().isVisible()
    assert not window.project_panel.isVisible()
    window._apply_preset("full")
    assert window.menuBar().isVisible()
    assert window.properties_panel.isVisible()
    assert not window.properties_panel.isFloating()

    # the dual-screen preset floats Properties; the others dock it again
    window._apply_preset("dual")
    assert window.properties_panel.isFloating()
    window._apply_preset("comsol")
    assert not window.properties_panel.isFloating()
    assert window.layers_panel.isVisible()


def test_named_selection_set(window) -> None:
    from meshsketch_studio.core.document import SelectionSet

    window._add_mesh(Mesh(nx=5, ny=5, dx=20.0, dy=20.0))
    layout = window.view.document
    stored = SelectionSet(name="Cells", refs=list(window.view.selection))
    layout.selection_sets.append(stored)
    window._rebuild_selection_sets_menu()
    window.view.clear_selection()
    window._apply_selection_set(stored)
    assert window.view.selection


def test_transform_actions_align_and_scale(qtbot, tmp_path):
    from meshsketch_studio.core.entities import Shape
    from meshsketch_studio.core.mathutil import Vec2
    from meshsketch_studio.services.i18n import Translator
    from meshsketch_studio.services.settings import Settings
    from meshsketch_studio.ui.main_window import MainWindow

    settings = Settings(tmp_path / "settings.json")
    settings.set("general.confirm_delete", False)
    window = MainWindow(settings, Translator("zh"))
    layout = window.view.document
    a = Shape.from_world_rect(Vec2(0, 0), Vec2(10, 10))
    b = Shape.from_world_rect(Vec2(50, 20), Vec2(70, 40))
    window.view.begin_edit()
    layout.add_shape(a)
    layout.add_shape(b)
    window.view.commit_edit("Add shapes")
    window.view.set_selection({Ref.shape(a.id), Ref.shape(b.id)})
    window._align("left")
    assert a.bounding_box()[0] == pytest.approx(0)
    assert b.bounding_box()[0] == pytest.approx(0)
    window._scale_selection = lambda: None  # modal dialog not exercised here
    window.view.mark_saved()
    window.close()
    window.deleteLater()


def test_math_spin_box_accepts_expression(qtbot):
    from meshsketch_studio.ui.widgets import MathDoubleSpinBox

    spin = MathDoubleSpinBox()
    spin.setRange(0, 100000)
    spin.lineEdit().setText("20*5")
    spin.interpretText()
    assert spin.value() == pytest.approx(100.0)
    spin.lineEdit().setText("100/3")
    spin.interpretText()
    assert spin.value() == pytest.approx(100 / 3, abs=1e-3)


def test_style_brush_copy_and_paste(qtbot, tmp_path):
    from meshsketch_studio.core.entities import Shape
    from meshsketch_studio.core.document import Ref
    from meshsketch_studio.core.mathutil import Vec2
    from meshsketch_studio.services.i18n import Translator
    from meshsketch_studio.services.settings import Settings
    from meshsketch_studio.ui.main_window import MainWindow

    settings = Settings(tmp_path / "settings.json")
    settings.set("general.confirm_delete", False)
    window = MainWindow(settings, Translator("zh"))
    layout = window.view.document
    source = Shape.from_world_rect(Vec2(0, 0), Vec2(10, 10))
    target = Shape.from_world_rect(Vec2(20, 0), Vec2(30, 10))
    window.view.begin_edit()
    layout.add_shape(source)
    layout.add_shape(target)
    window.view.commit_edit("Add")
    source.style.fill_color = "#123456"
    source.style.stroke_width = 1.5
    window.view.set_selection({Ref.shape(source.id)})
    window._style_copy()
    window.view.set_selection({Ref.shape(target.id)})
    window._style_paste()
    assert target.style.fill_color == "#123456"
    assert target.style.stroke_width == pytest.approx(1.5)
    window.view.mark_saved()
    window.close()
    window.deleteLater()


def test_restore_autosave_file(qtbot, tmp_path):
    from meshsketch_studio.core.document import Project
    from meshsketch_studio.core.mesh import Mesh
    from meshsketch_studio.services import persistence
    from meshsketch_studio.services.i18n import Translator
    from meshsketch_studio.services.settings import Settings
    from meshsketch_studio.ui.main_window import MainWindow

    settings = Settings(tmp_path / "settings.json")
    settings.set("general.confirm_delete", False)
    window = MainWindow(settings, Translator("zh"))
    project = Project(name="Recovered")
    project.active_layout.add_mesh(Mesh(nx=4, ny=3, dx=10, dy=10))
    project.active_layout.name = "RecoveredLayout"
    manager = persistence.AutosaveManager(tmp_path / "autosaves")
    path = manager.save(project, None)
    assert window._restore_autosave(path) is True
    assert window.project.name == "Recovered"
    assert window.view.document.name == "RecoveredLayout"
    window.view.mark_saved()
    window.close()
    window.deleteLater()


def test_array_action_creates_copies(window, monkeypatch):
    from meshsketch_studio.core.entities import Shape
    from meshsketch_studio.core.mathutil import Vec2
    from meshsketch_studio.core.document import Ref
    from meshsketch_studio.ui.window import edit as edit_module

    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(10, 10))
    window.view.document.add_shape(shape)
    window.view.set_selection({Ref.shape(shape.id)})

    class FakeDialog:
        class DialogCode:
            Accepted = 1

        def __init__(self, tr, parent=None) -> None:
            pass

        def exec(self) -> int:
            return 1

        def options(self) -> dict:
            return {
                "mode": "rect", "rows": 2, "cols": 3, "dx": 50, "dy": 30,
                "count": 4, "radius": 50, "total_angle": 360, "rotate": True,
            }

    monkeypatch.setattr(edit_module, "ArrayDialog", FakeDialog)
    window._array_selection()
    assert len(window.view.document.shapes) == 6
    assert len(window.view.selection) == 5


def test_group_and_ungroup_actions(window):
    from meshsketch_studio.core.document import Ref
    from meshsketch_studio.core.entities import Shape
    from meshsketch_studio.core.mathutil import Vec2

    a = Shape.from_world_rect(Vec2(0, 0), Vec2(20, 20))
    b = Shape.from_world_rect(Vec2(40, 0), Vec2(60, 20))
    window.view.document.add_shape(a)
    window.view.document.add_shape(b)
    window.view.set_selection({Ref.shape(a.id), Ref.shape(b.id)})
    window._group_selection()

    layout = window.view.document
    assert len(layout.groups) == 1
    group = layout.groups[0]
    assert a.group_id == b.group_id == group.id
    assert set(window.view.selection) == {Ref.shape(a.id), Ref.shape(b.id)}

    window.view.set_selection({Ref.shape(a.id)})
    assert set(window.view.selection) == {Ref.shape(a.id), Ref.shape(b.id)}

    window._ungroup_selection()
    assert a.group_id == "" and b.group_id == ""
    assert layout.groups == []


def test_attach_annotation_action_and_follow(window):
    from meshsketch_studio.core.document import Annotation, Ref
    from meshsketch_studio.core.entities import Shape
    from meshsketch_studio.core.mathutil import Vec2

    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(20, 20))
    window.view.document.add_shape(shape)
    annotation = Annotation(kind="text", text="A", pos=Vec2(60, 60))
    window.view.document.add_annotation(annotation)
    window.view.set_selection({Ref.shape(shape.id), Ref.annotation(annotation.id)})
    window._attach_annotation()
    assert annotation.attach == Ref.shape(shape.id)

    window.view.begin_edit()
    shape.translate(15, 5)
    window.view.commit_edit("Move shape")
    assert annotation.pos == Vec2(75, 65)

    window.view.set_selection({Ref.annotation(annotation.id)})
    window._detach_annotation()
    assert annotation.attach is None


def test_highlight_selection_creates_and_clears_group(window, monkeypatch):
    from PySide6.QtGui import QColor

    from meshsketch_studio.core.document import Ref
    from meshsketch_studio.core.entities import Shape
    from meshsketch_studio.core.mathutil import Vec2

    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(30, 20))
    window.view.document.add_shape(shape)
    window.view.set_selection({Ref.shape(shape.id)})
    monkeypatch.setattr(
        "meshsketch_studio.ui.window.highlight.pick_color",
        lambda *args, **kwargs: "#FFC000",
    )
    window._highlight_selection()
    layout = window.view.document
    assert len(layout.highlights) == 1
    group = layout.highlights[0]
    assert group.color == "#FFC000"
    assert group.refs == [Ref.shape(shape.id)]

    window._toggle_highlights()
    assert group.visible is False
    window._toggle_highlights()
    assert group.visible is True

    window._clear_highlights()
    assert layout.highlights == []


def test_toolbar_is_movable(qtbot, tmp_path) -> None:
    window = MainWindow(Settings(tmp_path / "settings.json"), Translator("en"))
    qtbot.addWidget(window)
    assert window._toolbar.isMovable()
    assert window._toolbar.objectName() == "MainToolBar"
    window.view.mark_saved()
    window.close()


def test_floating_dock_is_brought_back_on_screen(qtbot, tmp_path) -> None:
    from PySide6.QtGui import QGuiApplication

    window = MainWindow(Settings(tmp_path / "settings.json"), Translator("en"))
    window.show()
    dock = window.project_panel
    dock.setFloating(True)
    dock.move(-20000, -20000)
    window._clamp_floating_docks()
    frame = dock.frameGeometry()
    assert any(screen.availableGeometry().intersects(frame) for screen in QGuiApplication.screens())
    dock.setFloating(False)
    window.view.mark_saved()
    window.close()


def test_regenerate_without_lost_refs_applies_without_prompt(window) -> None:
    window._add_mesh(Mesh(nx=10, ny=10, dx=10.0, dy=10.0))
    mesh = window.view.document.meshes[0]
    window.properties_panel._regenerate(mesh, 6, 6)
    assert (mesh.nx, mesh.ny) == (6, 6)


def test_regenerate_predicts_losses_before_applying(window) -> None:
    from meshsketch_studio.core.document import HighlightGroup

    window._add_mesh(Mesh(nx=10, ny=10, dx=10.0, dy=10.0))
    layout = window.view.document
    mesh = layout.meshes[0]
    layout.highlights.append(
        HighlightGroup(id="hg", name="g", refs=[Ref.cell(mesh.id, 9, 9)])
    )
    assert layout.predict_topology_impact(mesh.id, 5, 5) == {"highlights": 1, "selection_sets": 0}
    assert layout.predict_topology_impact(mesh.id, 10, 10) == {"highlights": 0, "selection_sets": 0}


def test_default_selection_target_is_geometry_object(window) -> None:
    """SEL-01: the default target is Geometry + Object."""
    filters = window.view.settings["selection_filters"]
    assert filters["geo"] == {"object": True, "edge": False, "point": False}
    assert filters["grid"] == {"node": False, "edge": False, "cell": False, "mesh": False}
    assert window._filter_category == "geometry"
    assert window._filter_subtype == "object"


def test_g_toggles_category_and_digits_pick_subtype(window) -> None:
    window._toggle_filter_category()
    assert window._filter_category == "grid"
    assert window._filter_subtype == "node"

    window._set_filter_subtype_index(2)
    assert window._filter_subtype == "cell"
    filters = window.view.settings["selection_filters"]
    assert filters["grid"] == {"node": False, "edge": False, "cell": True, "mesh": False}
    assert filters["geo"] == {"object": False, "edge": False, "point": False}

    window._toggle_filter_category()
    assert window._filter_category == "geometry"
    window._set_filter_subtype_index(0)
    assert window._filter_subtype == "point"


def test_whole_mesh_is_a_separate_target(window) -> None:
    window._set_filter_whole_mesh()
    filters = window.view.settings["selection_filters"]
    assert filters["grid"]["mesh"] is True
    assert not any(filters["grid"][k] for k in ("node", "edge", "cell"))
    assert not any(filters["geo"].values())


def test_grid_subtype_only_hits_that_subtype(window) -> None:
    window._add_mesh(Mesh(nx=5, ny=5, dx=20.0, dy=20.0))
    layout = window.view.document
    mesh = layout.meshes[0]
    centre = mesh.cell_center_world(2, 2)
    tolerance = window.view.pick_tolerance()

    window._apply_selection_filter("grid", "cell")
    hits = layout.hit_test_all(centre, tolerance, {"grid.cell"})
    assert [ref.kind for ref in hits] == ["cell"]

    window._apply_selection_filter("grid", "node")
    node = mesh.node_world(2, 2)
    hits = layout.hit_test_all(node, tolerance, {"grid.node"})
    assert [ref.kind for ref in hits] == ["node"]


def test_switching_target_drops_incompatible_selection_but_keeps_highlights(window) -> None:
    from meshsketch_studio.core.document import HighlightGroup

    window._add_mesh(Mesh(nx=5, ny=5, dx=20.0, dy=20.0))
    layout = window.view.document
    mesh = layout.meshes[0]
    cell = Ref.cell(mesh.id, 1, 1)
    layout.highlights.append(HighlightGroup(id="hg", name="g", refs=[cell]))
    window.view.set_selection([cell])

    window._apply_selection_filter("geometry", "object")
    assert window.view.selection == set()
    assert layout.highlights[0].refs == [cell]


def test_each_layout_keeps_its_own_undo_history(window) -> None:
    """ARC-01 / HIST-01: switching layouts must not discard history."""
    first = window.view.document
    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    window._add_mesh(Mesh(nx=2, ny=2, dx=10.0, dy=10.0))
    assert window.view.undo_stack.count == 2

    window._new_layout()
    second = window.view.document
    assert second is not first
    assert window.view.undo_stack.count == 0

    window._activate_layout(first)
    assert window.view.document is first
    assert window.view.undo_stack.count == 2
    window._undo()
    assert len(window.view.document.meshes) == 1


def test_camera_is_stored_per_layout_and_restored(window) -> None:
    first = window.view.document
    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    window.view.set_zoom(7.5)
    window.view.capture_camera()
    stored = first.camera
    assert stored.stored is True
    assert stored.scale == pytest.approx(7.5, rel=1e-6)

    window._new_layout()
    window._activate_layout(first)
    assert window.view.pixels_per_mm == pytest.approx(7.5, rel=1e-6)


def test_undo_history_is_not_shared_between_layouts(window) -> None:
    first = window.view.document
    window._add_mesh(Mesh(nx=2, ny=2, dx=10.0, dy=10.0))
    window._new_layout()
    window._add_mesh(Mesh(nx=3, ny=3, dx=10.0, dy=10.0))
    window._undo()
    # Undo restores a snapshot, so read the canvas document, not the old object.
    assert len(window.view.document.meshes) == 0
    window._activate_layout(first)
    assert len(window.view.document.meshes) == 1


def test_top_level_menus_match_ui05(window) -> None:
    """UI-05 lists thirteen top-level menus in a fixed order."""
    import re

    titles = [action.text() for action in window.menuBar().actions() if action.text()]
    titles = [re.sub(r"\(&.\)$", "", title).replace("&", "") for title in titles]
    expected = ["文件", "编辑", "几何", "网格", "选择", "变换", "样式", "标注",
                "视图", "导出", "工具", "设置", "帮助"]
    assert titles == expected


def test_recent_projects_menu_is_wired(window) -> None:
    window._rebuild_recent_menu()
    actions = window._recent_menu.actions()
    assert actions, "the recent-projects menu should never be empty"


def _panel_widgets(window, kind):
    """Every widget of a given Qt class inside the properties panel."""
    from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QPushButton

    cls = {"combo": QComboBox, "spin": QDoubleSpinBox, "button": QPushButton}[kind]
    return window.properties_panel.scroll.widget().findChildren(cls)


def test_mesh_panel_exposes_line_style_controls(window) -> None:
    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    mesh = window.view.document.meshes[0]
    assert window.view.selection  # the whole mesh is selected

    combos = _panel_widgets(window, "combo")
    datas = {c.currentData() for c in combos}
    assert mesh.style.line_style == "dash"     # the default for a new mesh
    assert "dash" in datas           # line style combo is present, on the default
    assert "square" in datas         # node shape combo is present
    assert "circle" in datas

    line_combo = next(c for c in combos if c.currentData() == mesh.style.line_style)
    line_combo.setCurrentIndex(line_combo.findData("solid"))
    assert mesh.style.line_style == "solid"


def test_mesh_panel_exposes_line_opacity(window) -> None:
    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    mesh = window.view.document.meshes[0]
    spins = _panel_widgets(window, "spin")
    values = {round(s.value(), 3) for s in spins}
    assert round(mesh.style.line_opacity, 3) in values


def test_shape_panel_exposes_stroke_opacity_and_anchor(window) -> None:
    from meshsketch_studio.core.entities import Shape

    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(100, 60), "rect")
    window.view.begin_edit()
    window.view.document.add_shape(shape)
    window.view.commit_edit("Add")
    window.view.set_selection({Ref.shape(shape.id)})

    combos = _panel_widgets(window, "combo")
    anchor_combo = next(c for c in combos if c.findData("bottom_left") >= 0)
    before = shape.bounding_box()
    anchor_combo.setCurrentIndex(anchor_combo.findData("bottom_left"))
    assert shape.anchor == "bottom_left"
    # Changing the reference point must not move the shape.
    assert shape.bounding_box() == pytest.approx(before, abs=1e-6)

    assert shape.style.stroke_opacity == 1.0


def test_selecting_a_cell_shows_element_information(window) -> None:
    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    mesh = window.view.document.meshes[0]
    window.view.set_selection({Ref.cell(mesh.id, 1, 1)})
    window._refresh_all()
    text = window.properties_panel.scroll.widget().findChildren(type(window.coords_label))
    joined = " ".join(label.text() for label in text)
    assert "(1, 1)" in joined
    assert "100.000" in joined   # area = 10 x 10 mm


def _find_tree_item(window, group_id):
    from PySide6.QtWidgets import QTreeWidgetItem
    from meshsketch_studio.ui.panels.project_panel import ROLE_ID, ROLE_KIND

    root = window.project_panel.tree.invisibleRootItem()

    def walk(item):
        for i in range(item.childCount()):
            child = item.child(i)
            if (child.data(0, ROLE_KIND) == "highlight"
                    and str(child.data(0, ROLE_ID)) == group_id):
                return child
            found = walk(child)
            if found is not None:
                return found
        return None

    return walk(root)


def test_new_highlight_group_switches_canvas_into_picking(window) -> None:
    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    window._new_highlight_group()
    layout = window.view.document
    assert len(layout.highlights) == 1
    group = layout.highlights[0]
    assert group.kind == "manual"
    assert window._active_highlight_group == group.id
    assert window.view.tools.active_name == "highlight"


def test_clicking_a_cell_adds_and_removes_it_from_the_group(window, qtbot) -> None:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    window._new_highlight_group()
    mesh = window.view.document.meshes[0]
    group = window.view.document.highlights[0]
    centre = mesh.cell_center_world(1, 1)

    def click(world):
        pos = window.view.mapFromScene(QPointF(world.x, world.y))
        for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            event = QMouseEvent(kind, QPointF(pos),
                                QPointF(window.view.viewport().mapToGlobal(pos)),
                                Qt.MouseButton.LeftButton,
                                Qt.MouseButton.LeftButton if kind == QEvent.Type.MouseButtonPress
                                else Qt.MouseButton.NoButton,
                                Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(window.view.viewport(), event)

    click(centre)
    assert [r.kind for r in group.refs] == ["cell"]
    click(centre)
    assert group.refs == []


def test_highlight_group_panel_lists_members_with_numbers(window) -> None:
    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    window._new_highlight_group()
    mesh = window.view.document.meshes[0]
    group = window.view.document.highlights[0]
    window.view.begin_edit()
    group.refs.append(Ref.cell(mesh.id, 2, 1))
    window.view.commit_edit("test")
    window._refresh_all()

    labels = window.properties_panel.scroll.widget().findChildren(type(window.coords_label))
    texts = [label.text() for label in labels]
    assert any("#7 (2, 1)" in text for text in texts)
    assert any(text == "1" for text in texts)


def test_disable_and_enable_a_highlight_group(window) -> None:
    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    window._new_highlight_group()
    group = window.view.document.highlights[0]
    window._on_highlight_action("toggle", group.id)
    assert group.visible is False
    window._on_highlight_action("toggle", group.id)
    assert group.visible is True


def test_disable_all_highlights_is_undoable(window) -> None:
    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    window._new_highlight_group()
    window._on_category_action("disable_all_highlights", "")
    assert all(not g.visible for g in window.view.document.highlights)
    window._undo()
    assert window.view.document.highlights[0].visible is True


def test_tree_shows_highlight_groups_and_selecting_one_enters_picking(window) -> None:
    from meshsketch_studio.ui.panels.project_panel import ROLE_REF

    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    window._new_highlight_group()
    group = window.view.document.highlights[0]

    item = _find_tree_item(window, group.id)
    assert item is not None, "the highlight group must appear in the tree"
    # The node of the group just created is selected and picking is active.
    assert item.isSelected()
    assert window._active_highlight_group == group.id
    assert window.view.tools.active_name == "highlight"

    # A rebuild must keep that node selected, otherwise the tree and the
    # properties panel would disagree about what is being edited.
    window._refresh_all()
    item = _find_tree_item(window, group.id)
    assert item is not None and item.isSelected()
    assert window._active_highlight_group == group.id

    # Selecting the mesh node leaves picking mode.
    def find_ref(node):
        for i in range(node.childCount()):
            child = node.child(i)
            ref = child.data(0, ROLE_REF)
            if ref is not None and getattr(ref, "kind", "") == "mesh":
                return child
            found = find_ref(child)
            if found is not None:
                return found
        return None

    mesh_item = find_ref(window.project_panel.tree.invisibleRootItem())
    assert mesh_item is not None
    item.setSelected(False)
    mesh_item.setSelected(True)
    assert window._active_highlight_group == ""
    assert window.view.tools.active_name == "select"


def test_shape_highlight_group_fills_itself_from_the_overlap(window) -> None:
    from meshsketch_studio.core.entities import Shape

    window._add_mesh(Mesh(nx=10, ny=10, dx=10.0, dy=10.0))
    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(30, 10), "rect")
    window.view.begin_edit()
    window.view.document.add_shape(shape)
    window.view.commit_edit("Add shape")

    window._new_highlight_group(shape.id)
    layout = window.view.document
    group = next(g for g in layout.highlights if g.kind == "shape")
    assert group.shape_id == shape.id
    assert group.refs, "the overlap must be computed immediately"
    assert all(r.kind == "cell" for r in group.refs)


def test_moving_the_shape_recomputes_and_drops_manual_edits(window) -> None:
    from meshsketch_studio.core.entities import Shape
    from meshsketch_studio.core.highlight import toggle

    window._add_mesh(Mesh(nx=10, ny=10, dx=10.0, dy=10.0))
    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(30, 10), "rect")
    window.view.begin_edit()
    window.view.document.add_shape(shape)
    window.view.commit_edit("Add shape")
    window._new_highlight_group(shape.id)
    layout = window.view.document
    group = next(g for g in layout.highlights if g.kind == "shape")

    # A manual removal while the shape is still.
    far = Ref.cell(layout.meshes[0].id, 9, 9)
    window.view.begin_edit()
    toggle(layout, group, far)
    window.view.commit_edit("manual")
    assert far in group.refs

    # Moving the shape recomputes the overlap and drops the manual edit.
    window.view.begin_edit()
    shape.move_to(Vec2(0, 50))
    window.view.commit_edit("Move")
    assert far not in group.refs
    assert group.refs, "the new overlap must be computed" 


def test_deleting_the_shape_deletes_its_highlight_group(window) -> None:
    from meshsketch_studio.core.entities import Shape

    window._add_mesh(Mesh(nx=10, ny=10, dx=10.0, dy=10.0))
    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(30, 10), "rect")
    window.view.begin_edit()
    window.view.document.add_shape(shape)
    window.view.commit_edit("Add shape")
    window._new_highlight_group(shape.id)
    assert any(g.kind == "shape" for g in window.view.document.highlights)

    window._delete_refs([Ref.shape(shape.id)])
    assert not any(g.kind == "shape" for g in window.view.document.highlights)


def test_new_layout_starts_with_the_six_default_layers(window) -> None:
    from meshsketch_studio.core.document import Layout

    layout = Layout()
    names = [layer.name for layer in layout.layers]
    assert names == ["平板 / 背景", "网格线", "网格节点", "组件", "永久高亮", "标注"]
    assert [layer.role for layer in layout.layers] == [
        "plate", "grid_line", "grid_node", "component", "highlight", "annotation",
    ]


def test_objects_land_on_their_role_layer(window) -> None:
    from meshsketch_studio.core.entities import Shape

    window._add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    layout = window.view.document
    mesh = layout.meshes[0]
    assert layout.object_layer(mesh).role == "grid_line"

    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(20, 10), "rect")
    window.view.begin_edit()
    layout.add_shape(shape)
    window.view.commit_edit("Add shape")
    assert layout.object_layer(shape).role == "component"


def test_layer_table_has_one_row_per_layer_with_four_switches(window) -> None:
    table = window.layers_panel.table
    assert table.columnCount() == 5
    assert table.topLevelItemCount() == len(window.view.document.layers)
    row = table.topLevelItem(0)
    for column in (1, 2, 3, 4):
        assert row.text(column) == ""
        assert row.flags() & Qt.ItemFlag.ItemIsUserCheckable


def test_layer_table_switch_edits_the_model(window) -> None:
    table = window.layers_panel.table
    row = table.topLevelItem(0)
    layout = window.view.document
    layer = layout.layer(row.data(0, Qt.ItemDataRole.UserRole))
    assert layer is not None
    before = layer.visible
    row.setCheckState(1, Qt.CheckState.Unchecked if before else Qt.CheckState.Checked)
    assert layer.visible is not before


def test_layout_tabs_follow_the_project(window) -> None:
    tabs = window._layout_tabs
    assert tabs.count() == 1
    window._new_layout()
    assert tabs.count() == 2
    assert window.view.document is window.project.layouts[-1]
    tabs.setCurrentIndex(0)
    assert window.view.document is window.project.layouts[0]


def test_mesh_numbering_renders_without_crashing(window) -> None:
    """Numbering used a device-less QFontMetricsF, which crashes headless."""
    window._add_mesh(Mesh(nx=4, ny=3, dx=20.0, dy=20.0))
    mesh = window.view.document.meshes[0]
    mesh.style.show_node_numbers = True
    mesh.style.show_cell_numbers = True
    mesh.style.show_edge_numbers = True
    window.view.viewport().update()
    window.repaint()


def test_text_annotation_renders_without_crashing(window) -> None:
    from meshsketch_studio.core.document import Annotation

    window.view.begin_edit()
    window.view.document.add_annotation(Annotation(kind="text", text="hello"))
    window.view.document.add_annotation(Annotation(kind="numbering", text="1"))
    window.view.commit_edit("Add annotations")
    window.view.viewport().update()
    window.repaint()


def test_scale_bar_and_legend_are_drawn(window) -> None:
    window._add_mesh(Mesh(nx=4, ny=3, dx=20.0, dy=20.0))
    window._new_highlight_group()
    window.view.viewport().update()
    window.repaint()          # would crash if the legend or scale bar were unsafe


def test_layers_dock_sits_under_project_only(window) -> None:
    """Layers belongs under Project, not under the whole left area."""
    window.resize(1440, 900)
    project = window.project_panel.frameGeometry()
    layers = window.layers_panel.frameGeometry()
    properties = window.properties_panel.frameGeometry()
    canvas = window.view.frameGeometry()
    assert abs(layers.width() - project.width()) <= 2
    assert layers.top() >= project.bottom() - 1
    assert layers.right() <= project.right() + 2
    assert properties.left() >= project.right() - 1
    assert properties.height() > layers.height() + 100
    assert properties.right() <= canvas.left() + 1
    # the layer table's first column is the layer's name
    assert window.layers_panel.table.headerItem().text(0) == "名称"
    assert not window.layers_panel.table.horizontalScrollBar().isVisible()


def test_tree_draws_a_guide_line_for_each_level(qtbot) -> None:
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

    from meshsketch_studio.ui.panels.project_panel import GuidedTree

    def build(tree):
        tree.setHeaderHidden(True)
        tree.setIndentation(18)
        root = QTreeWidgetItem(["root"])
        tree.addTopLevelItem(root)
        for name in ("first", "second"):
            parent = QTreeWidgetItem([name])
            root.addChild(parent)
            for child in ("a", "b"):
                parent.addChild(QTreeWidgetItem([child]))
        tree.expandAll()
        tree.resize(220, 220)
        tree.show()
        qtbot.waitExposed(tree)

    def guide_pixels(tree) -> int:
        image = tree.grab().toImage()
        colour = QColor(GuidedTree.GUIDE_COLOR)
        return sum(
            1 for y in range(image.height()) for x in range(image.width())
            if image.pixelColor(x, y) == colour
        )

    guided = GuidedTree()
    qtbot.addWidget(guided)
    build(guided)
    # Every row carries one guide per ancestor: the root's column on all six
    # rows below it, and each parent's column on the two rows below that
    # parent.  1 + 2 + 2 + 1 + 2 + 2 = 10 rows of line.
    row_height = guided.visualItemRect(guided.topLevelItem(0)).height()
    assert guide_pixels(guided) == 10 * row_height

    plain = QTreeWidget()
    qtbot.addWidget(plain)
    build(plain)
    assert guide_pixels(plain) == 0


def test_workspace_is_restored_after_a_restart(tmp_path, qtbot) -> None:
    """The dock arrangement is saved on close and comes back on the next start."""
    from PySide6.QtWidgets import QApplication

    settings = Settings(tmp_path / "settings.json")
    settings.set("general.confirm_delete", False)
    first = MainWindow(settings, Translator("zh"))
    first.resize(1440, 900)
    first.show()
    qtbot.waitExposed(first)
    assert first.layers_panel.isVisible()
    first.layers_panel.hide()               # the user closes the layers dock
    QApplication.processEvents()
    first.view.mark_saved()
    first.close()
    assert settings.get("layout.state_b64"), "closing must store the arrangement"

    second = MainWindow(settings, Translator("zh"))
    second.resize(1440, 900)
    second.show()
    qtbot.waitExposed(second)
    assert not second.layers_panel.isVisible()
    assert second.project_panel.isVisible()
    second.view.mark_saved()
    second.close()

    # with the preference off the default arrangement is used instead
    settings.set("general.restore_workspace", False)
    third = MainWindow(settings, Translator("zh"))
    third.resize(1440, 900)
    third.show()
    qtbot.waitExposed(third)
    assert third.layers_panel.isVisible()
    third.view.mark_saved()
    third.close()
