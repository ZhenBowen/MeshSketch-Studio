"""Development launcher for MeshSketch Studio.

Loads the ``src`` tree without installing the package into the shared Python
environment and without changing PYTHONPATH globally.

Usage:
    & '<python-3.11>' .\\launch.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main(argv: list[str] | None = None) -> int:
    src = ROOT / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    os.chdir(ROOT)
    from meshsketch_studio.app import main as app_main

    return app_main(list(sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":
    raise SystemExit(main())
