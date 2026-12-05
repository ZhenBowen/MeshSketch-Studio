from __future__ import annotations

from pathlib import Path

import pytest

from meshsketch_studio.core.document import Document
from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.core.mesh import Mesh
from meshsketch_studio.core.undo import UndoStack
from meshsketch_studio.services import persistence


def sample_layout() -> Document:
    layout = Document()
    layout.add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0, name="Plate"))
    layout.add_shape(Shape.from_world_rect(Vec2(5, 5), Vec2(25, 20), "rect"))
    return layout


def test_hit_test_opaque_shape_does_not_hide_grid_a11() -> None:
    layout = sample_layout()
    shape = layout.shapes[0]
    assert shape.style.fill_enabled
    hits = layout.hit_test(Vec2(10, 10), 1.0, {"grid.node"})
    assert any(ref.kind == "node" for ref in hits)
    shape_hits = layout.hit_test(Vec2(10, 10), 1.0, {"geo.object"})
    assert shape_hits and shape_hits[0].kind == "shape"


def test_hit_test_respects_selectable_and_visible() -> None:
    layout = sample_layout()
    layer = layout.default_layer()
    layer.selectable = False
    assert not layout.hit_test(Vec2(10, 10), 1.0, {"grid.node"})
    layer.selectable = True
    layer.visible = False
    assert not layout.hit_test(Vec2(10, 10), 1.0, {"grid.node"})


def test_undo_redo_snapshots() -> None:
    stack = UndoStack(capacity=10)
    stack.push({"value": 1}, {"value": 2}, "change")
    assert stack.can_undo and stack.undo_label == "change"
    assert stack.is_dirty
    assert stack.undo() == {"value": 1}
    assert not stack.can_undo and stack.can_redo
    assert stack.redo() == {"value": 2}
    stack.mark_saved()
    assert not stack.is_dirty
    stack.undo()
    assert stack.is_dirty


def test_undo_capacity_limits_history() -> None:
    stack = UndoStack(capacity=2)
    for i in range(5):
        stack.push({"v": i}, {"v": i + 1}, f"step{i}")
    assert stack.count == 2
    assert stack.can_undo


def test_save_load_roundtrip(tmp_path: Path) -> None:
    project = persistence.Project()
    layout = sample_layout()
    project.layouts[0] = layout
    project.active_layout_id = layout.id
    target = tmp_path / "demo.msketch"
    persistence.save_project(project, target)
    assert target.exists()
    result = persistence.load_project(target)
    loaded = result.project
    assert len(loaded.layouts) == 1
    assert len(loaded.layouts[0].meshes) == 1
    assert len(loaded.layouts[0].shapes) == 1
    assert loaded.layouts[0].meshes[0].name == "Plate"
    assert not result.warnings


def test_load_rejects_non_json(tmp_path: Path) -> None:
    bad = tmp_path / "bad.msketch"
    bad.write_text("not json", encoding="utf-8")
    with pytest.raises(persistence.ProjectLoadError):
        persistence.load_project(bad)


def test_autosave_prunes(tmp_path: Path) -> None:
    project = persistence.Project()
    manager = persistence.AutosaveManager(tmp_path, max_backups=2)
    for index in range(4):
        manager.save(project, Path(f"doc{index}.msketch"))
    files = manager.list_files("doc3")
    assert len(files) <= 2
