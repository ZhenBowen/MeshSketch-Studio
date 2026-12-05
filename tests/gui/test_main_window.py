from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt

from meshsketch_studio.core.mathutil import Vec2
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
    assert window.project_panel.objectName() == "ProjectDock"
    assert window.layers_panel.objectName() == "LayersDock"
    assert window.properties_panel.objectName() == "PropertiesDock"
    assert window.dockWidgetArea(window.project_panel) == Qt.DockWidgetArea.LeftDockWidgetArea
    assert window.dockWidgetArea(window.layers_panel) == Qt.DockWidgetArea.LeftDockWidgetArea
    assert window.dockWidgetArea(window.properties_panel) == Qt.DockWidgetArea.RightDockWidgetArea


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
