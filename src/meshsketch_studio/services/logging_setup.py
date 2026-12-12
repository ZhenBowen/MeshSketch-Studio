"""Application logging and diagnostics (writes only under the data dir)."""

from __future__ import annotations

import logging
import platform
import sys
import traceback
from logging.handlers import RotatingFileHandler

from .paths import APP_VERSION, data_root, log_file

_LOGGER_NAME = "meshsketch"


def setup_logging(verbose: bool = False) -> logging.Logger:
    logger = logging.getLogger(_LOGGER_NAME)
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)-8s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S"
    )
    try:
        handler = RotatingFileHandler(
            log_file(), maxBytes=2_000_000, backupCount=4, encoding="utf-8"
        )
        handler.setFormatter(formatter)
        handler.setLevel(logging.DEBUG if verbose else logging.INFO)
        logger.addHandler(handler)
    except OSError:
        pass
    # A windowless run (pythonw.exe, the packaged EXE) has no stderr at all;
    # the file handler above is then the only place warnings can go.
    if sys.stderr is not None:
        stream = logging.StreamHandler(sys.stderr)
        stream.setFormatter(formatter)
        stream.setLevel(logging.WARNING)
        logger.addHandler(stream)
    logger.propagate = False
    return logger


def get_logger(name: str = "") -> logging.Logger:
    base = logging.getLogger(_LOGGER_NAME)
    return base.getChild(name) if name else base


def install_excepthook() -> None:
    logger = get_logger("crash")

    def hook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical(
            "Unhandled exception\n%s",
            "".join(traceback.format_exception(exc_type, exc_value, exc_tb)),
        )
        if sys.stderr is None:
            # Nothing would print the traceback in a windowless run, so the
            # user would only see the window vanish.  Tell them what happened.
            try:
                from PySide6.QtWidgets import QApplication, QMessageBox

                if QApplication.instance() is not None:
                    QMessageBox.critical(
                        None,
                        "MeshSketch Studio",
                        "发生了未处理的错误，程序需要关闭。\n"
                        f"{type(exc_value).__name__}: {exc_value}\n\n"
                        "详细信息已写入日志文件。\n"
                        "An unhandled error occurred; details are in the log file.",
                    )
            except Exception:  # noqa: BLE001 - the crash is already logged
                pass
            return
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = hook


def diagnostics() -> dict:
    import importlib.util

    packages = ["PySide6", "PIL", "pytest"]
    versions = {}
    for name in packages:
        try:
            module = __import__(name)
            versions[name] = getattr(module, "__version__", "unknown")
        except Exception:
            versions[name] = "missing"
    return {
        "app_version": APP_VERSION,
        "python": sys.version,
        "executable": sys.executable,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "data_root": str(data_root()),
        "packages": versions,
        "numpy": getattr(__import__("numpy"), "__version__", "unknown")
        if importlib.util.find_spec("numpy")
        else "missing",
    }
