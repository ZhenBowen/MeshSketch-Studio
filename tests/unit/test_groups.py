"""Object grouping (acceptance A16)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from meshsketch_studio.core.document import Layout, Project, Ref
from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.services import persistence


def _layout_with_pair() -> tuple[Layout, Shape, Shape]:
    layout = Layout()
    a = layout.add_shape(Shape.from_world_rect(Vec2(0, 0), Vec2(20, 20)))
    b = layout.add_shape(Shape.from_world_rect(Vec2(40, 0), Vec2(60, 20)))
    return layout, a, b


def test_group_assigns_members_and_expands_selection() -> None:
    layout, a, b = _layout_with_pair()
    group = layout.group_objects("Pair", [Ref.shape(a.id), Ref.shape(b.id)])
    assert a.group_id == b.group_id == group.id
    assert layout.members_of(group.id) == [Ref.shape(a.id), Ref.shape(b.id)]
    expanded = layout.expand_refs([Ref.shape(b.id)])
    assert set(expanded) == {Ref.shape(a.id), Ref.shape(b.id)}
    assert layout.validate() == []


def test_ungroup_clears_membership_and_removes_empty_group() -> None:
    layout, a, b = _layout_with_pair()
    group = layout.group_objects("Pair", [Ref.shape(a.id), Ref.shape(b.id)])
    assert layout.ungroup_refs([Ref.shape(a.id), Ref.shape(b.id)]) == 1
    assert a.group_id == "" and b.group_id == ""
    assert layout.group(group.id) is None


def test_deleting_group_member_cleans_dangling_membership() -> None:
    layout, a, b = _layout_with_pair()
    group = layout.group_objects("Pair", [Ref.shape(a.id), Ref.shape(b.id)])
    layout.remove_refs([Ref.shape(a.id)])
    assert b.group_id == group.id  # group still has one member
    layout.remove_refs([Ref.shape(b.id)])
    assert layout.group(group.id) is None


def test_group_survives_project_roundtrip(tmp_path) -> None:
    layout, a, b = _layout_with_pair()
    group = layout.group_objects("Pair", [Ref.shape(a.id), Ref.shape(b.id)])
    project = Project()
    project.layouts = [layout]
    project.active_layout_id = layout.id
    path = tmp_path / "grouped.msketch"
    persistence.save_project(project, path)
    loaded = persistence.load_project(path).project.active_layout
    assert loaded.group(group.id) is not None
    assert loaded.shape(a.id).group_id == group.id
    assert set(loaded.members_of(group.id)) == {Ref.shape(a.id), Ref.shape(b.id)}
