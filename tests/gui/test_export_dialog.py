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


def test_export_dialog_defaults_to_the_desktop(qtbot) -> None:
    """An export never lands in the user profile root by default."""
    import os
    from pathlib import Path

    from PySide6.QtCore import QStandardPaths

    from meshsketch_studio.ui.dialogs.export_dialog import default_export_path

    dialog = ExportDialog(Translator("zh"))
    qtbot.addWidget(dialog)
    path = dialog.path_edit.text()
    desktop = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DesktopLocation
    )
    expected_dir = Path(desktop if desktop and os.path.isdir(desktop) else os.path.expanduser("~"))
    assert Path(path).parent == expected_dir
    assert path.endswith(".png")

    # clearing the field and pressing OK still goes to the default location
    dialog.path_edit.clear()
    dialog.accept()
    assert Path(dialog.path_edit.text()).parent == expected_dir
    assert default_export_path(".png").endswith("meshsketch_export.png")


def test_export_dialog_includes_highlights_by_default(qtbot) -> None:
    dialog = ExportDialog(Translator("en"))
    qtbot.addWidget(dialog)
    assert dialog.content_checks["highlights"].isChecked()
    assert dialog.options()["include_highlights"] is True


def test_export_dialog_name_follows_the_format_until_edited(qtbot, tmp_path) -> None:
    # 1. a proposed name keeps everything but the last extension
    dialog = ExportDialog(Translator("en"), {"path": str(tmp_path / "fig.v2.msketch")})
    qtbot.addWidget(dialog)
    assert dialog.path_edit.text() == str(tmp_path / "fig.v2.png")
    dialog.format_combo.setCurrentIndex(dialog.format_combo.findData("pdf"))
    assert dialog.path_edit.text() == str(tmp_path / "fig.v2.pdf")

    # 2. once the user types, only a known export extension is swapped
    def type_name(dialog, name: str) -> None:
        dialog.path_edit.setText(name)
        dialog.path_edit.textEdited.emit(name)      # setText alone is not typing

    type_name(dialog, str(tmp_path / "figure.jpeg"))
    dialog.format_combo.setCurrentIndex(dialog.format_combo.findData("png"))
    assert dialog.path_edit.text() == str(tmp_path / "figure.png")

    # a name the user chose themselves keeps its extension
    type_name(dialog, str(tmp_path / "figure.dat"))
    dialog.format_combo.setCurrentIndex(dialog.format_combo.findData("svg"))
    assert dialog.path_edit.text() == str(tmp_path / "figure.dat")

    # clearing the field and pressing OK goes to the default location
    type_name(dialog, "")
    dialog.accept()
    assert dialog.path_edit.text().endswith("meshsketch_export.svg")


def test_export_dialog_preview_follows_the_options(qtbot) -> None:
    from PySide6.QtGui import QPixmap

    calls: list[dict] = []

    def preview(values: dict):
        calls.append(values)
        pixmap = QPixmap(40, 30)
        pixmap.fill()
        return pixmap

    dialog = ExportDialog(Translator("en"), preview=preview)
    qtbot.addWidget(dialog)
    assert calls, "the preview is drawn when the dialog opens"
    assert not dialog.preview_label.pixmap().isNull()

    dialog.content_checks["highlights"].setChecked(False)
    assert calls[-1]["include_highlights"] is False

    # data formats have nothing to preview
    dialog.format_combo.setCurrentIndex(dialog.format_combo.findData("csv"))
    assert dialog.preview_label.pixmap().isNull()
