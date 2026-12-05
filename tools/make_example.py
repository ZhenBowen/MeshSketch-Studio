"""Generate the sample drawing shipped in ``examples/``.

Run with the project interpreter while ``src`` is importable::

    <python-3.11> tools/make_example.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from meshsketch_studio.core.document import Project  # noqa: E402
from meshsketch_studio.core.entities import Shape  # noqa: E402
from meshsketch_studio.core.mathutil import Vec2  # noqa: E402
from meshsketch_studio.core.mesh import Mesh  # noqa: E402
from meshsketch_studio.services import persistence  # noqa: E402


def build() -> Project:
    project = Project(name="MeshSketch demo")
    layout = project.active_layout
    layout.name = "Structured plate"

    plate = Mesh(nx=20, ny=15, dx=20.0, dy=20.0, name="Plate")
    layout.add_mesh(plate)

    layout.add_shape(Shape.from_center_radius(Vec2(200, 150), 40))
    layout.add_shape(
        Shape.from_world_points(
            [Vec2(260, 60), Vec2(340, 60), Vec2(340, 120), Vec2(300, 140)],
            "polygon",
        )
    )
    layout.add_shape(Shape.from_world_rect(Vec2(60, 200), Vec2(160, 260), "rect"))
    return project


def main() -> int:
    target = ROOT / "examples" / "demo.msketch"
    target.parent.mkdir(parents=True, exist_ok=True)
    persistence.save_project(build(), target, backup=False)
    print(f"wrote {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
