"""Read-only environment diagnostics for MeshSketch Studio.

Never installs, upgrades or modifies anything. Prints a compact report of the
interpreter, required packages and Qt platform availability.
"""

from __future__ import annotations

import importlib.util
import platform
import sys

REQUIRED = ["PySide6", "PIL"]
OPTIONAL = ["numpy", "pytest", "pytestqt", "PyInstaller"]


def main() -> int:
    print("== MeshSketch Studio environment check (read-only) ==")
    print("executable :", sys.executable)
    print("version    :", sys.version.replace("\n", " "))
    print("platform   :", platform.platform())
    ok = sys.version_info[:2] == (3, 11)
    print("python 3.11:", "OK" if ok else "WARNING - project targets 3.11")

    for group, names in (("required", REQUIRED), ("optional", OPTIONAL)):
        for name in names:
            found = importlib.util.find_spec(name) is not None
            print(f"{group:8s} {name:12s}: {'present' if found else 'missing'}")
            if group == "required" and not found:
                ok = False

    try:
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        print("Qt platform:", app.platformName())
        app.quit()
    except Exception as exc:  # pragma: no cover - diagnostic path
        print("Qt platform: FAILED ->", type(exc).__name__, exc)
        ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
