"""LSB Commemorations: data module, engine field, Weeks wheel option, and dated pages."""

import json
import os
import sys
import xml.etree.ElementTree as ET
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from app import app, get_calendar
from liturgical_calendar.data.commemorations import (
    COMMEMORATIONS,
    COMMEMORATIONS_BY_DATE,
    SOURCE,
    commemoration_for,
    commemoration_for_date,
    format_commemoration,
)
from liturgical_calendar.wheel_weeks import build_weeks_wheel_svg


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def _parse_cells(svg: str) -> dict[str, dict]:
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}
    out = {}
    for el in root.iter():
        d_attr = el.attrib.get("data-date")
        if d_attr is None:
            continue
        path_el = el.find("svg:path", ns)
        title_el = el.find("svg:title", ns)
        text_els = el.findall(".//svg:text", ns)
        out[d_attr] = {
            "fill": path_el.attrib.get("fill") if path_el is not None else None,
            "title": title_el.text if title_el is not None else "",
            "texts": ["".join(t.itertext()) for t in text_els],
            "text": " ".join("".join(t.itertext()) for t in text_els),
            "italic": any(t.attrib.get("font-style") == "italic" for t in text_els),
        }
    return out


# ---------------------------------------------------------------------------
# 1. Data module tests
# ---------------------------------------------------------------------------
def test_all_81_commemorations_load_verbatim_from_json():
    json_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "liturgical_calendar", "data", "commemorations.json",
    )
    with open(json_path, encoding="utf-8") as fh:
        raw = json.load(fh)

    assert len(COMMEMORATIONS) == 81
    assert len(COMMEMORATIONS_BY_DATE) == 81
    assert SOURCE == raw["source"]
    assert list(COMMEMORATIONS) == raw["commemorations"]


def test_commemoration_lookup_by_month_day_and_date():
    bach = commemoration_for(7, 28)
    assert bach == {"name": "Johann Sebastian Bach", "title": "Kantor"}
    assert commemoration_for_date(date(2027, 7, 28)) == bach

    monica = commemoration_for(8, 27)
    assert monica == {"name": "Monica", "title": "Mother of Augustine"}

    noah = commemoration_for(11, 29)
    assert noah == {"name": "Noah", "title": ""}

    assert commemoration_for(7, 4) is None
    assert commemoration_for_date(date(2027, 7, 4)) is None


def test_format_commemoration_omits_comma_without_title():
    assert format_commemoration({"name": "Johann Sebastian Bach", "title": "Kantor"}) == (
        "Johann Sebastian Bach, Kantor"
    )
    assert format_commemoration({"name": "Noah", "title": ""}) == "Noah"
    assert format_commemoration(None) == ""


# ---------------------------------------------------------------------------
# 2. Engine field tests (always present regardless of display preference)
# ---------------------------------------------------------------------------
def test_engine_lookup_always_includes_commemoration_field():
    cal = get_calendar(2026)

    # Weekday with commemoration (28 Jul 2027 = Bach)
    info_bach = cal.lookup(date(2027, 7, 28), "three_year")
    assert info_bach["commemoration"] == {"name": "Johann Sebastian Bach", "title": "Kantor"}
    assert info_bach["color"] == "Green"

    # Sunday with commemoration (29 Nov 2026 = Advent 1 + Noah)
    info_adv1 = cal.lookup(date(2026, 11, 29), "three_year")
    assert info_adv1["name"] == "First Sunday in Advent"
    assert info_adv1["color"] == "Blue"
    assert info_adv1["commemoration"] == {"name": "Noah", "title": ""}

    # Feast weekday with commemoration (10 Feb 2027 = Ash Wednesday + Silas)
    info_ash = cal.lookup(date(2027, 2, 10), "three_year")
    assert info_ash["name"] == "Ash Wednesday"
    assert info_ash["color"] == "Purple"
    assert info_ash["commemoration"] == {
        "name": "Silas", "title": "Fellow Worker of St. Peter and St. Paul"
    }

    # Date without commemoration -> explicit None
    info_plain = cal.lookup(date(2027, 7, 4), "three_year")
    assert "commemoration" in info_plain
    assert info_plain["commemoration"] is None


def test_api_day_and_api_today_always_include_commemoration(client):
    r_day = client.get("/api/day/2027-07-28?lectionary=three_year")
    assert r_day.status_code == 200
    assert r_day.get_json()["commemoration"] == {
        "name": "Johann Sebastian Bach", "title": "Kantor"
    }

    r_plain = client.get("/api/day/2027-07-04?lectionary=three_year")
    assert r_plain.status_code == 200
    assert "commemoration" in r_plain.get_json()
    assert r_plain.get_json()["commemoration"] is None

    r_today = client.get("/api/today?date=2027-08-27&lectionary=three_year")
    assert r_today.status_code == 200
    assert r_today.get_json()["commemoration"] == {
        "name": "Monica", "title": "Mother of Augustine"
    }


# ---------------------------------------------------------------------------
# 3. Weeks wheel commemorations tests
# ---------------------------------------------------------------------------
def test_weeks_wheel_commemorations_off_is_byte_identical_to_default():
    cal = get_calendar(2026)
    svg_default = build_weeks_wheel_svg(cal, None, "three_year", emblem_href="")
    svg_off = build_weeks_wheel_svg(cal, None, "three_year", commemorations=False, emblem_href="")
    assert svg_default == svg_off
    assert "Johann Sebastian Bach" not in svg_off
    assert "Monica" not in svg_off


def test_weeks_wheel_commemorations_on_cells_and_feast_wins_and_colour_preserved():
    cal = get_calendar(2026)
    svg_off = build_weeks_wheel_svg(cal, None, "three_year", commemorations=False, emblem_href="")
    svg_on = build_weeks_wheel_svg(cal, None, "three_year", commemorations=True, emblem_href="")

    cells_off = _parse_cells(svg_off)
    cells_on = _parse_cells(svg_on)

    # Commemorations NEVER change a cell's liturgical colour.
    for iso in cells_off:
        assert cells_on[iso]["fill"] == cells_off[iso]["fill"], iso

    # Known weekday commemorations: 28 July = Johann Sebastian Bach; 27 Aug = Monica.
    bach = cells_on["2027-07-28"]
    assert "Johann Sebastian Bach" in bach["text"]
    assert "Kantor" not in bach["text"]         # name only in cell, not title
    assert bach["italic"] is True
    assert "Commemoration: Johann Sebastian Bach, Kantor" in bach["title"]

    monica = cells_on["2027-08-27"]
    assert "Monica" in monica["text"]
    assert "Mother of Augustine" not in monica["text"]
    assert monica["italic"] is True
    assert "Commemoration: Monica, Mother of Augustine" in monica["title"]

    # Feast/Sunday wins rule: 29 Nov 2026 is First Sunday in Advent AND Noah.
    adv1 = cells_on["2026-11-29"]
    assert "First Sunday in Advent" in adv1["text"]
    assert "Noah" not in adv1["text"]
    assert "Commemoration: Noah" in adv1["title"]
    assert "Noah," not in adv1["title"]         # no trailing comma when title empty

    # Weekday feast wins rule: 10 Feb 2027 is Ash Wednesday AND Silas.
    ash = cells_on["2027-02-10"]
    assert "Ash Wednesday" in ash["text"]
    assert "Silas" not in ash["text"]
    assert "Commemoration: Silas, Fellow Worker of St. Peter and St. Paul" in ash["title"]

    # Long names (21 May, 26 Oct in 2026-27; 10 Jan in 2027-28): valid XML, full
    # name + title in <title>, cell text cleanly rendered without blowing up.
    may21 = cells_on["2027-05-21"]
    assert "Emperor" in may21["text"]
    assert "Emperor Constantine, Christian Ruler, and Helena, Mother of Constantine" in may21["title"]

    oct26 = cells_on["2027-10-26"]
    assert "Philipp Nicolai" in oct26["text"]
    assert "Philipp Nicolai, Johann Heermann, and Paul Gerhardt, Hymnwriters" in oct26["title"]

    cal27 = get_calendar(2027)
    cells_27 = _parse_cells(
        build_weeks_wheel_svg(cal27, None, "three_year", commemorations=True, emblem_href="")
    )
    jan10 = cells_27["2028-01-10"]
    assert "Basil" in jan10["text"]
    assert (
        "Basil the Great of Caesarea, Gregory of Nazianzus, and Gregory of Nyssa, "
        "Pastors and Confessors"
    ) in jan10["title"]


def test_wheel_routes_commemorations_param_and_checkbox(client):
    # Default Seasons wheel: no Commemorations checkbox, ignores &commemorations=1.
    r_sea = client.get("/wheel?year=2026&lectionary=three_year")
    assert b'name="commemorations"' not in r_sea.data
    r_sea_c = client.get("/wheel.svg?year=2026&lectionary=three_year&commemorations=1")
    r_sea_0 = client.get("/wheel.svg?year=2026&lectionary=three_year")
    assert r_sea_c.data == r_sea_0.data

    # Weeks wheel default (off): has checkbox unchecked, omits Bach.
    r_wk_off = client.get("/wheel?year=2026&lectionary=three_year&style=weeks")
    assert r_wk_off.status_code == 200
    assert b'name="commemorations"' in r_wk_off.data
    assert b"Johann Sebastian Bach" not in r_wk_off.data

    # Weeks wheel on: HTML, SVG, and PNG honor &commemorations=1.
    r_wk_on = client.get("/wheel?year=2026&lectionary=three_year&style=weeks&commemorations=1")
    assert r_wk_on.status_code == 200
    assert b"Johann Sebastian Bach" in r_wk_on.data
    assert b"&amp;commemorations=1" in r_wk_on.data or b"&commemorations=1" in r_wk_on.data

    r_svg_on = client.get("/wheel.svg?year=2026&lectionary=three_year&style=weeks&commemorations=1")
    assert r_svg_on.status_code == 200
    assert b"Johann Sebastian Bach" in r_svg_on.data

    r_png_on = client.get("/wheel.png?year=2026&lectionary=three_year&style=weeks&commemorations=1&w=1000")
    assert r_png_on.status_code == 200
    assert r_png_on.data[:8] == b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------------------
# 4. Settings preference & dated pages (on vs. off, byte-identical when off)
# ---------------------------------------------------------------------------
def test_settings_page_has_commemorations_preference(client):
    r = client.get("/settings")
    assert r.status_code == 200
    assert b'name="set-commemorations"' in r.data
    assert b"lcms_commemorations" in r.data


def test_day_page_and_lookup_commemorations_on_and_off(client):
    # Off (default): no commemoration line
    r_off = client.get("/day/2027-07-28?lectionary=three_year")
    assert r_off.status_code == 200
    assert b"Johann Sebastian Bach" not in r_off.data
    assert b"result-commemoration" not in r_off.data
    # Explicit off cookie is byte-identical to default (no cookie)
    client.set_cookie("lcms_commemorations", "0")
    assert client.get("/day/2027-07-28?lectionary=three_year").data == r_off.data

    # On (via cookie, as set by Settings): shows "Commemoration: <name>, <title>"
    client.set_cookie("lcms_commemorations", "1")
    r_on = client.get("/day/2027-07-28?lectionary=three_year")
    assert r_on.status_code == 200
    assert b"Commemoration: Johann Sebastian Bach, Kantor" in r_on.data
    # Own observance, colour, and daily readings unchanged
    assert b"Week of Tenth Sunday after Pentecost" in r_on.data
    assert b"season-green" in r_on.data

    # Feast day (Ash Wednesday 2027-02-10 + Silas) shows commemoration as secondary line
    r_feast = client.get("/day/2027-02-10?lectionary=three_year")
    assert b"Ash Wednesday" in r_feast.data
    assert b"Commemoration: Silas, Fellow Worker of St. Peter and St. Paul" in r_feast.data

    # Empty title (2026-11-29 Advent 1 + Noah) omits comma
    r_notitle = client.get("/day/2026-11-29?lectionary=three_year")
    assert b"First Sunday in Advent" in r_notitle.data
    assert b"Commemoration: Noah<" in r_notitle.data
    assert b"Commemoration: Noah," not in r_notitle.data

    # Date Lookup page also honors the preference
    r_lk = client.get("/lookup?date=2027-08-27&lectionary=three_year")
    assert b"Commemoration: Monica, Mother of Augustine" in r_lk.data


def test_home_today_card_commemorations_on_and_off(client):
    r_off = client.get("/")
    assert r_off.status_code == 200
    assert b"today-commemoration" not in r_off.data

    client.set_cookie("lcms_commemorations", "1")
    r_on = client.get("/")
    assert r_on.status_code == 200
    assert b"today-commemoration" in r_on.data


def test_calendar_page_commemorations_on_and_off(client):
    r_off = client.get("/calendar?year=2026&lectionary=three_year")
    assert r_off.status_code == 200
    assert b"Johann Sebastian Bach" not in r_off.data
    assert b"row-commemoration" not in r_off.data
    assert b"comm-tag" not in r_off.data
    assert client.get("/calendar?year=2026&lectionary=three_year&commemorations=0").data == r_off.data

    client.set_cookie("lcms_commemorations", "1")
    r_on = client.get("/calendar?year=2026&lectionary=three_year")
    assert r_on.status_code == 200
    # Weekday commemoration without its own row gets a secondary row in season colour
    assert b"row-commemoration" in r_on.data
    assert b"Johann Sebastian Bach" in r_on.data
    assert b"Monica" in r_on.data
    # Existing row (Advent 1 on 2026-11-29) gets secondary commemoration tag
    assert b"Commemoration: Noah" in r_on.data
    # Existing feast row (Ash Wednesday on 2027-02-10) gets secondary commemoration tag
    assert b"Commemoration: Silas" in r_on.data


def test_daily_lectionary_page_commemorations_on_and_off(client):
    r_off = client.get("/daily?year=2026")
    assert r_off.status_code == 200
    assert b"Johann Sebastian Bach" not in r_off.data
    assert b"daily-comm" not in r_off.data
    assert client.get("/daily?year=2026&commemorations=0").data == r_off.data

    client.set_cookie("lcms_commemorations", "1")
    r_on = client.get("/daily?year=2026")
    assert r_on.status_code == 200
    assert b"daily-comm" in r_on.data
    assert b"Johann Sebastian Bach" in r_on.data
    assert b"Monica" in r_on.data


def test_search_commemorations_on_and_off(client):
    r_off = client.get("/search?q=Bach&year=2026")
    assert r_off.status_code == 200
    assert b"Johann Sebastian Bach" not in r_off.data
    assert b"0 results" in r_off.data
    assert client.get("/search?q=Bach&year=2026&commemorations=0").data == r_off.data

    client.set_cookie("lcms_commemorations", "1")
    r_on = client.get("/search?q=Bach&year=2026")
    assert r_on.status_code == 200
    assert b"Johann Sebastian Bach, Kantor" in r_on.data
    assert b">Commemoration<" in r_on.data
    assert b"/day/2027-07-28" in r_on.data
