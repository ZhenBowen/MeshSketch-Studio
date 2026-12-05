"""Filesystem locations and portable-mode handling.

No file outside the application data directory is written, except project
files explicitly chosen by the user.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


APP_NAME = "MeshSketchStudio"
APP_DISPLAY_NAME = "MeshSketch Studio"
APP_VERSION = "0.1.0"
ORG_NAME = "MeshSketch"


def _source_root() -> Path | None:
    try:
        return Path(__file__).resolve().parents[3]
    except IndexError:
        return None


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def install_root() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    root = _source_root()
    return root if root is not None else Path.cwd()


def portable_mode() -> bool:
    flag = install_root() / "portable.flag"
    env = os.environ.get("MESHSKETCH_PORTABLE", "").strip().lower()
    return flag.exists() or env in ("1", "true", "yes")


def data_root() -> Path:
    override = os.environ.get("MESHSKETCH_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if portable_mode():
        return install_root() / "data"
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        return Path(local) / APP_NAME
    return Path.home() / f".{APP_NAME.lower()}"


def config_dir() -> Path:
    path = data_root() / "config"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = data_root() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def autosave_dir() -> Path:
    path = data_root() / "autosave"
    path.mkdir(parents=True, exist_ok=True)
    return path


def backups_dir() -> Path:
    path = data_root() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_file() -> Path:
    return config_dir() / "settings.json"


def recent_file() -> Path:
    return config_dir() / "recent.json"


def log_file() -> Path:
    return logs_dir() / "app.log"


def project_local_dir() -> Path:
    """Development-only local folder kept inside the repository root."""
    root = _source_root() or Path.cwd()
    path = root / ".local"
    path.mkdir(parents=True, exist_ok=True)
    return path
