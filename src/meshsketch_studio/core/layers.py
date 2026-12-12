"""Layer model."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .ids import new_id


@dataclass
class Layer:
    id: str = ""
    name: str = "Layer"
    visible: bool = True
    edit_locked: bool = False
    selectable: bool = True
    opacity: float = 1.0
    order: int = 0
    export_enabled: bool = True
    # Which kind of object this layer is meant for.  Empty for user layers.
    role: str = ""

    def __post_init__(self) -> None:
        if not self.id:
            self.id = new_id("ly_")
        self.opacity = min(1.0, max(0.0, float(self.opacity)))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Layer":
        return cls(
            id=data.get("id") or new_id("ly_"),
            name=str(data.get("name", "Layer")),
            visible=bool(data.get("visible", True)),
            edit_locked=bool(data.get("edit_locked", False)),
            selectable=bool(data.get("selectable", True)),
            opacity=float(data.get("opacity", 1.0)),
            order=int(data.get("order", 0)),
            export_enabled=bool(data.get("export_enabled", True)),
            role=str(data.get("role", "")),
        )
