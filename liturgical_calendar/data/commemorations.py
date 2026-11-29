"""
LSB Commemorations — names, titles, and fixed dates only.

Single source of truth: ``commemorations.json`` in this package directory,
transcribed from *Lutheran Service Book* (2006), pp. xii–xiii.

Commemorations are informational / devotional only: they carry no propers,
collects, or readings, never change a day's liturgical colour, and never
replace or outrank a Sunday or feast.
"""

from __future__ import annotations

import json
import os
from datetime import date

_JSON_PATH = os.path.join(os.path.dirname(__file__), "commemorations.json")

with open(_JSON_PATH, encoding="utf-8") as _fh:
    _RAW = json.load(_fh)

SOURCE: str = _RAW["source"]

COMMEMORATIONS: tuple[dict, ...] = tuple(
    {
        "month": int(entry["month"]),
        "day":   int(entry["day"]),
        "name":  str(entry["name"]),
        "title": str(entry["title"]),
    }
    for entry in _RAW["commemorations"]
)

COMMEMORATIONS_BY_DATE: dict[tuple[int, int], dict] = {
    (entry["month"], entry["day"]): entry for entry in COMMEMORATIONS
}


def commemoration_for(month: int, day: int) -> dict | None:
    """Return ``{"name": ..., "title": ...}`` for ``(month, day)``, or None."""
    entry = COMMEMORATIONS_BY_DATE.get((month, day))
    if entry is None:
        return None
    return {"name": entry["name"], "title": entry["title"]}


def commemoration_for_date(d: date) -> dict | None:
    """Return ``{"name": ..., "title": ...}`` for date ``d``, or None."""
    return commemoration_for(d.month, d.day)


def format_commemoration(comm: dict | None) -> str:
    """Format as '<name>, <title>' (omitting the comma when title is empty)."""
    if not comm:
        return ""
    name = comm.get("name", "")
    title = comm.get("title", "")
    return f"{name}, {title}" if title else name
