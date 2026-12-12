"""Development launcher for MeshSketch Studio.

Loads the ``src`` tree without installing the package into the shared Python
environment and without changing PYTHONPATH globally.

Usage:
    & '<python-3.11>' .\launch.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _report_startup_failure(exc: BaseException) -> None:
    """Show why the application could not start when there is no console.

    ``run.bat`` starts the windowless interpreter, where a traceback would go
    nowhere.  A native message box needs no GUI toolkit, so it also works when
    the failure is the missing toolkit itself.
    """
    if sys.stderr is not None:
        return
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            0,
            f"MeshSketch Studio 无法启动 / could not start:\n\n{exc!r}",
            "MeshSketch Studio",
            0x10,
        )
    except Exception:  # noqa: BLE001 - nothing more can be done at this point
        pass


def main(argv: list[str] | None = None) -> int:
    src = ROOT / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    os.chdir(ROOT)
    try:
        from meshsketch_studio.app import main as app_main
    except Exception as exc:  # noqa: BLE001 - reported, then re-raised
        _report_startup_failure(exc)
        raise
    return app_main(list(sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":
    raise SystemExit(main())
