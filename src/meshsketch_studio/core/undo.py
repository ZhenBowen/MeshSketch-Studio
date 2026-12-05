"""Snapshot based undo/redo stack.

The document stores parameters rather than dense per-element arrays, so a full
document snapshot is small even for a 1000x1000 mesh.  Snapshots make every
edit (including topology regeneration and layer changes) undoable with a
single, well-tested mechanism.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass
class UndoCommand:
    label: str
    before: dict
    after: dict


class UndoStack:
    def __init__(self, capacity: int = 100) -> None:
        self.capacity = max(1, int(capacity))
        self._commands: list[UndoCommand] = []
        self._index = 0
        self._save_index = 0
        self._listeners: list[Callable[[], None]] = []

    # -- state --------------------------------------------------------
    def add_listener(self, callback: Callable[[], None]) -> None:
        self._listeners.append(callback)

    def _notify(self) -> None:
        for callback in list(self._listeners):
            callback()

    @property
    def can_undo(self) -> bool:
        return self._index > 0

    @property
    def can_redo(self) -> bool:
        return self._index < len(self._commands)

    @property
    def is_dirty(self) -> bool:
        return self._index != self._save_index

    @property
    def undo_label(self) -> str:
        return self._commands[self._index - 1].label if self.can_undo else ""

    @property
    def redo_label(self) -> str:
        return self._commands[self._index].label if self.can_redo else ""

    @property
    def index(self) -> int:
        return self._index

    @property
    def count(self) -> int:
        return len(self._commands)

    def labels(self) -> list[tuple[str, bool]]:
        """Return (label, is_applied) for the history panel."""
        return [
            (command.label, position < self._index)
            for position, command in enumerate(self._commands)
        ]

    # -- editing ------------------------------------------------------
    def clear(self) -> None:
        self._commands.clear()
        self._index = 0
        self._save_index = 0
        self._notify()

    def push(self, before: dict, after: dict, label: str) -> bool:
        if before == after:
            return False
        if self._index < len(self._commands):
            del self._commands[self._index :]
        self._commands.append(UndoCommand(label, before, after))
        self._index += 1
        if len(self._commands) > self.capacity:
            drop = len(self._commands) - self.capacity
            del self._commands[:drop]
            self._index -= drop
            self._save_index = max(-1, self._save_index - drop)
        self._notify()
        return True

    def undo(self) -> dict | None:
        if not self.can_undo:
            return None
        self._index -= 1
        snapshot = self._commands[self._index].before
        self._notify()
        return snapshot

    def redo(self) -> dict | None:
        if not self.can_redo:
            return None
        snapshot = self._commands[self._index].after
        self._index += 1
        self._notify()
        return snapshot

    def mark_saved(self) -> None:
        self._save_index = self._index
        self._notify()

    def mark_clean(self) -> None:
        self.mark_saved()

    def jump_to(self, index: int) -> dict | None:
        """Move to a history position, returning the document snapshot there."""
        index = max(0, min(int(index), len(self._commands)))
        if index == self._index:
            return None
        if index < self._index:
            snapshot = self._commands[index].after
        else:
            snapshot = self._commands[index - 1].after
        self._index = index
        self._notify()
        return snapshot
