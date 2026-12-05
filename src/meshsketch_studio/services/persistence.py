"""Project file I/O: UTF-8 JSON, validation, atomic save, autosave."""

from __future__ import annotations

import copy
import json
import math
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from ..core.document import SCHEMA_VERSION, Project
from .paths import APP_DISPLAY_NAME, APP_VERSION, autosave_dir

MAX_FILE_BYTES = 150 * 1024 * 1024
MAX_LAYOUTS = 200
MAX_OBJECTS = 100_000
MAX_CELLS = 4_000_000


class ProjectLoadError(ValueError):
    pass


@dataclass
class LoadResult:
    project: Project
    header: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    migrated: bool = False


def _reject_constant(value: str):
    raise ProjectLoadError(f"invalid numeric constant: {value}")


def atomic_write_text(path: Path, text: str, backup: bool = True) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if backup and path.exists():
        try:
            shutil.copy2(path, path.with_name(path.name + ".bak"))
        except OSError:
            pass
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            try:
                os.unlink(temp_name)
            except OSError:
                pass


def _validate_number(value, name: str, minimum: float | None = None, maximum: float | None = None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProjectLoadError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise ProjectLoadError(f"{name} is not finite")
    if minimum is not None and number < minimum:
        raise ProjectLoadError(f"{name} is below the minimum")
    if maximum is not None and number > maximum:
        raise ProjectLoadError(f"{name} exceeds the maximum")


def validate_payload(payload: dict) -> tuple[Project, list[str]]:
    if not isinstance(payload, dict):
        raise ProjectLoadError("File root must be a JSON object")
    schema = payload.get("schema_version", 1)
    if not isinstance(schema, int) or schema < 1:
        raise ProjectLoadError("Invalid schema version")
    if schema > SCHEMA_VERSION:
        raise ProjectLoadError(
            f"File requires a newer version (schema {schema}, supported {SCHEMA_VERSION})"
        )
    project_data = payload.get("project")
    if not isinstance(project_data, dict):
        raise ProjectLoadError("Missing project data")
    layouts = project_data.get("layouts")
    if not isinstance(layouts, list) or not layouts:
        raise ProjectLoadError("Project has no layouts")
    if len(layouts) > MAX_LAYOUTS:
        raise ProjectLoadError("Too many layouts")
    total_objects = 0
    for layout in layouts:
        if not isinstance(layout, dict):
            raise ProjectLoadError("Invalid layout entry")
        meshes = layout.get("meshes") or []
        shapes = layout.get("shapes") or []
        annotations = layout.get("annotations") or []
        total_objects += len(meshes) + len(shapes) + len(annotations)
        for mesh in meshes:
            nx = int(mesh.get("nx", 0))
            ny = int(mesh.get("ny", 0))
            if not (0 < nx <= 10000 and 0 < ny <= 10000):
                raise ProjectLoadError("Mesh grid count is out of range")
            if nx * ny > MAX_CELLS:
                raise ProjectLoadError("Mesh is too large to open safely")
            for key in ("dx", "dy", "origin", "rotation"):
                if key not in mesh:
                    continue
                if key in ("dx", "dy", "rotation"):
                    _validate_number(mesh[key], key)
            for origin in (mesh.get("origin") or [0, 0]):
                _validate_number(origin, "origin")
        for shape in shapes:
            if not isinstance(shape.get("params"), dict):
                raise ProjectLoadError("Invalid shape parameters")
            pos = shape.get("pos") or [0, 0]
            if not isinstance(pos, list) or len(pos) != 2:
                raise ProjectLoadError("Invalid shape position")
            _validate_number(pos[0], "x")
            _validate_number(pos[1], "y")
        for ann in annotations:
            pos = ann.get("pos") or [0, 0]
            if not isinstance(pos, list) or len(pos) != 2:
                raise ProjectLoadError("Invalid annotation position")
            _validate_number(pos[0], "x")
            _validate_number(pos[1], "y")
    if total_objects > MAX_OBJECTS:
        raise ProjectLoadError("Too many objects")
    project = Project.from_dict(project_data)
    warnings = project.validate()
    for layout in project.layouts:
        for mesh in layout.meshes:
            if mesh.nx * mesh.ny > MAX_CELLS:
                raise ProjectLoadError("Mesh is too large to open safely")
    return project, warnings


def load_project(path: str | Path) -> LoadResult:
    path = Path(path)
    if not path.exists():
        raise ProjectLoadError(f"File not found: {path}")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ProjectLoadError("File is too large")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ProjectLoadError("File is not valid UTF-8") from exc
    try:
        payload = json.loads(text, parse_constant=_reject_constant)
    except ProjectLoadError:
        raise
    except ValueError as exc:
        raise ProjectLoadError(f"Invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ProjectLoadError("File root must be a JSON object")
    schema = payload.get("schema_version", 1)
    migrated = False
    migrated_from: int | None = None
    backup_note = ""
    if isinstance(schema, int) and schema < SCHEMA_VERSION:
        migrated_from = schema
        if not path.with_name(path.name + f".schema{schema}.bak").exists():
            try:
                shutil.copy2(path, path.with_name(path.name + f".schema{schema}.bak"))
                backup_note = f"original schema {schema} copied to {path.name}.schema{schema}.bak"
            except OSError:
                pass
        payload["schema_version"] = SCHEMA_VERSION
        migrated = True
    project, warnings = validate_payload(payload)
    if backup_note:
        warnings.append(backup_note)
    header = {
        "app_version": str(payload.get("app", {}).get("version", "unknown")),
        "saved_at": payload.get("saved_at"),
        "schema_version": payload.get("schema_version", SCHEMA_VERSION),
        "original_schema": migrated_from,
    }
    return LoadResult(project, header, warnings, migrated)


def serialize_project(project: Project, pretty: bool = True) -> str:
    payload = {
        "schema_version": SCHEMA_VERSION,
        "app": {"name": APP_DISPLAY_NAME, "version": APP_VERSION},
        "saved_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "project": project.to_dict(),
    }
    if pretty:
        return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def save_project(project: Project, path: str | Path, backup: bool = True) -> Path:
    path = Path(path)
    if path.suffix.lower() != ".msketch":
        path = path.with_suffix(".msketch")
    errors = project.validate()
    if errors:
        raise ProjectLoadError("Document validation failed: " + "; ".join(errors[:5]))
    text = serialize_project(project)
    atomic_write_text(path, text, backup=backup)
    return path


# ---------------------------------------------------------------------------
# Autosave / recovery
# ---------------------------------------------------------------------------

_SAFE_NAME = re.compile(r"[^\w\-\.]+", re.UNICODE)


class AutosaveManager:
    def __init__(self, folder: Path | None = None, max_backups: int = 5) -> None:
        self.folder = Path(folder) if folder else autosave_dir()
        self.max_backups = max(1, int(max_backups))

    def _stem(self, source: Path | None, project_name: str) -> str:
        if source is not None:
            return _SAFE_NAME.sub("_", source.stem)[:60] or "project"
        return _SAFE_NAME.sub("_", project_name)[:60] or "project"

    def save(self, project: Project, source: Path | None = None) -> Path:
        self.folder.mkdir(parents=True, exist_ok=True)
        stem = self._stem(source, project.name)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        target = self.folder / f"{stem}__{stamp}.msketch"
        atomic_write_text(target, serialize_project(project), backup=False)
        self.prune(stem)
        return target

    def list_files(self, stem: str | None = None) -> list[Path]:
        if not self.folder.exists():
            return []
        files = sorted(
            self.folder.glob("*.msketch"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        if stem:
            safe = _SAFE_NAME.sub("_", stem)[:60]
            files = [p for p in files if p.name.startswith(safe + "__")]
        return files

    def prune(self, stem: str | None = None) -> None:
        files = self.list_files(stem)
        for old in files[self.max_backups :]:
            try:
                old.unlink()
            except OSError:
                pass

    def latest_for(self, source: Path) -> Path | None:
        files = self.list_files(source.stem)
        return files[0] if files else None

    def cleanup_all(self) -> int:
        count = 0
        for path in self.list_files():
            try:
                path.unlink()
                count += 1
            except OSError:
                pass
        return count


# ---------------------------------------------------------------------------
# Recent files
# ---------------------------------------------------------------------------

class RecentFiles:
    def __init__(self, path: Path, limit: int = 10) -> None:
        self.path = Path(path)
        self.limit = limit
        self.items: list[str] = []
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                self.items = [str(item) for item in data if isinstance(item, str)][: self.limit]
        except (OSError, ValueError):
            self.items = []

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            temp = self.path.with_suffix(".json.tmp")
            temp.write_text(json.dumps(self.items, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temp, self.path)
        except OSError:
            pass

    def add(self, path: str | Path) -> None:
        value = str(Path(path).resolve())
        self.items = [item for item in self.items if item != value]
        self.items.insert(0, value)
        self.items = self.items[: self.limit]
        self.save()

    def remove(self, path: str | Path) -> None:
        value = str(Path(path).resolve())
        self.items = [item for item in self.items if item != value]
        self.save()
