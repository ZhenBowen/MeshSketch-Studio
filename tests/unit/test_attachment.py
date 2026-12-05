"""Annotations that follow the object they are attached to (A27)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from meshsketch_studio.core.document import Annotation, Layout, Project, Ref
from meshsketch_studio.core.entities import Shape
from meshsketch_studio.core.mathutil import Vec2
from meshsketch_studio.services import persistence


def _fixture() -> tuple[Layout, Shape, Annotation]:
    layout = Layout()
    shape = layout.add_shape(Shape.from_world_rect(Vec2(50, 30), Vec2(70, 40)))
    annotation = Annotation(kind="text", text="A", pos=Vec2(100, 100), end=Vec2(120, 100))
    layout.add_annotation(annotation)
    return layout, shape, annotation


def test_attached_annotation_follows_shape_move() -> None:
    layout, shape, annotation = _fixture()
    layout.attach_annotation(annotation, Ref.shape(shape.id))
    offset = annotation.attach_offset
    shape.translate(10, 25)
    assert layout.refresh_attachments() == 1
    assert annotation.pos == Vec2(110, 125)
    assert annotation.attach_offset == offset
    assert annotation.end == Vec2(130, 125)


def test_move_annotation_updates_attachment_offset() -> None:
    layout, shape, annotation = _fixture()
    layout.attach_annotation(annotation, Ref.shape(shape.id))
    layout.move_annotation(annotation, Vec2(140, 160))
    shape.translate(-20, -10)
    layout.refresh_attachments()
    assert annotation.pos == Vec2(120, 150)


def test_detach_keeps_position_and_roundtrips() -> None:
    layout, shape, annotation = _fixture()
    layout.attach_annotation(annotation, Ref.shape(shape.id))
    project = Project()
    project.layouts = [layout]
    project.active_layout_id = layout.id
    payload = project.to_dict()
    attached = Annotation.from_dict(payload["layouts"][0]["annotations"][0])
    assert attached.attach == Ref.shape(shape.id)
    layout.detach_annotation(annotation)
    assert annotation.attach is None
    shape.translate(50, 50)
    layout.refresh_attachments()
    assert annotation.pos == Vec2(100, 100)


def test_attachment_to_missing_object_is_released(tmp_path) -> None:
    layout, shape, annotation = _fixture()
    layout.attach_annotation(annotation, Ref.shape(shape.id))
    layout.remove_refs([Ref.shape(shape.id)])
    assert annotation.attach is not None
    layout.refresh_attachments()
    assert annotation.attach is None
