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


def test_export_dialog_exposes_content_switches(qtbot) -> None:
    """EXP-02: content toggles are independent and reach the options."""
    dialog = ExportDialog(Translator("en"))
    qtbot.addWidget(dialog)
    assert set(dialog.content_checks) == {
        "meshes", "nodes", "shapes", "numbering", "markers", "highlights", "annotations",
    }
    dialog.content_checks["highlights"].setChecked(True)
    dialog.content_checks["nodes"].setChecked(False)
    options = dialog.options()
    assert options["include_highlights"] is True
    assert options["include_nodes"] is False
    assert options["include_meshes"] is True


def test_export_dialog_has_background_quality_and_antialias(qtbot) -> None:
    dialog = ExportDialog(Translator("en"))
    qtbot.addWidget(dialog)
    dialog.background_combo.setCurrentIndex(dialog.background_combo.findData("transparent"))
    dialog.quality_spin.setValue(70)
    dialog.antialias_check.setChecked(False)
    options = dialog.options()
    assert options["transparent"] is True
    assert options["jpeg_quality"] == 70
    assert options["antialias"] is False
