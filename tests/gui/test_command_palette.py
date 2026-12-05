from __future__ import annotations

from PySide6.QtGui import QAction

from meshsketch_studio.ui.dialogs.command_palette import CommandPalette


def test_command_palette_orders_and_toggles_favorites(qtbot) -> None:
    first = QAction("Alpha")
    first.setObjectName("action.alpha")
    second = QAction("Beta")
    second.setObjectName("action.beta")
    palette = CommandPalette([first, second], favorites=["action.beta"])
    qtbot.addWidget(palette)
    assert palette.list.item(0).text().startswith("★")
    assert "Beta" in palette.list.item(0).text()

    palette.list.setCurrentRow(0)
    seen: list[list[str]] = []
    palette.favoritesChanged.connect(seen.append)
    palette._toggle_favorite()
    assert seen and seen[0] == []
    assert not palette.list.item(0).text().startswith("★")
