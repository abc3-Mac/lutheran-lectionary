"""Weeks Wheel: 52/53-week concentric calendar wheel and /wheel?style=weeks routes."""

import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from app import app, get_calendar, _events_for_display
from liturgical_calendar.wheel import COLOR_HEX, build_wheel_svg
from liturgical_calendar.wheel_weeks import build_weeks_wheel_svg


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def _svg(year=2026, lect="three_year", minor=False, links=True):
    cal = get_calendar(year)
    evs = _events_for_display(cal, lect, minor)
    return build_weeks_wheel_svg(
        cal, evs, lect, include_minor=minor, emblem_href="", include_links=links
    )


def _parse_cells(svg: str) -> list[dict]:
    """Parse all day cells from an SVG string in document order."""
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}
    cells = []
    for el in root.iter():
        d_attr = el.attrib.get("data-date")
        if d_attr is None:
            continue
        tag = el.tag.split("}")[-1]
        path_el = el.find("svg:path", ns)
        title_el = el.find("svg:title", ns)
        texts = [
            "".join(t.itertext())
            for t in el.findall(".//svg:text", ns)
        ]
        cells.append({
            "tag": tag,
            "date": d_attr,
            "href": el.attrib.get("href"),
            "fill": path_el.attrib.get("fill") if path_el is not None else None,
            "title": title_el.text if title_el is not None else None,
            "text": " ".join(texts),
        })
    return cells


def test_52_and_53_week_years_have_exact_day_counts():
    # 2026-27 is 52 weeks (364 days); 2027-28 is 53 weeks (371 days).
    svg_52 = _svg(year=2026)
    cells_52 = _parse_cells(svg_52)
    assert len(cells_52) == 52 * 7 == 364
    assert "52 Weeks" in svg_52

    svg_53 = _svg(year=2027)
    cells_53 = _parse_cells(svg_53)
    assert len(cells_53) == 53 * 7 == 371
    assert "53 Weeks" in svg_53


@pytest.mark.parametrize("year", [2026, 2027, 1583, 2299])
def test_every_date_in_church_year_appears_exactly_once_and_starts_on_advent_1(year):
    cal = get_calendar(year)
    cells = _parse_cells(_svg(year=year))

    expected = []
    d = cal.advent_1
    while d < cal.next_advent_1:
        expected.append(d.isoformat())
        d += timedelta(days=1)

    actual = [c["date"] for c in cells]
    assert len(actual) == len(set(actual)) == len(expected)
    assert actual == expected

    first_date = date.fromisoformat(actual[0])
    assert first_date == cal.advent_1
    assert first_date.isoweekday() == 7  # Sunday


def test_first_of_month_shows_month_name():
    cells = {c["date"]: c for c in _parse_cells(_svg(year=2026))}
    assert "MARCH 1" in cells["2027-03-01"]["text"]
    assert "APRIL 1" in cells["2027-04-01"]["text"]
    assert "AUGUST 1" in cells["2027-08-01"]["text"]
    assert "SEPTEMBER" in cells["2027-09-01"]["text"] and "1" in cells["2027-09-01"]["text"]
    assert "JANUARY 1" in cells["2027-01-01"]["text"]


def test_day_colours_match_engine():
    cal = get_calendar(2026)
    cells = {c["date"]: c for c in _parse_cells(_svg(year=2026, minor=False))}

    # Core seasonal & principal feast colours match COLOR_HEX from the engine.
    expected_colors = {
        cal.advent_1:        "Blue",
        cal.christmas:       "White",
        date(2026, 12, 29):  "White",   # Christmas weekday (no Holy Innocents red bleed)
        date(2026, 12, 30):  "White",
        cal.epiphany:        "White",
        cal.ash_wednesday:   "Purple",
        cal.palm_sunday:     "Scarlet",
        cal.maundy_thursday: "White",
        cal.good_friday:     "Black",
        cal.easter:          "White",
        cal.ascension:       "White",
        cal.pentecost:       "Red",
        cal.holy_trinity:    "White",
        date(2027, 6, 24):   "White",   # Nativity of St. John the Baptist (major feast)
        date(2027, 9, 14):   "Red",     # Holy Cross Day
        date(2027, 9, 28):   "Green",   # Ordinary weekday (no St. Michael bleed)
        date(2027, 9, 29):   "White",   # St. Michael and All Angels
        date(2027, 10, 31):  "Red",     # Reformation Day
        date(2027, 11, 1):   "White",   # All Saints' Day
        cal.last_sunday:     "Green",   # LSB p. x
    }
    for d, color_name in expected_colors.items():
        assert cells[d.isoformat()]["fill"] == COLOR_HEX[color_name], (d, color_name)

    # Minor feasts only take feast colour & label when include_minor=True.
    # 2026-11-30 is St. Andrew (Red, minor=True) inside Advent (Blue).
    assert cells["2026-11-30"]["fill"] == COLOR_HEX["Blue"]
    assert "Andrew" not in cells["2026-11-30"]["text"]

    cells_minor = {c["date"]: c for c in _parse_cells(_svg(year=2026, minor=True))}
    assert cells_minor["2026-11-30"]["fill"] == COLOR_HEX["Red"]
    assert "St. Andrew" in cells_minor["2026-11-30"]["text"]
    assert cells_minor["2026-12-28"]["fill"] == COLOR_HEX["Red"]
    assert "Holy Innocents" in cells_minor["2026-12-28"]["text"]
    assert cells_minor["2026-12-29"]["fill"] == COLOR_HEX["White"]


def test_one_year_vs_three_year_names_and_bands():
    svg_3y = _svg(year=2026, lect="three_year")
    svg_1y = _svg(year=2026, lect="one_year")

    assert "SEASON AFTER PENTECOST" in svg_3y
    assert "SEASON AFTER TRINITY" not in svg_3y
    assert "PRE-LENT" not in svg_3y

    assert "SEASON AFTER TRINITY" in svg_1y
    assert "PRE-LENT" in svg_1y
    assert "Septuagesima" in svg_1y
    assert "Sexagesima" in svg_1y
    assert "Quinquagesima" in svg_1y

    cells_3y = {c["date"]: c for c in _parse_cells(svg_3y)}
    cells_1y = {c["date"]: c for c in _parse_cells(svg_1y)}
    # 2027-05-30 is 1st Sunday after Trinity (one-year) / 2nd Sunday after Pentecost (three-year)
    assert "Second Sunday after Pentecost" in cells_3y["2027-05-30"]["text"]
    assert "First Sunday after Trinity" in cells_1y["2027-05-30"]["text"]


def test_links_and_titles_and_omit_links_option():
    svg_links = _svg(year=2026, links=True)
    cells = _parse_cells(svg_links)
    first = cells[0]
    assert first["tag"] == "a"
    assert first["href"] == "/day/2026-11-29"
    assert first["title"] == "Sunday 29 November 2026 \u2014 First Sunday in Advent"

    # One-year links preserve lectionary parameter.
    cells_1y = _parse_cells(_svg(year=2026, lect="one_year", links=True))
    assert cells_1y[0]["href"] == "/day/2026-11-29?lectionary=one_year"

    # Omitting links replaces <a> with <g>, preserving data-date and <title>.
    svg_nolinks = _svg(year=2026, links=False)
    assert "<a " not in svg_nolinks
    cells_nl = _parse_cells(svg_nolinks)
    assert len(cells_nl) == 364
    assert cells_nl[0]["tag"] == "g"
    assert cells_nl[0]["date"] == "2026-11-29"
    assert cells_nl[0]["title"] == "Sunday 29 November 2026 \u2014 First Sunday in Advent"


def test_no_cell_text_rotated_past_90_degrees():
    svg = _svg(year=2026)
    rots = [float(m) for m in re.findall(r'rotate\((-?[\d.]+)\)', svg)]
    assert len(rots) == 364
    assert all(-90.0 <= r <= 90.0 for r in rots)


def test_deterministic_output():
    a = _svg(year=2026, lect="three_year", minor=False, links=True)
    b = _svg(year=2026, lect="three_year", minor=False, links=True)
    assert a == b


@pytest.mark.parametrize("year", [1583, 1700, 1999, 2026, 2027, 2299])
@pytest.mark.parametrize("lect", ["three_year", "one_year"])
def test_bounds_and_representative_years_build_cleanly(year, lect):
    for minor in (False, True):
        svg = _svg(year=year, lect=lect, minor=minor)
        assert svg.startswith("<svg")
        ET.fromstring(svg)  # valid well-formed XML


def test_wheel_routes_support_style_weeks_and_keep_default_unchanged(client):
    # Default /wheel is still the seasons style and includes the Seasons/Weeks toggle.
    r_def = client.get("/wheel?year=2026&lectionary=three_year")
    assert r_def.status_code == 200
    assert b"style=weeks" in r_def.data
    assert b">Seasons<" in r_def.data
    assert b">Weeks<" in r_def.data
    assert b'data-date="2026-11-29"' not in r_def.data

    # Unknown style falls back to seasons.
    r_bad = client.get("/wheel.svg?year=2026&lectionary=three_year&style=bogus")
    r_sea = client.get("/wheel.svg?year=2026&lectionary=three_year")
    assert r_bad.status_code == 200
    assert r_bad.data == r_sea.data

    # /wheel?style=weeks renders the weeks wheel with day links.
    r_wk = client.get("/wheel?year=2026&lectionary=three_year&style=weeks")
    assert r_wk.status_code == 200
    assert b'data-date="2026-11-29"' in r_wk.data
    assert b'href="/day/2026-11-29"' in r_wk.data
    assert b"&amp;style=weeks" in r_wk.data or b"&style=weeks" in r_wk.data

    # /wheel.svg?style=weeks returns valid SVG.
    r_svg = client.get("/wheel.svg?year=2026&lectionary=three_year&style=weeks")
    assert r_svg.status_code == 200
    assert r_svg.mimetype == "image/svg+xml"
    assert b'data-date="2026-11-29"' in r_svg.data

    # /wheel.png?style=weeks renders a valid PNG.
    r_png = client.get("/wheel.png?year=2026&lectionary=three_year&style=weeks&w=1000")
    assert r_png.status_code == 200
    assert r_png.mimetype == "image/png"
    assert r_png.data[:8] == b"\x89PNG\r\n\x1a\n"
