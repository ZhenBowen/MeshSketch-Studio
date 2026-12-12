"""Tool registry: owns the active canvas tool and forwards input events."""

from __future__ import annotations

from PySide6.QtGui import QKeyEvent, QMouseEvent

from ...core.mathutil import Vec2
from .annotate import AnnotationTool
from .base import CanvasTool
from .create import CreateShapeTool
from .highlight import HighlightTool
from .select import SelectTool
from .transform import ResizeTool, RotateTool

CREATE_TOOLS = (
    "rect",
    "square",
    "circle",
    "ellipse",
    "triangle",
    "line",
    "arrow",
    "polyline",
    "polygon",
    "arc",
    "point",
)


class ToolManager:
    def __init__(self, view) -> None:
        self.view = view
        self.tools: dict[str, CanvasTool] = {}
        self.active_name = "select"
        self.active_tool: CanvasTool | None = None
        self._build()
        self.set_tool("select")

    def _build(self) -> None:
        self.register(SelectTool(self.view))
        self.register(HighlightTool(self.view))
        for name in CREATE_TOOLS:
            self.register(CreateShapeTool(self.view, name))
        self.register(ResizeTool(self.view))
        self.register(RotateTool(self.view))
        for kind in ("text", "arrow", "dimension", "numbering", "magnifier"):
            self.register(AnnotationTool(self.view, kind))

    def register(self, tool: CanvasTool) -> None:
        self.tools[tool.name] = tool

    def set_annotation_tool(self, kind: str) -> None:
        self.set_tool(f"annotate_{kind}")

    def set_tool(self, name: str) -> None:
        tool = self.tools.get(name)
        if tool is None:
            return
        if self.active_tool is not None and self.active_tool is not tool:
            self.active_tool.deactivate()
        self.active_name = name
        self.active_tool = tool
        tool.activate()
        if name == "resize" and hasattr(tool, "enter_from_selection"):
            tool.enter_from_selection()

    def current_cursor(self):
        if self.active_tool is None:
            from PySide6.QtCore import Qt

            return Qt.CursorShape.ArrowCursor
        return self.active_tool.cursor

    # -- event forwarding --------------------------------------------
    def mouse_press(self, point: Vec2, event: QMouseEvent) -> None:
        if self.active_tool is not None:
            self.active_tool.mouse_press(point, event)

    def mouse_move(self, point: Vec2, event: QMouseEvent) -> None:
        if self.active_tool is not None:
            self.active_tool.mouse_move(point, event)

    def mouse_release(self, point: Vec2, event: QMouseEvent) -> None:
        if self.active_tool is not None:
            self.active_tool.mouse_release(point, event)

    def mouse_double_click(self, point: Vec2, event: QMouseEvent) -> None:
        if self.active_tool is not None:
            self.active_tool.double_click(point, event)

    def handle_key(self, event: QKeyEvent) -> bool:
        if self.active_tool is None:
            return False
        return self.active_tool.key_press(event)

    def handle_return(self) -> bool:
        if self.active_tool is None:
            return False
        return self.active_tool.finish_interaction()
