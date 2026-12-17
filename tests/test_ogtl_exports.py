"""German lectionary (ogtl / selk) in the exports and the remaining pages: search, iCal, the day
and year PDFs, the wheels, the propers table, the home toggles and the weekday names. The LSB
series must come out of every one of them unchanged."""

import base64
import hashlib
import os
import re
import sys
import zlib
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pytest

from app import app
from liturgical_calendar.data.ogtl import OGTL_DAYS
from liturgical_calendar.german import german_year
from liturgical_calendar.wheel import COLOR_HEX

GERMAN = ("ogtl", "selk")


@pytest.fixture(scope="module")
def client():
    return app.test_client()


def pdf_text(data: bytes) -> str:
    """Text of a ReportLab PDF with the standard library only: every content stream
    (ASCII85 + Flate), every string shown with Tj, decoded as WinAnsi, whitespace collapsed."""
    chunks = []
    for m in re.finditer(rb"/Filter \[ /ASCII85Decode /FlateDecode \][^>]*>>\s*stream\r?\n(.*?)endstream",
                         data, re.S):
        enc = re.sub(rb"\s", b"", m.group(1))
        if enc.endswith(b"~>"):
            enc = enc[:-2]
        raw = zlib.decompress(base64.a85decode(enc))
        for t in re.findall(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", raw):
            t = re.sub(rb"\\(\d{3})", lambda mm: bytes([int(mm.group(1), 8)]), t)
            t = re.sub(rb"\\([()\\])", rb"\1", t)
            chunks.append(t.decode("cp1252"))
    return re.sub(r"\s+", " ", " ".join(chunks))


# --- 7. weekday names ------------------------------------------------------------------

@pytest.mark.parametrize("lect", GERMAN)
def test_weekday_name_is_german(client, lect):
    j = client.get(f"/api/day/2026-12-01?lectionary={lect}").get_json()
    assert j["name"] == "Woche nach 1. Sonntag im Advent"
    assert j["sun_name"] == "1. Sonntag im Advent" and j["is_weekday"]
    t = client.get(f"/api/today?date=2026-12-01&lectionary={lect}").get_json()
    assert t["name"] == "Woche nach 1. Sonntag im Advent"
    assert t["daily"] is None                       # no LSB daily lectionary in the German orders
    # Sundays keep their own name
    assert client.get(f"/api/day/2026-11-29?lectionary={lect}").get_json()["name"] == "1. Sonntag im Advent"
    assert b"Woche nach 1. Sonntag im Advent" in client.get(f"/day/2026-12-01?lectionary={lect}").data


def test_weekday_name_lsb_unchanged(client):
    for lect in ("three_year", "one_year"):
        j = client.get(f"/api/day/2026-12-01?lectionary={lect}").get_json()
        assert j["name"].startswith("Week of ")
        assert client.get(f"/api/today?date=2026-12-01&lectionary={lect}").get_json()["name"].startswith("Week of ")


def test_no_mixed_week_of_label_in_german_year(client):
    d = date(2026, 11, 29)
    while d < date(2027, 11, 28):
        j = client.get(f"/api/day/{d}?lectionary=ogtl").get_json()
        assert not j["name"].startswith("Week of"), (d, j["name"])
        if j["is_weekday"]:
            assert j["name"] == f"Woche nach {j['sun_name']}"
        d += timedelta(days=1)


# --- 1. search -------------------------------------------------------------------------

def _search_names(client, q, lect=None, year=2026):
    qs = {"q": q, "year": year}
    if lect:
        qs["lectionary"] = lect
    html = client.get("/search", query_string=qs).data.decode()
    return re.findall(r'class="search-result-name">\s*<a [^>]*>(.*?)</a>', html), html


@pytest.mark.parametrize("lect", GERMAN)
@pytest.mark.parametrize("q,expect", [
    ("Okuli", "3. Sonntag der Passionszeit – Okuli"),
    ("Oculi", "3. Sonntag der Passionszeit – Okuli"),            # Latin spelling
    ("Lätare", "4. Sonntag der Passionszeit – Lätare"),
    ("Laetare", "4. Sonntag der Passionszeit – Lätare"),
    ("Buß- und Bettag", "Buß- und Bettag"),
    ("Buss", "Buß- und Bettag"),
    ("Buss und Bettag", "Buß- und Bettag"),
    ("Invocavit", "1. Sonntag der Passionszeit – Invokavit"),
    ("Reminiscere", "2. Sonntag der Passionszeit – Reminiszere"),
    ("Judica", "5. Sonntag der Passionszeit – Judika"),
    ("Misericordias Domini", "2. Sonntag nach Ostern – Miserikordias Domini"),
    ("Cantate", "4. Sonntag nach Ostern – Kantate"),
    ("Esto mihi", "Sonntag vor der Passionszeit – Estomihi"),
    ("Ewigkeitssonntag", "Letzter Sonntag des Kirchenjahres – Ewigkeitssonntag"),
    ("Mt 21,1-11", "1. Sonntag im Advent"),                        # hyphen for the en dash
    ("Röm 13,8", "1. Sonntag im Advent"),
    ("Roem 13", "1. Sonntag im Advent"),
    ("1 Kor 4,1", "3. Sonntag im Advent"),                          # "1. Kor 4,1–5"
    ("Romans 13:8", "1. Sonntag im Advent"),                        # English form of the reference
    ("Sach 9,9b", "1. Sonntag im Advent"),                          # Wochenspruch
])
def test_german_search_hits(client, lect, q, expect):
    names, html = _search_names(client, q, lect)
    assert expect in names, (q, names)
    assert "3-Year" not in html and "1-Year" not in html
    assert f"?lectionary={lect}" in html


def test_german_search_wochenlied_ogtl_only(client):
    assert "1. Sonntag im Advent" in _search_names(client, "Nun komm, der Heiden Heiland", "ogtl")[0]
    assert _search_names(client, "Nun komm, der Heiden Heiland", "selk")[0] == []


def test_german_search_finds_alternatives_and_services(client):
    assert any("Totensonntag" in n for n in _search_names(client, "Totensonntag", "ogtl")[0])
    assert "Gedenktag der Entschlafenen" in _search_names(client, "Entschlafenen", "selk")[0]
    assert "Christnacht" in _search_names(client, "Christnacht", "ogtl")[0]


def test_lsb_search_unchanged(client):
    """Without a German lectionary the search runs over both LSB series exactly as before."""
    for q in ("Cantate", "Luke 15", "Trinity"):
        names, html = _search_names(client, q)
        assert names and "both lectionaries" in html
        assert not any(n in {v["name"] for v in OGTL_DAYS.values()} for n in names)
        assert "lectionary=ogtl" not in html and "lectionary=selk" not in html
        # an unknown lectionary value falls back to the LSB search
        assert _search_names(client, q, "three_year")[0] == names
    assert _search_names(client, "Okuli")[0] == []


# --- 2. iCal ---------------------------------------------------------------------------

def _events(ics: bytes) -> dict:
    from icalendar import Calendar
    out = {}
    for comp in Calendar.from_ical(ics).walk("VEVENT"):
        out.setdefault(comp.decoded("DTSTART"), []).append(comp)
    return out


def _ev(events, d, summary_part):
    found = [e for e in events.get(d, []) if summary_part in str(e["SUMMARY"])]
    assert found, (d, [str(e["SUMMARY"]) for e in events.get(d, [])])
    return found[0]


@pytest.mark.parametrize("lect", GERMAN)
def test_ical_known_sunday(client, lect):
    r = client.get(f"/export/ical?year=2026&lectionary={lect}")
    assert r.status_code == 200
    assert f"German_Lectionary_2026-2027_{lect}.ics" in r.headers["Content-Disposition"]
    evs = _events(r.data)
    a1 = _ev(evs, date(2026, 11, 29), "1. Sonntag im Advent")
    assert str(a1["SUMMARY"]) == "1. Sonntag im Advent"
    desc = str(a1["DESCRIPTION"])
    assert "AT: Sach 9,9–10" in desc
    assert "Evangelium: Mt 21,1–11" in desc
    assert "Psalm: Ps 24,1-10" in desc
    assert "Wochenspruch: Sach 9,9b" in desc
    assert "Predigttext (Reihe III): Sach 9,9–10" in desc
    assert str(a1["UID"]) == f"2026-11-29-1-advent-{lect}@lectionary.collver.biz"
    assert str(a1["URL"]).endswith(f"/day/2026-11-29?lectionary={lect}")
    assert str(a1["X-APPLE-CALENDAR-COLOR"]) == COLOR_HEX["Purple"]
    if lect == "ogtl":
        assert "Epistel: Röm 13,8–12" in desc
        assert "Wochenlied: EG 4: Nun komm, der Heiden Heiland" in desc
        assert "SELK" not in desc
    else:
        assert "Epistel: Röm 13,8-12(13-14)" in desc
        assert "Wochenlied" not in desc
        assert "SELK Epistel: Röm 13,8-12(13-14) in place of Röm 13,8–12" in desc
        assert "Anstößige" not in desc          # the paper's reasons are not published
    # no LSB content
    assert b"Daily Lectionary" not in r.data and b"Introit" not in r.data and b"LSB" not in r.data


@pytest.mark.parametrize("lect", GERMAN)
def test_ical_leading_days_follow_the_engine(client, lect):
    evs = _events(client.get(f"/export/ical?year=2026&lectionary={lect}").data)
    cases = [
        (date(2027, 10, 3), "Erntedankfest", "19. Sonntag nach Trinitatis"),
        (date(2027, 8, 1), "Kirche und Israel", "Gedenktag der Zerstörung Jerusalems"),
        (date(2027, 10, 31), "Reformationsfest", "23. Sonntag nach Trinitatis"),
        (date(2027, 11, 21), "Ewigkeitssonntag",
         "Gedenktag der Entschlafenen" if lect == "selk" else "Totensonntag"),
    ]
    for d, lead, alt in cases:
        main = _ev(evs, d, lead)
        assert f"Also appointed: " in str(main["DESCRIPTION"]) and alt in str(main["DESCRIPTION"])
        # the alternative has no event of its own
        assert not [e for e in evs[d] if str(e["SUMMARY"]).endswith(alt)], d
    assert str(_ev(evs, date(2027, 10, 31), "Reformationsfest")["X-APPLE-CALENDAR-COLOR"]) == COLOR_HEX["Red"]
    # other services keep their own event
    assert _ev(evs, date(2026, 12, 24), "Christnacht")


@pytest.mark.parametrize("lect", GERMAN)
def test_ical_minor_switch(client, lect):
    with_minor = _events(client.get(f"/export/ical?year=2026&lectionary={lect}").data)
    without = _events(client.get(f"/export/ical?year=2026&lectionary={lect}&minor=0").data)
    assert _ev(with_minor, date(2026, 11, 30), "Andreas")
    assert date(2026, 11, 30) not in without
    assert sum(map(len, without.values())) < sum(map(len, with_minor.values()))
    sub = client.get(f"/export/ical/subscribe?lectionary={lect}&minor=0").data
    assert b"Tag des Apostels Andreas" not in sub and b"German Order" in sub
    assert b"Tag des Apostels Andreas" in client.get(f"/export/ical/subscribe?lectionary={lect}").data


def test_ical_lsb_unchanged(client, monkeypatch):
    """The LSB .ics ignores the German-only switch and, apart from the saints' days added in
    December 2026 and the corrected one-year readings, keeps its exact pre-German bytes."""
    import icalendar
    from liturgical_calendar import calculator
    from liturgical_calendar.calculator import LiturgicalCalendar
    expected = {"three_year": "6fac51d10f59ad59bc01070d9eb9331104017c75b2e1fe04626dc0fac2f091df",
                "one_year": "a2691c449bb2539ff7af7579b86514b14e7de7e4258aad6d2be52604ac832031"}
    for lect, sha in expected.items():
        body = client.get(f"/export/ical?year=2026&lectionary={lect}").data
        assert client.get(f"/export/ical?year=2026&lectionary={lect}&minor=0").data == body
        assert b"Wochenspruch" not in body and b"German" not in body
        tag = "3yr" if lect == "three_year" else "1yr"
        assert f"LCMS_Lectionary_2026-2027_{tag}.ics" in \
            client.get(f"/export/ical?year=2026&lectionary={lect}").headers["Content-Disposition"]
        if icalendar.__version__ == "7.1.2":       # the version the hashes were taken with
            with monkeypatch.context() as m:
                m.setattr(LiturgicalCalendar, "sanctoral_events", lambda *a, **k: [])
                # the old one-year file wrongly carried the three-year readings
                m.setattr(calculator, "slot_readings",
                          lambda slot, series, d, lectionary: calculator.slot_info(slot, series, d).get("readings"))
                body = client.get(f"/export/ical?year=2026&lectionary={lect}").data
            assert hashlib.sha256(body).hexdigest() == sha, lect


# --- 3. PDFs ---------------------------------------------------------------------------

@pytest.mark.parametrize("lect", GERMAN)
@pytest.mark.parametrize("style", ["", "&style=document"])
def test_day_pdf(client, lect, style):
    r = client.get(f"/day/2026-11-29/pdf?lectionary={lect}{style}")
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    t = pdf_text(r.data)
    assert "1. Sonntag im Advent" in t
    assert "Sach 9,9–10" in t and "Mt 21,1–11" in t and "Ps 24,1-10" in t
    assert "Predigtreihe III" in t
    for heading in ("Appointed Readings", "Proper of the Week"):
        assert heading in t or heading.upper() in t
    assert "Wochenspruch" in t or "WOCHENSPRUCH" in t
    assert "Hallelujavers" in t or "HALLELUJAVERS" in t
    for r_ in ("I", "II", "III", "IV", "V", "VI"):
        assert f"{r_}: {OGTL_DAYS['1-advent']['reihen'][r_]}" in t
    for lsb in ("Hymn of the Day", "HYMN OF THE DAY", "Daily Lectionary", "DAILY LECTIONARY",
                "Collect", "COLLECT", "Introit", "INTROIT", "Lutheran Service Book"):
        assert lsb not in t, lsb
    if lect == "selk":
        assert "Röm 13,8-12(13-14)" in t
        assert "Röm 13,8-12(13-14) in place of Röm 13,8–12" in t and "Anstößige" not in t
        assert "Wochenlied" not in t
    else:
        assert "Röm 13,8–12" in t and "EG 4: Nun komm, der Heiden Heiland" in t
        assert "SELK" not in t.replace("SELK synod paper", "")


def test_day_pdf_weekday_and_alternatives(client):
    t = pdf_text(client.get("/day/2026-12-01/pdf?lectionary=ogtl&style=document").data)
    assert "Woche nach 1. Sonntag im Advent" in t
    t = pdf_text(client.get("/day/2027-11-21/pdf?lectionary=selk").data)
    assert "Ewigkeitssonntag" in t and "Gedenktag der Entschlafenen" in t and "Dan 12,1b-3" in t
    t = pdf_text(client.get("/day/2026-11-30/pdf?lectionary=ogtl&style=document").data)
    assert "Also Today: Tag des Apostels Andreas" in t and "Röm 10,9–18" in t


@pytest.mark.parametrize("lect", GERMAN)
def test_year_pdf(client, lect):
    r = client.get(f"/pdf?year=2026&lectionary={lect}&minor=1")
    assert r.status_code == 200
    t = pdf_text(r.data)
    assert "Predigtreihe III" in t and "Proper of the Week" in t
    for name in ("1. Sonntag im Advent", "Buß- und Bettag", "Erntedankfest", "Aschermittwoch"):
        assert name in t, name
    assert "Sach 9,9–10" in t and "Wochenspruch" in t
    assert "or: " in t                                # alternatives are marked
    assert "Tag des Apostels Andreas" in t
    assert "Tag des Apostels Andreas" not in pdf_text(
        client.get(f"/pdf?year=2026&lectionary={lect}&minor=0").data)


# --- 4. wheels -------------------------------------------------------------------------

_WEDGE = re.compile(r'fill="(#[0-9a-f]{6})" stroke="#f6f1e7" stroke-width="1.1"/><text [^>]*>([^<]*)</text>')


def _wedges(svg: str) -> dict:
    return {name: fill for fill, name in _WEDGE.findall(svg)}


@pytest.mark.parametrize("lect", GERMAN)
def test_seasons_wheel(client, lect):
    svg = client.get(f"/wheel.svg?year=2026&lectionary={lect}&minor=0&dates=none").data.decode()
    w = _wedges(svg)
    expect = {
        "1. Advent": "Purple",
        "Christfest I": "White",
        "Letzter So. n. Epiphanias": "White",
        "Estomihi": "Green",
        "Aschermittwoch": "Purple",
        "Okuli": "Purple",
        "Ostersonntag": "White",
        "Pfingstmontag": "Red",
        "5. So. n. Trinitatis": "Green",
        "Buß- und Bettag": "Purple",
        "Ewigkeitssonntag": "White",
    }
    for name, color in expect.items():
        assert w.get(name) == COLOR_HEX[color], (name, w.get(name))
    # one wedge per leading day: no alternatives or other services, no lesser feasts
    gy = german_year(2026)
    assert len(w) == len([p for p in gy.placements if p[2] == "main"])
    assert "Totensonntag" not in svg and "Christnacht" not in svg and "Andreas" not in svg
    assert "German Order" in svg and "Predigtreihe III" in svg
    assert "Three-Year Lectionary" not in svg
    # season band: Epiphany time white (gold band), not the LSB green
    from liturgical_calendar.wheel import GERMAN_SEASON_BAND, GOLD
    assert GERMAN_SEASON_BAND["Epiphany"] == GOLD and GERMAN_SEASON_BAND["Pre-Lent"] == COLOR_HEX["Green"]
    assert re.search(r'fill="' + GOLD + r'" stroke="#f6f1e7" stroke-width="1.4"/><text[^>]*><textPath[^>]*>EPIPHANY', svg)
    with_minor = client.get(f"/wheel.svg?year=2026&lectionary={lect}&minor=1&dates=none").data.decode()
    assert _wedges(with_minor).get("Apostel Andreas") == COLOR_HEX["Red"]


def _cell_fill(svg: str, title_part: str) -> str:
    m = re.search(r"<title>([^<]*" + re.escape(title_part) + r"[^<]*)</title><path d=\"[^\"]*\" fill=\"(#[0-9a-f]{6})\"", svg)
    assert m, title_part
    return m.group(2)


@pytest.mark.parametrize("lect", GERMAN)
def test_weeks_wheel(client, lect):
    svg = client.get(f"/wheel.svg?year=2026&lectionary={lect}&minor=0&style=weeks").data.decode()
    cases = {
        "Sunday 29 November 2026 — 1. Sonntag im Advent": "Purple",
        "Friday 25 December 2026 — Christfest I": "White",
        "Sunday 31 January 2027 — Letzter Sonntag nach Epiphanias": "White",
        "Sunday 7 February 2027 — Sonntag vor der Passionszeit – Estomihi": "Green",
        "Tuesday 9 February 2027": "Green",
        "Wednesday 10 February 2027 — Aschermittwoch": "Purple",
        "Thursday 11 February 2027": "Purple",           # Passiontide from Aschermittwoch
        "Sunday 16 May 2027 — Tag der Ausgießung des Heiligen Geistes – Pfingstsonntag": "Red",
        "Sunday 30 May 2027 — 1. Sonntag nach Trinitatis": "Green",
        "Wednesday 17 November 2027 — Buß- und Bettag": "Purple",
        "Sunday 21 November 2027 — Letzter Sonntag des Kirchenjahres – Ewigkeitssonntag": "White",
    }
    for title, color in cases.items():
        assert _cell_fill(svg, title) == COLOR_HEX[color], title
    assert "END OF THE CHURCH YEAR" in svg and "SEASON AFTER TRINITY" in svg
    assert "German Order" in svg and "Predigtreihe III" in svg
    assert f"/day/2026-11-29?lectionary={lect}" in svg
    assert "Woche nach" not in svg and "Week of" not in svg
    assert "Andreas" not in svg
    with_minor = client.get(f"/wheel.svg?year=2026&lectionary={lect}&minor=1&style=weeks").data.decode()
    assert "Monday 30 November 2026 — Tag des Apostels Andreas" in with_minor
    # LSB commemorations stay off for the German orders
    with_comm = client.get(f"/wheel.svg?year=2026&lectionary={lect}&style=weeks&commemorations=1").data.decode()
    assert "Commemoration:" not in with_comm


def test_wheel_pages_render(client):
    for lect in GERMAN:
        for style in ("seasons", "weeks"):
            assert client.get(f"/wheel?year=2026&lectionary={lect}&style={style}").status_code == 200


# --- 5. propers ------------------------------------------------------------------------

@pytest.mark.parametrize("lect", GERMAN)
def test_propers_table(client, lect):
    html = client.get(f"/propers?year=2026&lectionary={lect}").data.decode()
    assert html.count("german-propers-row") == len(german_year(2026).placements)
    assert "Predigtreihe <strong>III</strong>" in html
    assert "introit-name-block" not in html and "collect-text-block" not in html
    assert "Sach 9,9b" in html and "Sach 9,9–10" in html
    assert ("EG 4: Nun komm, der Heiden Heiland" in html) == (lect == "ogtl")
    r = client.get(f"/propers/pdf?year=2026&lectionary={lect}")
    assert r.status_code == 200 and f"German_Propers_2026-2027_{lect}.pdf" in r.headers["Content-Disposition"]
    t = pdf_text(r.data)
    assert "1. Sonntag im Advent" in t and "Ewigkeitssonntag" in t and "Wochenspruch" in t


def test_propers_lsb_unchanged(client):
    html = client.get("/propers?year=2026").data.decode()
    assert "Introit" in html and "german-propers-row" not in html
    assert client.get("/propers/pdf?year=2026").headers["Content-Disposition"].endswith(
        "One_Year_Propers_2026-2027.pdf")


# --- 6. home page ----------------------------------------------------------------------

def test_home_toggles_offer_all_four(client):
    html = client.get("/").data.decode()
    for lect, el in (("three_year", "toggle-3yr"), ("one_year", "toggle-1yr"),
                     ("ogtl", "toggle-ogtl"), ("selk", "toggle-selk")):
        assert f'id="{el}"' in html and f"setLectionary('{lect}')" in html
    for lect in GERMAN:
        assert html.count(f'<option value="{lect}">') >= 6     # every lectionary selector
    assert 'id="ical-minor"' in html


def test_short_names():
    """Short German names: the calendar abbreviations, never longer than 36 characters, none cut with an ellipsis."""
    from liturgical_calendar.data.ogtl import OGTL_DAYS
    from liturgical_calendar.german_names import short_name
    names = [v["name"] for v in OGTL_DAYS.values()] + [v["selk_name"] for v in OGTL_DAYS.values() if v["selk_name"]]
    assert max(len(short_name(n)) for n in names) <= 36
    want = {
        "1. Sonntag im Advent": "1. Advent",
        "2. Sonntag nach dem Christfest": "2. So. n. d. Christfest",
        "Fest der Erscheinung des Herrn – Epiphanias": "Epiphanias",
        "Letzter Sonntag nach Epiphanias": "Letzter So. n. Epiphanias",
        "4. Sonntag vor der Passionszeit": "4. So. v. d. Passionszeit",
        "Sonntag vor der Passionszeit – Estomihi": "Estomihi",
        "4. Sonntag der Passionszeit – Lätare": "Lätare",
        "Tag der Einsetzung des Heiligen Abendmahls – Gründonnerstag": "Gründonnerstag",
        "Tag der Ausgießung des Heiligen Geistes – Pfingstsonntag": "Pfingstsonntag",
        "17. Sonntag nach Trinitatis": "17. So. n. Trinitatis",
        "10. Sonntag nach Trinitatis: Israelsonntag „Gedenktag der Zerstörung Jerusalems“": "Israelsonntag: Zerstörung Jerusalems",
        "Drittletzter Sonntag des Kirchenjahres": "Drittletzter So. d. Kirchenjahres",
        "Letzter Sonntag des Kirchenjahres – Ewigkeitssonntag": "Ewigkeitssonntag",
        "Tag der Geburt Johannes des Täufers (Johannis)": "Johannis",
        "Gedenktag der Reformation (Reformationsfest)": "Reformationsfest",
        "Martinstag (Bischof Martin von Tours)": "Martinstag",
        "Tag des Apostels Jakobus des Älteren": "Apostel Jakobus d. Ä.",
        "Tag des Apostels und Evangelisten Matthäus": "Apostel und Evangelist Matthäus",
        "Tag der unschuldigen Kinder": "Unschuldige Kinder",
        "Buß- und Bettag": "Buß- und Bettag",
        "Gedenktag der Entschlafenen": "Gedenktag der Entschlafenen",
    }
    for full, short in want.items():
        assert short_name(full) == short, full


def test_wheel_uses_short_names_and_never_cuts_them(client):
    svg = client.get("/wheel.svg?lectionary=ogtl&year=2026&minor=1").get_data(as_text=True)
    assert "Pfingstsonntag" in svg and "Gründonnerstag" in svg and "17. So. n. Trinitatis" in svg
    assert "…" not in svg
    lsb = client.get("/wheel.svg?lectionary=three_year&year=2026").get_data(as_text=True)
    assert "So. n." not in lsb
