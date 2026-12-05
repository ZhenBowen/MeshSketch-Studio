from __future__ import annotations

from meshsketch_studio.services.i18n import Translator
from meshsketch_studio.ui.dialogs.export_dialog import ExportDialog


def test_export_dialog_preset_sets_resolution(qtbot) -> None:
    dialog = ExportDialog(Translator("en"))
    qtbot.addWidget(dialog)
    dialog.preset_combo.setCurrentIndex(dialog.preset_combo.findData("screen"))
    assert dialog.dpi_spin.value() == 96
    dialog.preset_combo.setCurrentIndex(dialog.preset_combo.findData("print"))
    assert dialog.dpi_spin.value() == 600
    options = dialog.options()
    for key in ("format", "path", "dpi", "bounds", "margin"):
        assert key in options
