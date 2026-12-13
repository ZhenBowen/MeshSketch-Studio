from __future__ import annotations

import json

from pathlib import Path

import pytest

from meshsketch_studio.core.document import Document, Project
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
    shape.style.fill_enabled = True        # the scenario is an opaque shape
    hits = layout.hit_test(Vec2(10, 10), 1.0, {"grid.node"})
    assert any(ref.kind == "node" for ref in hits)
    shape_hits = layout.hit_test(Vec2(10, 10), 1.0, {"geo.object"})
    assert shape_hits and shape_hits[0].kind == "shape"


def test_hit_test_respects_selectable_and_visible() -> None:
    layout = sample_layout()
    # The mesh lives on the grid-line layer, not on the lowest one.
    layer = layout.object_layer(layout.meshes[0])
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


def test_project_roundtrip_keeps_ids_layers_annotations_and_sets(tmp_path) -> None:
    from meshsketch_studio.core.document import Annotation, HighlightGroup, Ref, SelectionSet
    from meshsketch_studio.core.style import AnnotationStyle
    from meshsketch_studio.core.ids import new_id
    from meshsketch_studio.core.mathutil import Vec2
    from meshsketch_studio.core.mesh import Mesh
    from meshsketch_studio.services import persistence

    project = Project()
    layout = project.active_layout
    mesh = Mesh(nx=3, ny=2, dx=10, dy=10, name="Rotated", rotation=90.0)
    layout.add_mesh(mesh)
    annotation = Annotation(id=new_id("an"), kind="text", text="A", pos=Vec2(5, 5),
                            style=AnnotationStyle(font_size=12))
    layout.add_annotation(annotation)
    mesh_ref = Ref.mesh(mesh.id)
    layout.highlights.append(HighlightGroup(id=new_id("hg"), name="Red", color="#FF0000",
                                            refs=[mesh_ref]))
    layout.selection_sets.append(SelectionSet(id=new_id("ss"), name="Set 1", refs=[mesh_ref]))
    path = tmp_path / "full.msketch"
    persistence.save_project(project, path)
    loaded = persistence.load_project(path).project
    original = layout.to_dict()
    restored = loaded.active_layout.to_dict()
    assert restored["meshes"][0]["id"] == mesh.id
    assert restored["meshes"][0]["rotation"] == 90.0
    assert restored["annotations"][0]["id"] == annotation.id
    assert Ref.from_dict(restored["selection_sets"][0]["refs"][0]).mesh_id == mesh.id
    assert original["layers"][0]["id"] == restored["layers"][0]["id"]


def test_mesh_regeneration_drops_out_of_range_refs():
    """MESH-04: an old index must never silently re-point at a different cell."""
    from meshsketch_studio.core.document import HighlightGroup, Ref, SelectionSet
    from meshsketch_studio.core.mesh import Mesh

    layout = Document()
    mesh = Mesh(nx=10, ny=10, dx=10, dy=10)
    layout.add_mesh(mesh)
    stale = Ref.cell(mesh.id, 9, 9)
    group = HighlightGroup(id="hg", name="g", refs=[stale])
    selection = SelectionSet(id="ss", name="s", refs=[stale])
    layout.highlights.append(group)
    layout.selection_sets.append(selection)

    mesh.set_counts(5, 5)
    assert layout.prune_invalid_refs() == 2
    assert group.refs == []
    assert selection.refs == []
    assert layout.normalize_ref(stale) is None


def test_mesh_regeneration_keeps_refs_that_are_still_valid():
    from meshsketch_studio.core.document import HighlightGroup, Ref
    from meshsketch_studio.core.mesh import Mesh

    layout = Document()
    mesh = Mesh(nx=10, ny=10, dx=10, dy=10)
    layout.add_mesh(mesh)
    kept = Ref.cell(mesh.id, 2, 3)
    group = HighlightGroup(id="hg", name="g", refs=[kept])
    layout.highlights.append(group)

    mesh.set_counts(5, 5)
    assert layout.prune_invalid_refs() == 0
    assert group.refs == [kept]


def test_topology_impact_counts_refs_that_would_be_lost():
    from meshsketch_studio.core.document import HighlightGroup, Ref, SelectionSet
    from meshsketch_studio.core.mesh import Mesh

    layout = Document()
    mesh = Mesh(nx=10, ny=10, dx=10, dy=10)
    layout.add_mesh(mesh)
    layout.highlights.append(
        HighlightGroup(id="hg", name="g", refs=[Ref.cell(mesh.id, 9, 9), Ref.cell(mesh.id, 1, 1)])
    )
    layout.selection_sets.append(
        SelectionSet(id="ss", name="s", refs=[Ref.cell(mesh.id, 8, 8)])
    )

    mesh.set_counts(5, 5)
    impact = layout.topology_impact(mesh.id)
    assert impact == {"highlights": 1, "selection_sets": 1}


def test_migration_keeps_original_file_as_backup(tmp_path, monkeypatch) -> None:
    from meshsketch_studio.services import persistence

    project = Project(name="Legacy")
    payload = json.loads(persistence.serialize_project(project))
    payload["schema_version"] = 1
    path = tmp_path / "legacy.msketch"
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(persistence, "SCHEMA_VERSION", 2)
    result = persistence.load_project(path)
    assert result.migrated is True
    assert result.header["original_schema"] == 1
    backup = tmp_path / "legacy.msketch.schema1.bak"
    assert backup.exists()
    assert json.loads(backup.read_text(encoding="utf-8"))["schema_version"] == 1


def test_shape_stroke_opacity_roundtrips_and_defaults_for_old_files() -> None:
    """The border-opacity field is new; older files must still load."""
    from meshsketch_studio.core.entities import Shape
    from meshsketch_studio.core.style import ShapeStyle

    style = ShapeStyle(stroke_opacity=0.25)
    restored = ShapeStyle.from_dict(style.to_dict())
    assert restored.stroke_opacity == 0.25

    legacy = ShapeStyle.from_dict({"stroke_color": "#112233"})
    assert legacy.stroke_opacity == 1.0

    shape = Shape.from_world_rect(Vec2(0, 0), Vec2(10, 10), "rect")
    shape.style.stroke_opacity = 0.4
    again = Shape.from_dict(shape.to_dict())
    assert again.style.stroke_opacity == 0.4
