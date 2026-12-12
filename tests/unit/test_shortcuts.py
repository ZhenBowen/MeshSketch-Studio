from PySide6.QtGui import QAction, QKeySequence

from meshsketch_studio.services.shortcuts import describe_conflicts, find_shortcut_conflicts


def test_no_conflicts_for_distinct_shortcuts(qapp):
    a = QAction("First")
    b = QAction("Second")
    a.setShortcut(QKeySequence("Ctrl+N"))
    b.setShortcut(QKeySequence("Ctrl+O"))
    assert find_shortcut_conflicts([a, b]) == {}


def test_detects_duplicate_actions_and_reports_labels(qapp):
    a = QAction("Alpha")
    b = QAction("Beta")
    a.setShortcut(QKeySequence("Ctrl+Shift+X"))
    b.setShortcut(QKeySequence("Ctrl+Shift+X"))
    conflicts = find_shortcut_conflicts([a, b])
    assert len(conflicts) == 1
    text = describe_conflicts(conflicts)
    assert "Alpha" in text and "Beta" in text


def test_same_action_repeated_shortcut_is_not_conflict(qapp):
    a = QAction("Only")
    a.setShortcuts([QKeySequence("F5"), QKeySequence("F5")])
    assert find_shortcut_conflicts([a]) == {}


def test_long_string_settings_are_accepted(tmp_path) -> None:
    """The saved workspace is base64 and can outgrow the usual 1000 characters."""
    from meshsketch_studio.services.settings import Settings

    settings = Settings(tmp_path / "settings.json")
    long_state = "A" * 5000
    settings.set("layout.state_b64", long_state)
    settings.save()
    assert Settings(tmp_path / "settings.json").get("layout.state_b64") == long_state

    settings.set("general.ui_font", "F" * 5000)
    settings.save()
    assert Settings(tmp_path / "settings.json").get("general.ui_font") == "Microsoft YaHei UI"
