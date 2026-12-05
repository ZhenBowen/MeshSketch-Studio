"""Identifier and naming helpers."""

from __future__ import annotations

import re
import uuid

_INVALID = re.compile(r"[^\w\-\u4e00-\u9fff ]+", re.UNICODE)


def new_id(prefix: str = "") -> str:
    """Return a globally unique, persistent identifier."""
    uid = uuid.uuid4().hex
    return f"{prefix}{uid[:12]}" if prefix else uid


def sanitize_name(name: str, fallback: str = "item") -> str:
    cleaned = _INVALID.sub("_", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or fallback


def unique_name(base: str, existing: set[str]) -> str:
    """Append a numeric suffix until *base* is unique among *existing* names."""
    candidate = sanitize_name(base)
    if candidate not in existing:
        return candidate
    index = 2
    while f"{candidate} {index}" in existing:
        index += 1
    return f"{candidate} {index}"
