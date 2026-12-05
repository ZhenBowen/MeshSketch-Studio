"""Application bootstrap."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from . import __app_name__, __organization__
from .services.i18n import Translator
from .services.logging_setup import get_logger, install_excepthook, setup_logging
from .services.paths import settings_file
from .services.settings import Settings
from .ui.dialogs.help_dialogs import QuickStartDialog
from .ui.main_window import MainWindow
from .ui.theme import apply_theme

log = get_logger(__name__)


def create_application(argv: list[str] | None = None) -> tuple[QApplication, MainWindow]:
    setup_logging()
    install_excepthook()
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(__app_name__)
    app.setOrganizationName(__organization__)
    app.setApplicationDisplayName(__app_name__)

    settings = Settings(settings_file())
    language = str(settings.get("general.language", "zh"))
    translator = Translator(language)
    apply_theme(
        app,
        str(settings.get("general.ui_font", "Microsoft YaHei UI")),
        int(settings.get("general.font_size", 9)),
    )
    window = MainWindow(settings, translator)
    return app, window


def main(argv: list[str] | None = None) -> int:
    app, window = create_application(argv)
    window.show()
    if not bool(window.settings.get("general.tour_seen", False)):
        QuickStartDialog(window.translator, window).exec()
        window.settings.set("general.tour_seen", True)
        window.settings.save()
    window.check_autosave_recovery()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
