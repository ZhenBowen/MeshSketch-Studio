"""Display names for objects whose stored name is an automatic default.

Names live in the project file as plain text.  Objects the application creates
get a language-neutral default (``Mesh``, ``Circle``, ``Layout 1``), and a few
older ones got a default in the language that was active when they were created
(``高亮组 1``, ``平板 / 背景``).  This module turns either kind into the current
language for display, so switching the language switches them too.  A name the
user typed is always shown exactly as typed.
"""

from __future__ import annotations

import re
from typing import Callable

# Language-neutral default names, as the core constructors write them.
DEFAULT_NAME_KEYS = {
    "Rect": "shape.rect",
    "Square": "shape.square",
    "Circle": "shape.circle",
    "Ellipse": "shape.ellipse",
    "Line": "shape.line",
    "Arrow": "shape.arrow",
    "Polyline": "shape.polyline",
    "Polygon": "shape.polygon",
    "Triangle": "shape.triangle",
    "Arc": "shape.arc",
    "Point": "shape.point",
    "Shape": "shape.shape",
    "Mesh": "panel.mesh",
    "Layout": "layout.default",
    "Untitled": "app.untitled",
    "Highlight": "name.highlight",
    "Selection": "panel.selection_sets",
    "Group": "group.default_name",
    "Layer": "layer.default_name",
}

# The six layers every new layout starts with (core.document.Layout.DEFAULT_LAYERS).
DEFAULT_LAYER_NAMES = {
    "平板 / 背景": "layer.role.plate",
    "网格线": "layer.role.grid_line",
    "网格节点": "layer.role.grid_node",
    "组件": "layer.role.component",
    "永久高亮": "layer.role.highlight",
    "标注": "layer.role.annotation",
}

# "<Token>", "<Token> 2", "<Token> copy", "<Token> 2 copy 3", ...
_TOKEN_RE = re.compile(
    r"^(?P<base>[A-Za-z]+)(?P<num> \d+)?(?P<copy> copy)?(?P<copy_num> \d+)?$"
)
# Names written in a language rather than as a token: (pattern, key).
_LOCALIZED_RE = (
    (re.compile(r"^(?:高亮组|Highlight group)(?P<num> \d+(?: \d+)*)?$"), "name.highlight"),
    # "高亮 1": the name "highlight the selection" used to give a group
    (re.compile(r"^高亮(?P<num> \d+(?: \d+)*)$"), "name.highlight"),
    (re.compile(r"^(?:图层|Layer)(?P<num> \d+(?: \d+)*)?$"), "layer.default_name"),
    (re.compile(r"^(?:组|Group)$"), "group.default_name"),
)
# A group owned by a shape: the older form with a colon (which the name
# sanitiser turns into an underscore) and the form written today.
# The colon of the older form is turned into an underscore by the name
# sanitiser: "高亮组_Rect", "Highlight group_Rect".
_OWNED_RE = re.compile(
    r"^(?:高亮：|高亮组_|高亮_|高亮 - |Highlight group_|Highlight：|Highlight: |Highlight_ |Highlight - )"
    r"(?P<target>.+)$"
)


def display_name(tr: Callable[..., str], name: str) -> str:
    """*name* as it should be shown in the language *tr* translates to."""
    if not name:
        return name
    key = DEFAULT_LAYER_NAMES.get(name) or DEFAULT_NAME_KEYS.get(name)
    if key:
        return tr(key)
    owned = _OWNED_RE.match(name)
    if owned:
        return tr("highlight.owned", target=display_name(tr, owned.group("target")))
    token = _TOKEN_RE.match(name)
    if token and token.group("base") in DEFAULT_NAME_KEYS:
        text = tr(DEFAULT_NAME_KEYS[token.group("base")]) + (token.group("num") or "")
        if token.group("copy"):
            text += tr("name.copy") + (token.group("copy_num") or "")
        return text
    for pattern, key in _LOCALIZED_RE:
        localized = pattern.match(name)
        if localized:
            return tr(key) + (localized.groupdict().get("num") or "")
    return name
