"""Persistent application settings (JSON only, never the Windows registry)."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any, Callable

from .paths import settings_file

DEFAULTS: dict[str, Any] = {
    "general.language": "zh",
    "general.theme": "light",
    "general.ui_font": "Microsoft YaHei UI",
    "general.ui_font_size": 9,
    "general.number_font": "Consolas",
    "general.precision": 3,
    "general.units": "mm",
    "general.confirm_delete": True,
        "general.tour_seen": False,
    "general.restore_workspace": True,
    "canvas.background": "#FFFFFF",
    "canvas.pick_tolerance_px": 6.0,
    "canvas.antialias": True,
    "canvas.rubber_band": True,
    "selection.color": "#2F80ED",
    "selection.hover_color": "#F2994A",
    # Colours the user picked, most recent first (see ui/dialogs/color_dialog.py).
    "colors.recent": [],
    "selection.max_objects": 20000,
    "geometry.default_stroke_width": 0.35,
    "layers.default_opacity": 1.0,
    "annotation.default_font_size": 11.0,
    "undo.capacity": 100,
    "snap.enabled": True,
    "snap.threshold_px": 8.0,
    "snap.angle_deg": 15.0,
    "snap.grid_step": 10.0,
    "snap.to_objects": True,
    "snap.to_grid": False,
    "mesh.default_mode": "square",
    "mesh.default_dx": 20.0,
    "mesh.default_dy": 20.0,
    "mesh.default_nx": 20,
    "mesh.default_ny": 15,
    "files.autosave_enabled": True,
    "files.autosave_minutes": 5,
    "files.autosave_backups": 5,
    "files.recent_limit": 10,
    "export.default_format": "png",
    "export.dpi": 300,
    "export.transparent": False,
    "export.margin": 0.0,
    "export.include_annotations": True,
    "export.include_highlights": True,
    "advanced.render_detail": 4.0,
    "advanced.diagnostics": False,
    "advanced.autosave_recovery": True,
    "layout.workspace_preset": "default",
    # The dock arrangement, base64 of QMainWindow.saveState().  It is not in
    # DEFAULTS before: Settings.set() drops keys it does not know, so the
    # saved workspace was silently thrown away.
    "layout.state_b64": "",
    "shortcuts": {},
}

# String settings that may legitimately be much longer than the usual 1000
# characters.
LONG_STRINGS = {"layout.state_b64"}

DEFAULT_SHORTCUTS: dict[str, str] = {
    "file.new": "Ctrl+N",
    "file.open": "Ctrl+O",
    "file.save": "Ctrl+S",
    "file.save_as": "Ctrl+Shift+S",
    "edit.copy": "Ctrl+C",
    "edit.paste": "Ctrl+V",
    "edit.cut": "Ctrl+X",
    "edit.duplicate": "Ctrl+D",
    "edit.undo": "Ctrl+Z",
    "edit.redo": "Ctrl+Y",
    "edit.delete": "Del",
    "edit.select_all": "Ctrl+A",
    "edit.deselect": "Esc",
    "view.fit": "F",
    "view.zoom_in": "Ctrl+=",
    "view.zoom_out": "Ctrl+-",
    "view.reset_layout": "Ctrl+Shift+R",
    "view.canvas_only": "Tab",
    "view.fullscreen": "F11",
    "quick.search": "Ctrl+K",
    "tool.select": "G",
    "filter.geometry": "1",
    "filter.grid": "2",
    "filter.all": "3",
    "snap.toggle": "Alt+S",
    "mesh.regenerate": "Ctrl+Shift+M",
    "selection.coverage": "Ctrl+Shift+C",
    "transform.group": "Ctrl+G",
    "transform.ungroup": "Ctrl+Shift+U",
    "transform.array": "Ctrl+Shift+A",
}


class Settings:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else settings_file()
        self._data: dict[str, Any] = copy.deepcopy(DEFAULTS)
        self._listeners: list[Callable[[str], None]] = []
        self.load_warning = ""
        self.load()

    # -- io -----------------------------------------------------------
    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("settings root must be an object")
        except (OSError, ValueError) as exc:
            self.load_warning = f"Could not read settings: {exc}"
            self._backup_corrupt()
            return
        for key, value in raw.items():
            if key in DEFAULTS and self._valid_value(key, value):
                self._data[key] = value
        shortcuts = raw.get("shortcuts")
        if isinstance(shortcuts, dict):
            for action, sequence in shortcuts.items():
                if action in DEFAULT_SHORTCUTS and isinstance(sequence, str):
                    self._data["shortcuts"][action] = sequence

    def _backup_corrupt(self) -> None:
        try:
            if self.path.exists():
                self.path.replace(self.path.with_suffix(".json.bad"))
        except OSError:
            pass

    def _valid_value(self, key: str, value: Any) -> bool:
        default = DEFAULTS[key]
        if isinstance(default, bool):
            return isinstance(value, bool)
        if isinstance(default, (int, float)) and not isinstance(default, bool):
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        if isinstance(default, str):
            # The saved workspace is base64 and grows with the number of docks,
            # tabs and floating windows, so it gets a much larger allowance.
            limit = 200_000 if key in LONG_STRINGS else 1000
            return isinstance(value, str) and len(value) <= limit
        if isinstance(default, dict):
            return isinstance(value, dict)
        return True

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".json.tmp")
        try:
            temp.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.replace(temp, self.path)
        finally:
            try:
                if temp.exists():
                    temp.unlink()
            except OSError:
                pass

    # -- access -------------------------------------------------------
    def get(self, key: str, default: Any = None) -> Any:
        if key in self._data:
            return self._data[key]
        if key.startswith("shortcuts."):
            return DEFAULT_SHORTCUTS.get(key.split(".", 1)[1])
        return DEFAULTS.get(key, default)

    def set(self, key: str, value: Any, save: bool = False) -> None:
        if key == "shortcuts":
            self._data["shortcuts"] = dict(value)
        elif key in DEFAULTS:
            self._data[key] = value
        else:
            return
        for listener in list(self._listeners):
            listener(key)
        if save:
            self.save()

    def shortcut(self, action: str) -> str:
        custom = self._data.get("shortcuts", {}).get(action)
        return custom if isinstance(custom, str) and custom else DEFAULT_SHORTCUTS.get(action, "")

    def set_shortcut(self, action: str, sequence: str) -> None:
        if action not in DEFAULT_SHORTCUTS:
            return
        self._data["shortcuts"][action] = sequence

    def reset_category(self, prefix: str) -> None:
        for key, value in DEFAULTS.items():
            if key == prefix or key.startswith(prefix + "."):
                self._data[key] = copy.deepcopy(value)
        if prefix == "shortcuts":
            self._data["shortcuts"] = {}
        for listener in list(self._listeners):
            listener(prefix)

    def reset_all(self) -> None:
        self._data = copy.deepcopy(DEFAULTS)
        for listener in list(self._listeners):
            listener("*")

    def as_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self._data)

    def add_listener(self, callback: Callable[[str], None]) -> None:
        self._listeners.append(callback)
