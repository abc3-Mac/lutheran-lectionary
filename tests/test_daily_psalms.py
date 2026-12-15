"""Psalms for the day (The Lutheran Hymnal, 1941, p. 166): table, short months, pages, setting."""

import calendar
import os
import re
import sys
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pytest

from liturgical_calendar import daily_psalms as DP

WHOLE = [str(p) for p in range(1, 119)] + [f"119.{n}" for n in range(1, 23)] + [str(p) for p in range(120, 151)]


def _expand(span):
    if isinstance(span, str):
        a, b = map(int, span.split(":")[1].split("-"))
        return [f"119.{n}" for n in range(a, b + 1)]
    return [str(p) for p in range(span[0], span[1] + 1)]


def _read(days):
    return [p for d in days for span in DP.spans_for_date(d) for p in _expand(span)]


@pytest.fixture
def client():
    import app as A
    A.app.config["TESTING"] = True
    return A.app.test_client()


def _html(client, url):
    r = client.get(url)
    assert r.status_code == 200, url
    return r.get_data(as_text=True)


# The table exactly as printed, kept apart from the module's own form so a slip in either shows.
PRINTED = """1 1-4 5-8|2 9-11 12-17|3 18 19-22|4 23-25 26-30|5 31,32 33,34|6 35 36,37|7 38 39-41|8 42-44 45-48
9 49 50,51|10 52-54 55-57|11 58,59 60-63|12 64,65 66-68|13 69 70-72|14 73 74-76|15 77 78|16 79,80 81-83
17 84,85 86-88|18 89 90-92|19 93-95 96-100|20 101,102 103,104|21 105 106|22 107 108-111|23 112-115 116-118
24 119:1-5 119:6-11|25 119:12-16 119:17-22|26 120-125 126-132|27 133-135 136-139|28 140,141 142,143
29 144 145|30 146 147|31 148 149,150"""


def test_table_is_the_printed_one():
    rows = [r.split() for r in re.split(r"[|\n]", PRINTED)]
    assert [int(r[0]) for r in rows] == list(range(1, 32)) == sorted(DP.TABLE)
    for day, *offices in rows:
        for span, printed in zip(DP.TABLE[int(day)], offices):
            if not isinstance(span, str):
                a, b = span
                span = str(a) if a == b else f"{a},{b}" if b == a + 1 else f"{a}-{b}"
            assert span == printed, day


def test_every_month_reads_the_whole_psalter_once():
    for year in range(2025, 2033):
        for month in range(1, 13):
            n = calendar.monthrange(year, month)[1]
            days = [date(year, month, k) for k in range(1, min(n, 28) + 1 if month == 2 else n + 1)]
            assert _read(days) == WHOLE, (year, month)


def test_29_february_has_the_29th():
    assert DP.spans_for_date(date(2028, 2, 29)) == DP.TABLE[29]
    assert DP.spans_for_date(date(2028, 2, 28)) == DP.FEBRUARY_28


def test_psalm_119_parts_become_verses():
    spans = [DP.for_date(date(2026, 12, d))[o]["ref"] for d in (24, 25) for o in ("morning", "evening")]
    assert spans == ["Psalm 119:1-40", "Psalm 119:41-88", "Psalm 119:89-128", "Psalm 119:129-176"]


def test_page(client):
    html = _html(client, "/psalms")
    assert html.count('id="psalms-day-') == 31 and "The Lutheran Hymnal" in html
    ids = re.findall(r'\sid="([^"]+)"', html)
    assert len(ids) == len(set(ids)) and "{{" not in html


@pytest.mark.parametrize("d,morning,evening,row", [
    ("2026-12-15", "Psalm 77", "Psalm 78", "psalms-day-15"),
    ("2026-12-30", "Psalm 146", "Psalm 147", "psalms-day-30"),
    ("2026-11-30", "Psalms 146, 147", "Psalms 148–150", "psalms-short-30"),
    ("2027-02-28", "Psalms 140–144", "Psalms 145–150", "psalms-short-feb28"),
])
def test_api(client, d, morning, evening, row):
    j = client.get(f"/api/psalms/{d}").get_json()
    assert (j["morning"]["label"], j["evening"]["label"], j["row"]) == (morning, evening, row)
    assert f'id="{row}"' in _html(client, "/psalms")


def test_api_rejects_bad_dates(client):
    assert client.get("/api/psalms/2026-02-30").status_code == 400


def test_off_by_default_and_setting(client):
    assert "result-psalms" not in _html(client, "/day/2026-12-15")
    assert "today-psalms" not in _html(client, "/")
    html = _html(client, "/settings")
    assert 'name="set-psalms"' in html and "lcms_psalms" in html
    client.set_cookie("lcms_psalms", "1")
    assert "today-psalms" in _html(client, "/")
    assert "result-psalms" not in _html(client, "/day/2026-12-15?psalms=0")


@pytest.mark.parametrize("lect", ["three_year", "one_year", "ogtl", "selk", "wue"])
def test_line_shows_and_changes_nothing_else(client, lect):
    url = f"/lookup?date=2026-12-15&lectionary={lect}"
    off, on = _html(client, url), _html(client, url + "&psalms=1")
    assert "Psalm 77" in on and "Psalm 78" in on
    strip = re.sub(r'\s*<div class="result-commemoration result-psalms">.*?</div>', "", on)
    assert strip.replace("&amp;psalms=1", "").replace("&psalms=1", "") == off


def test_day_api_unchanged(client):
    url = "/api/day/2026-12-15?lectionary=three_year"
    plain = client.get(url).get_json()
    client.set_cookie("lcms_psalms", "1")
    assert client.get(url).get_json() == plain
