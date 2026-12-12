"""Stacking order: one sequence over every object, whatever its kind or layer."""

from __future__ import annotations

import pytest

from meshsketch_studio.core.document import Annotation, HighlightGroup, Layout, Ref
from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.core.mesh import Mesh


def build() -> Layout:
    layout = Layout(name="stack")
    layout.add_mesh(Mesh(nx=4, ny=3, dx=10.0, dy=10.0))
    layout.add_shape(Shape.from_world_rect(Vec2(0, 0), Vec2(20, 10), "rect"))
    layout.add_shape(Shape.from_world_rect(Vec2(5, 5), Vec2(25, 15), "rect"))
    layout.highlights.append(HighlightGroup(name="group", refs=[Ref.cell(layout.meshes[0].id, 0, 0)]))
    layout.add_annotation(Annotation(kind="text", text="note"))
    return layout


def keys(layout: Layout) -> list[str]:
    order = layout.stack_order()
    return [key.split(":", 1)[0] for key in order]


def test_default_order_is_meshes_shapes_highlights_annotations() -> None:
    layout = build()
    assert keys(layout) == ["mesh", "shape", "shape", "highlight", "annotation"]


def test_move_up_and_down_step_one_object_at_a_time() -> None:
    layout = build()
    shape = layout.shapes[0]
    key = f"shape:{shape.id}"
    assert layout.stack_move(key, "up")
    assert layout.stack_order() == [
        f"mesh:{layout.meshes[0].id}", f"shape:{layout.shapes[1].id}", key,
        f"highlight:{layout.highlights[0].id}", f"annotation:{layout.annotations[0].id}",
    ]
    assert layout.stack_move(key, "down")
    assert layout.stack_order()[1] == key


def test_top_and_bottom_move_relative_to_every_object() -> None:
    layout = build()
    shape = layout.shapes[0]
    key = f"shape:{shape.id}"
    assert layout.stack_move(key, "top")
    assert layout.stack_order()[-1] == key
    assert layout.stack_move(key, "bottom")
    assert layout.stack_order()[0] == key
    # only that object moved
    assert layout.stack_order()[1:] == [
        f"mesh:{layout.meshes[0].id}", f"shape:{layout.shapes[1].id}",
        f"highlight:{layout.highlights[0].id}", f"annotation:{layout.annotations[0].id}",
    ]


def test_moving_beyond_the_end_reports_no_change() -> None:
    layout = build()
    annotation = layout.annotations[0]
    mesh = layout.meshes[0]
    assert layout.stack_move(f"annotation:{annotation.id}", "up") is False
    assert layout.stack_move(f"annotation:{annotation.id}", "top") is False
    assert layout.stack_move(f"mesh:{mesh.id}", "down") is False
    assert layout.stack_move(f"mesh:{mesh.id}", "bottom") is False
    assert layout.stack_move("shape:missing", "up") is False
    assert layout.stack_move(f"mesh:{mesh.id}", "sideways") is False
    assert layout.stack == [], "a move that changed nothing leaves the stored order alone"


def test_top_and_bottom_on_a_single_object_report_no_change() -> None:
    layout = Layout(name="one")
    layout.add_shape(Shape.from_world_rect(Vec2(0, 0), Vec2(1, 1), "rect"))
    assert layout.stack_move(f"shape:{layout.shapes[0].id}", "top") is False
    assert layout.stack_move(f"shape:{layout.shapes[0].id}", "down") is False


def test_position_and_name() -> None:
    layout = build()
    key = f"highlight:{layout.highlights[0].id}"
    assert layout.stack_position(key) == (3, 5)
    assert layout.stack_name(key) == "group"
    assert layout.stack_position("shape:missing") == (-1, 5)
    assert layout.stack_name("mesh:missing") == "mesh:missing"


def test_a_new_object_goes_above_its_own_kind_and_disturbs_nothing() -> None:
    layout = build()
    shape = layout.shapes[0]
    assert layout.stack_move(f"shape:{shape.id}", "top")
    before = layout.stack_order()

    late_shape = layout.add_shape(Shape.from_world_rect(Vec2(50, 50), Vec2(60, 60), "rect"))
    late_mesh = layout.add_mesh(Mesh(nx=2, ny=2, dx=5.0, dy=5.0))
    after = layout.stack_order()
    # the existing objects keep their relative order
    assert [k for k in after if k in before] == before
    assert len(after) == len(before) + 2
    # the new shape sits above the other shapes (the one moved to the top)
    assert after.index(f"shape:{late_shape.id}") > after.index(f"shape:{shape.id}")
    # the new mesh stays with the meshes, below every shape
    assert after.index(f"mesh:{late_mesh.id}") < after.index(f"shape:{shape.id}")


def test_entries_for_deleted_objects_are_ignored_and_dropped() -> None:
    layout = build()
    shape = layout.shapes[0]
    key = f"shape:{shape.id}"
    layout.stack_move(key, "top")
    layout.remove_refs([Ref.shape(shape.id)])
    assert key not in layout.stack_order()
    assert all("missing" not in k for k in layout.stack_order())
    # the stored list is cleaned the next time the order is rewritten
    layout.stack_move(f"mesh:{layout.meshes[0].id}", "up")
    assert key not in layout.stack


def test_order_survives_a_round_trip_a_clone_and_the_project_file(tmp_path) -> None:
    from meshsketch_studio.core.document import Project
    from meshsketch_studio.services import persistence

    layout = build()
    shape = layout.shapes[0]
    layout.stack_move(f"shape:{shape.id}", "top")
    expected = layout.stack_order()

    restored = Layout.from_dict(layout.to_dict())
    assert restored.stack_order() == expected

    # The clone has new ids; mapped back to the originals it is the same order.
    clone = layout.clone()
    original_of = {
        f"{kind}:{copy.id}": f"{kind}:{original.id}"
        for kind, originals, copies in (
            ("mesh", layout.meshes, clone.meshes),
            ("shape", layout.shapes, clone.shapes),
            ("highlight", layout.highlights, clone.highlights),
            ("annotation", layout.annotations, clone.annotations),
        )
        for original, copy in zip(originals, copies)
    }
    assert [original_of[key] for key in clone.stack_order()] == expected

    project = Project(layouts=[layout])
    path = tmp_path / "stack.msketch"
    persistence.save_project(project, path)
    reloaded = persistence.load_project(path).project.active_layout
    assert reloaded.stack_order() == expected
