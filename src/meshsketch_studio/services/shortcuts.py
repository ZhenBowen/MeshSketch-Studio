"""Keyboard shortcut helpers: conflict detection for the settings UI."""

from __future__ import annotations

from collections import defaultdict

from PySide6.QtGui import QAction, QKeySequence


def find_shortcut_conflicts(actions) -> dict[str, list[str]]:
    """Return native shortcut text -> action labels for duplicate bindings.

    ``actions`` is any iterable of ``QAction`` (or objects exposing the same
    ``shortcuts()``/``shortcut()`` API). Empty shortcuts are ignored, and an
    action that deliberately registers the same sequence twice is not
    reported as a conflict with itself.
    """
    groups: dict[str, list[str]] = defaultdict(list)
    for action in actions:
        if not isinstance(action, QAction):
            continue
        sequences = list(action.shortcuts())
        primary = action.shortcut()
        if not primary.isEmpty():
            sequences.append(primary)
        seen: set[str] = set()
        for sequence in sequences:
            if sequence.isEmpty():
                continue
            text = sequence.toString(QKeySequence.SequenceFormat.NativeText)
            if text in seen:
                continue
            seen.add(text)
            label = action.text().replace("&", "").strip() or text
            groups[text].append(label)
    return {key: values for key, values in groups.items() if len(values) > 1}


def describe_conflicts(conflicts: dict[str, list[str]]) -> str:
    """Human-readable summary for dialogs and tests."""
    lines: list[str] = []
    for shortcut, labels in sorted(conflicts.items()):
        lines.append(f"{shortcut}: " + ", ".join(labels))
    return "\n".join(lines)
