from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QDialog

from meshsketch_studio.services.i18n import Translator
from meshsketch_studio.services.settings import Settings
from meshsketch_studio.ui.dialogs.color_dialog import (
    DEFAULT_COLUMNS, RECENT_SLOTS, ColorDialog, pick_color, recent_colours,
)


def test_default_palette_is_nine_columns_of_six(qtbot) -> None:
    assert [key for key, _column in DEFAULT_COLUMNS] == [
        "red", "orange", "yellow", "green", "cyan", "blue", "purple", "grey", "black"]
    assert all(len(column) == 6 for _key, column in DEFAULT_COLUMNS)
    assert len({colour for _key, column in DEFAULT_COLUMNS for colour in column}) == 54
    dialog = ColorDialog(Translator("zh"))
    qtbot.addWidget(dialog)
    assert len(dialog._default_buttons) == 54
    assert dialog.recent() == []


def test_clicking_a_swatch_selects_it(qtbot) -> None:
    dialog = ColorDialog(Translator("zh"), "#123456")
    qtbot.addWidget(dialog)
    assert dialog.colour() == "#123456"
    dialog._default_buttons["#4DBBD5"].click()
    assert dialog.colour() == "#4DBBD5"
    assert dialog.hex_edit.text() == "#4DBBD5"
    # typing a hex value works with or without the leading '#'
    dialog.hex_edit.setText("e64b35")
    assert dialog.colour() == "#E64B35"
    dialog.hex_edit.setText("not a colour")
    assert dialog.colour() == "#E64B35"


def test_recent_colours_are_remembered_and_shared(tmp_path, qtbot, monkeypatch) -> None:
    settings = Settings(tmp_path / "settings.json")
    picked: list[ColorDialog] = []

    def accept(dialog: ColorDialog) -> int:
        picked.append(dialog)
        dialog.accept()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(ColorDialog, "exec", accept)
    assert pick_color(Translator("zh"), "#000000", settings) == "#000000"
    assert recent_colours(settings) == ["#000000"]

    # a later dialog, elsewhere in the application, opens with that colour
    dialog = ColorDialog(Translator("zh"), "#FFFFFF", recent_colours(settings))
    assert dialog.recent() == ["#000000"]
    assert "#000000" in dialog._recent_buttons

    # the most recent comes first; a repeat moves to the front, nothing doubles
    assert pick_color(Translator("zh"), "#FFFFFF", settings) == "#FFFFFF"
    assert pick_color(Translator("zh"), "#000000", settings) == "#000000"
    assert recent_colours(settings) == ["#000000", "#FFFFFF"]

    # the list is capped and written to the settings file
    for index in range(RECENT_SLOTS + 4):
        pick_color(Translator("zh"), "#000000", settings)   # accepted as is
        settings.set("colors.recent", [f"#{index:02X}0000"] + recent_colours(settings)[:-1])
    settings.set("colors.recent", [f"#{i:02X}0000" for i in range(RECENT_SLOTS + 4)])
    pick_color(Translator("zh"), "#123456", settings)
    stored = Settings(tmp_path / "settings.json").get("colors.recent")
    assert len(stored) == RECENT_SLOTS
    assert stored[0] == "#123456"


def test_cancelling_remembers_nothing(tmp_path, qtbot, monkeypatch) -> None:
    settings = Settings(tmp_path / "settings.json")
    monkeypatch.setattr(ColorDialog, "exec", lambda dialog: QDialog.DialogCode.Rejected)
    assert pick_color(Translator("zh"), "#ABCDEF", settings) is None
    assert recent_colours(settings) == []


def test_pick_color_without_settings_still_works(qtbot, monkeypatch) -> None:
    monkeypatch.setattr(ColorDialog, "exec", lambda dialog: QDialog.DialogCode.Accepted)
    assert pick_color(Translator("zh"), "#FF7700", None) == "#FF7700"


def test_more_colours_uses_the_system_picker_and_is_remembered(tmp_path, qtbot, monkeypatch) -> None:
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QColorDialog

    monkeypatch.setattr(QColorDialog, "getColor", lambda *args, **kwargs: QColor("#123456"))
    settings = Settings(tmp_path / "settings.json")

    def accept(dialog: ColorDialog) -> int:
        dialog._more_colours()
        dialog.accept()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(ColorDialog, "exec", accept)
    assert pick_color(Translator("zh"), "#000000", settings) == "#123456"
    assert recent_colours(settings) == ["#123456"]
