"""The Psalter over the days of the month, as tabled in The Lutheran Hymnal (1941), p. 166.

Every psalm once a month, some in the morning and some in the evening. The table was checked against
the printed page; tests/test_daily_psalms.py proves that it holds all 150 psalms once, in order, with
Psalm 119 in its 22 parts (the hymnal prints "119:1-5": those are parts of eight verses, not verses).

Short months follow the hymnal: in a month of thirty days the 30th also takes the psalms of the 31st,
and 28 February takes everything that is left. The hymnal says nothing about 29 February; here it
simply has the psalms tabled for the 29th.
"""

from datetime import date, timedelta

from liturgical_calendar.utils import bg_url

SOURCE = "The Lutheran Hymnal (St. Louis: Concordia, 1941), p. 166"

# day: ((morning first, last), (evening first, last))
TABLE = {
    1: ((1, 4), (5, 8)),            2: ((9, 11), (12, 17)),         3: ((18, 18), (19, 22)),
    4: ((23, 25), (26, 30)),        5: ((31, 32), (33, 34)),        6: ((35, 35), (36, 37)),
    7: ((38, 38), (39, 41)),        8: ((42, 44), (45, 48)),        9: ((49, 49), (50, 51)),
    10: ((52, 54), (55, 57)),       11: ((58, 59), (60, 63)),       12: ((64, 65), (66, 68)),
    13: ((69, 69), (70, 72)),       14: ((73, 73), (74, 76)),       15: ((77, 77), (78, 78)),
    16: ((79, 80), (81, 83)),       17: ((84, 85), (86, 88)),       18: ((89, 89), (90, 92)),
    19: ((93, 95), (96, 100)),      20: ((101, 102), (103, 104)),   21: ((105, 105), (106, 106)),
    22: ((107, 107), (108, 111)),   23: ((112, 115), (116, 118)),
    24: ("119:1-5", "119:6-11"),    25: ("119:12-16", "119:17-22"),
    26: ((120, 125), (126, 132)),   27: ((133, 135), (136, 139)),   28: ((140, 141), (142, 143)),
    29: ((144, 144), (145, 145)),   30: ((146, 146), (147, 147)),   31: ((148, 148), (149, 150)),
}
THIRTIETH_OF_SHORT_MONTH = ((146, 147), (148, 150))
FEBRUARY_28 = ((140, 144), (145, 150))


def _office(span) -> dict:
    """{"label", "ref", "url"}: what to print, and the passage to look up."""
    if isinstance(span, str):                       # parts of Psalm 119, eight verses each
        a, b = (int(n) for n in span.split(":")[1].split("-"))
        v1, v2 = (a - 1) * 8 + 1, b * 8
        ref = f"Psalm 119:{v1}-{v2}"
        return {"label": f"Psalm 119, parts {a}–{b} (vv. {v1}–{v2})", "ref": ref, "url": bg_url(ref)}
    a, b = span
    if a == b:
        label = f"Psalm {a}"
    else:
        label = f"Psalms {a}, {b}" if b == a + 1 else f"Psalms {a}–{b}"
    ref = f"Psalm {a}" if a == b else f"Psalm {a}-{b}"
    return {"label": label, "ref": ref, "url": bg_url(ref)}


def _row(pair) -> dict:
    return {"morning": _office(pair[0]), "evening": _office(pair[1])}


def spans_for_date(d: date):
    """The (morning, evening) spans for a date, short months included."""
    if (d.month, d.day) == (2, 28):
        return FEBRUARY_28
    if d.day == 30 and (d + timedelta(1)).day == 1:
        return THIRTIETH_OF_SHORT_MONTH
    return TABLE[d.day]


def for_date(d: date) -> dict:
    """{"morning": {...}, "evening": {...}} for a date."""
    return _row(spans_for_date(d))


def table() -> list:
    """The 31 printed lines, for the page."""
    return [dict(_row(TABLE[n]), day=n) for n in range(1, 32)]


def short_month_rows() -> list:
    return [dict(_row(THIRTIETH_OF_SHORT_MONTH), key="30", label="The 30th, in April, June, September and November"),
            dict(_row(FEBRUARY_28), key="feb28", label="28 February")]
