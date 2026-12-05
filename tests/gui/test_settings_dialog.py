from __future__ import annotations

import json

from meshsketch_studio.services.i18n import Translator
from meshsketch_studio.services.settings import Settings
from meshsketch_studio.ui.dialogs.settings_dialog import CATEGORY_KEYS, SettingsDialog


def test_settings_dialog_has_fourteen_searchable_categories(qtbot) -> None:
    dialog = SettingsDialog(Translator("en"), {})
    qtbot.addWidget(dialog)
    assert dialog.category_list.count() == 14
    assert dialog.stack.count() == 14
    dialog.search.setText("dpi")
    visible = [
        dialog.category_list.item(i).text()
        for i in range(dialog.category_list.count())
        if not dialog.category_list.item(i).isHidden()
    ]
    assert visible == ["Export"]
    dialog.search.setText("snap")
    visible = [
        dialog.category_list.item(i).text()
        for i in range(dialog.category_list.count())
        if not dialog.category_list.item(i).isHidden()
    ]
    assert "Snapping" in visible


def test_settings_dialog_values_roundtrip(tmp_path) -> None:
    dialog = SettingsDialog(Translator("zh"), {})
    values = dialog.values()
    for key in ("language", "font", "grid_step", "mesh_nx", "snap_enabled", "dpi"):
        assert key in values
    assert set(CATEGORY_KEYS) == {
        "general",
        "appearance",
        "canvas",
        "mesh",
        "geometry",
        "selection",
        "snapping",
        "layers",
        "annotations",
        "files",
        "autosave",
        "export",
        "shortcuts",
        "advanced",
    }
    path = tmp_path / "settings.json"
    settings = Settings(path)
    settings.set("general.language", values["language"])
    settings.save()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["general.language"] == values["language"]
    assert not (tmp_path / "windows.ini").exists()


def test_settings_dialog_resets_current_page(qtbot) -> None:
    from PySide6.QtWidgets import QCheckBox

    dialog = SettingsDialog(Translator("en"), {})
    qtbot.addWidget(dialog)
    page = dialog.pages[0][1]
    boxes = page.findChildren(QCheckBox)
    assert boxes
    original = boxes[0].isChecked()
    boxes[0].setChecked(not original)
    dialog._reset_current_page()
    assert boxes[0].isChecked() is original
