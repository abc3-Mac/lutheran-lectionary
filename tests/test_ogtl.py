"""German lectionary (OGTL 2018 and its SELK reception): calendar rules against the dated pages
of kirchenjahr-evangelisch.de, the generated table, the SELK rulings, the sermon-series cycle and
the German -> English reference parser."""

import json
import os
import sys
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pytest

from liturgical_calendar.calculator import LiturgicalCalendar, advent1_for_year
from liturgical_calendar.data.ogtl import OGTL_DAYS, SELK_RULINGS
from liturgical_calendar.german import (GermanYear, LESSER, MAIN, german_year, parse_german_readings,
                                        reihe_for)
from liturgical_calendar.german_refs import alternatives, is_reference, to_english

DATES = json.load(open(os.path.join(ROOT, "sources/german/kirchenjahr-dates.json"), encoding="utf-8"))
SITE = json.load(open(os.path.join(ROOT, "sources/german/kirchenjahr-evangelisch.json"), encoding="utf-8"))
# The parsed SELK paper is kept out of the public repository; the tests that read it are skipped there.
_PAPER_PATH = os.path.join(ROOT, "sources/german/selk-2018-203.json")
PAPER = json.load(open(_PAPER_PATH, encoding="utf-8")) if os.path.exists(_PAPER_PATH) else None
needs_paper = pytest.mark.skipif(PAPER is None, reason="private source sources/german/selk-2018-203.json not present")


def church_year(d: date) -> int:
    return d.year if d >= advent1_for_year(d.year) else d.year - 1


def goldens():
    """(slug, date, reihe, predigttext) for every dated page that is really that year's page
    (a year the site does not have redirects to the current one and is skipped)."""
    out = []
    for slug, years in DATES.items():
        for y, e in years.items():
            if e.get("status") != 200 or "date" not in e or e.get("final", e["url"]) != e["url"]:
                continue
            out.append((slug, date.fromisoformat(e["date"]), e.get("reihe"), e.get("predigttext")))
    return out


GOLDENS = goldens()


def test_goldens_cover_four_church_years():
    years = {church_year(d) for _, d, _, _ in GOLDENS}
    assert {2026, 2027, 2028} <= years
    assert len(GOLDENS) >= 300


@pytest.mark.parametrize("slug,d,reihe,text", GOLDENS, ids=[f"{s}@{d}" for s, d, _, _ in GOLDENS])
def test_golden_date(slug, d, reihe, text):
    """Every dated page of the site lands on the same date in our calendar."""
    gy = german_year(church_year(d))
    assert slug in OGTL_DAYS, slug
    assert slug in [k for k, _ in gy.at(d)], (slug, d, gy.at(d))


def test_goldens_main_slot_consistent():
    """On every golden date the day we lead with is one of the site's days for that date."""
    by_date, by_civil = {}, {}
    for slug, d, _, _ in GOLDENS:
        by_date.setdefault(d, set()).add(slug)
        by_civil.setdefault((slug, d.year), set()).add(d)
    for d, slugs in by_date.items():
        main = german_year(church_year(d)).main_slot(d)
        if main is not None and d.isoweekday() == 7 and main not in slugs:
            # The site has one page per day and civil year: 1. So. n. Christfest on 2 Jan 2028
            # leaves no page for 31 Dec 2028. Anything else is a real disagreement.
            other = by_civil.get((main, d.year), set())
            assert other and d not in other, (d, main, slugs)


def test_golden_dates_unique_per_civil_year():
    """No golden day falls on a second date of ours in the same civil year (e.g. Thomas)."""
    for slug, d, _, _ in GOLDENS:
        gy = german_year(church_year(d))
        ours = [x for x, k, r in gy.placements if k == slug and x.year == d.year]
        if slug == "tag-des-apostels-thomas":
            assert d in ours and len(ours) <= 2   # 3 July or 21 December (paper 203)
        else:
            assert ours == [d], (slug, d, ours)


@pytest.mark.parametrize("slug,d,reihe,text", [g for g in GOLDENS if g[2]],
                         ids=[f"{s}@{d}" for s, d, r, _ in GOLDENS if r])
def test_golden_reihe_and_predigttext(slug, d, reihe, text):
    ay = church_year(d)
    assert reihe_for(ay) == reihe
    assert OGTL_DAYS[slug]["reihen"][reihe] == text


def test_series_cycle():
    assert reihe_for(2018) == "I"
    assert reihe_for(2026) == "III"
    assert [reihe_for(y) for y in range(2018, 2030)] == ["I", "II", "III", "IV", "V", "VI"] * 2
    assert reihe_for(2017) == "VI"


# --- every slot resolves -----------------------------------------------------------------

@pytest.mark.parametrize("ay", range(2018, 2061))
def test_every_sunday_has_a_main_day(ay):
    gy = GermanYear(ay)
    d = gy.advent_1
    while d < gy.next_advent_1:
        if d.isoweekday() == 7:
            assert gy.main_slot(d) in OGTL_DAYS, d
        d += timedelta(7)
    for _, key, _ in gy.placements:
        assert key in OGTL_DAYS


def test_all_church_years_build():
    """The rules raise on a year shape they do not cover; none does from 1583 to 2299."""
    for ay in range(1583, 2300):
        GermanYear(ay)


@pytest.mark.parametrize("ay", range(2018, 2061))
def test_weekdays_resolve(ay):
    cal = LiturgicalCalendar(ay)
    d = cal.advent_1
    while d < cal.next_advent_1:
        for lect in ("ogtl", "selk"):
            info = cal.lookup(d, lect)
            assert info is not None and info["slot"] in OGTL_DAYS, (d, lect)
        d += timedelta(1)


def test_all_events_and_date_to_slot():
    cal = LiturgicalCalendar(2026)
    evs = cal.all_events(lectionary="ogtl")
    assert [e["date"] for e in evs] == sorted(e["date"] for e in evs)
    assert len(cal.all_events(include_minor=False, lectionary="ogtl")) < len(evs)
    assert cal.date_to_slot(date(2026, 12, 6), "ogtl") == "2-advent"
    assert cal.date_to_slot(date(2026, 12, 8), "ogtl") is None
    assert cal.file_label(date(2026, 12, 6), "ogtl") == "2026-12-06 2. Sonntag im Advent"


# --- table ----------------------------------------------------------------------------

@needs_paper
def test_table_sizes():
    assert len(OGTL_DAYS) == 108 == len(PAPER)
    single = [k for k, v in OGTL_DAYS.items() if v["single_source"]]
    assert all(v["site_slug"] for k, v in OGTL_DAYS.items() if not v["single_source"])
    assert len([k for k, v in OGTL_DAYS.items() if k in SITE]) == 108 - len(single)
    assert len(single) <= 28
    for v in OGTL_DAYS.values():
        assert v["readings"]["go"], v["name"]


def test_lesser_feasts_flagged_single_source_when_not_on_site():
    for k, v in OGTL_DAYS.items():
        assert v["single_source"] == (k not in SITE)


@needs_paper
def test_selk_rulings_accounted_for():
    """44 SELK cells: references replace the reading, instructions stay notes; one day-level note."""
    cells = [(d["name"], k, r["selk"]) for d in PAPER for k, r in d["rows"].items() if r["selk"]]
    assert len(cells) == 44
    rep = [c for c in cells if is_reference(c[2])]
    notes = [c for c in cells if not is_reference(c[2])]
    assert len(rep) == SELK_RULINGS["replacement"] == 41
    assert len(notes) == SELK_RULINGS["note"] == 3
    assert {c[2] for c in notes} == {"Zusätzlich die bisherigen Weissagungen aufnehmen",
                                     "zusätzlich: Lk 2,1-20",
                                     "Zusätzlich auch die weiteren Texte (s. ELKG) aufnehmen"}
    assert SELK_RULINGS["day_note"] == 1
    n = sum(len(v["selk"]) for v in OGTL_DAYS.values())
    assert n == 44


def test_selk_applies_replacements_only():
    cal = LiturgicalCalendar(2026)
    a1 = cal.lookup(date(2026, 11, 29), "selk")
    assert a1["readings"]["ep"] == "Röm 13,8-12(13-14)"
    assert cal.lookup(date(2026, 11, 29), "ogtl")["readings"]["ep"] == "Röm 13,8–12"
    xmas = cal.lookup(date(2026, 12, 25), "selk")
    assert xmas["readings"]["go"] == OGTL_DAYS["christfest-i"]["readings"]["go"]
    note = [r for r in xmas["selk_rulings"] if r["reading"] == "go"][0]
    assert not note["replacement"] and note["text"] == "zusätzlich: Lk 2,1-20"
    ostern = cal.lookup(date(2027, 3, 28), "selk")
    assert ostern["readings"]["ot"] == "Hes 37,1-14 oder 1. Sam 2,1-8a"
    assert [p["ref"] for p in parse_german_readings(ostern["readings"]) if p["label"] == "First Reading"] == ["Hes 37,1-14"]


def test_selk_day_note_and_no_wochenlied():
    cal = LiturgicalCalendar(2026)
    last = cal.lookup(date(2027, 11, 21), "selk")
    assert last["name"].endswith("Ewigkeitssonntag")
    alt = last["alternatives"][0]
    assert alt["name"] == "Gedenktag der Entschlafenen"
    assert alt["selk_note"]["text"].startswith("Nicht")
    assert alt["readings"]["ot"] == "Dan 12,1b-3"
    assert last["wochenlied"] is None and alt["wochenlied"] is None
    assert cal.lookup(date(2027, 11, 21), "ogtl")["alternatives"][0]["name"].endswith("Totensonntag")
    assert cal.lookup(date(2027, 11, 21), "ogtl")["wochenlied"]


def test_spot_checks():
    v = OGTL_DAYS["2-advent"]["readings"]
    assert (v["ot"], v["ep"], v["go"]) == ("Jes 63,15–64,3", "Jak 5,7–8(9–11)", "Lk 21,25–33")
    assert OGTL_DAYS["1-advent"]["selk"]["ep"]["text"] == "Röm 13,8-12(13-14)"
    assert OGTL_DAYS["1-advent"]["wochenspruch"] == "Sach 9,9b"
    assert OGTL_DAYS["1-advent"]["wochenlied"][0].startswith("EG 4")
    assert OGTL_DAYS["2-sonntag-nach-epiphanias"]["readings"]["ot"] == "2. Mose 33,18–23"   # site over paper typo
    assert OGTL_DAYS["2-sonntag-nach-epiphanias"]["source_diffs"]["ot"]["paper"] == "2. Mose 33.18-23"
    assert sum(bool(v["source_diffs"]) for v in OGTL_DAYS.values() if not v["single_source"]) >= 5


def test_api_fields():
    from app import app
    c = app.test_client()
    j = c.get("/api/day/2026-12-06?lectionary=ogtl").get_json()
    assert j["name"] == "2. Sonntag im Advent"
    assert j["wochenspruch"] == "Lk 21,28b" and j["reihe"] == "III"
    assert j["predigttext"] == OGTL_DAYS["2-advent"]["reihen"]["III"]
    assert j["readings_parsed"][0]["api_ref"] == "Isaiah 63:15-64:3"
    assert "Isaiah" in j["readings_parsed"][0]["url"]
    j = c.get("/api/calendar/2026?lectionary=selk").get_json()
    assert j["lectionary"] == "selk" and any(e["slot"] == "christvesper" for e in j["events"])
    for lect in ("ogtl", "selk"):
        assert c.get(f"/day/2027-08-01?lectionary={lect}").status_code == 200
        assert c.get(f"/calendar?year=2026&lectionary={lect}").status_code == 200
    assert b'value="selk"' in c.get("/settings").data


# --- reference parser ------------------------------------------------------------------

def _all_refs():
    refs = set()
    for v in OGTL_DAYS.values():
        for x in list(v["readings"].values()) + [v["psalm"], v["wochenspruch"], v["halleluja"]] \
                + list(v["reihen"].values()):
            refs.update(alternatives(x or ""))
        for r in v["selk"].values():
            refs.update(r["alternatives"])
    return sorted(refs)


def test_every_reference_parses():
    refs = _all_refs()
    assert len(refs) > 700
    assert [r for r in refs if to_english(r) is None] == []


@pytest.mark.parametrize("de,en", [
    ("Jes 63,15–64,3", "Isaiah 63:15-64:3"),
    ("Jak 5,7–8(9–11)", "James 5:7-8 (9-11)"),
    ("1. Mose 4,1-16a", "Genesis 4:1-16a"),
    ("5. Mose 6,4-9", "Deuteronomy 6:4-9"),
    ("Röm 13,8-12(13-14)", "Romans 13:8-12 (13-14)"),
    ("Offb 21,1–7", "Revelation 21:1-7"),
    ("Hld 2,8–13", "Song of Songs 2:8-13"),
    ("Pred 3,1-14", "Ecclesiastes 3:1-14"),
    ("Apg 2,1–18", "Acts 2:1-18"),
    ("1. Tim 6,15b.16a.c", "1 Timothy 6:15b, 16a, 16c"),
    ("Joh 20,(19-20)24-29", "John 20:(19-20) 24-29"),
    ("2. Kor (11,18.23b–30); 12,1–10", "2 Corinthians (11:18, 23b-30); 12:1-10"),
    ("Sir 35,16–22a; Daniel 9,4-5.16-19", "Sirach 35:16-22a; Daniel 9:4-5, 16-19"),
    ("Ps 24", "Psalm 24"),
    ("1. Kor. 9,16-23", "1 Corinthians 9:16-23"),
    ("4. Mose 11,11f.14-17.24f(26-30)", "Numbers 11:11-12, 14-17, 24-25 (26-30)"),
])
def test_reference_parser(de, en):
    assert to_english(de) == en


def test_non_references():
    assert to_english("zusätzlich: Lk 2,1-20") is None
    assert not is_reference("Zusätzlich die bisherigen Weissagungen aufnehmen")
    assert is_reference("Dan 7,13-14 oder: 1. Kön 8,22-24.26-28")
    assert alternatives("Joh 14,1-6 oder Joh 20,(19-20)24-29") == ["Joh 14,1-6", "Joh 20,(19-20)24-29"]


def test_existing_lectionaries_untouched():
    """The LSB series never see German data."""
    cal = LiturgicalCalendar(2026)
    for lect in ("three_year", "one_year"):
        for e in cal.all_events(lectionary=lect):
            assert "wochenspruch" not in e and e["slot"] not in OGTL_DAYS


def test_redirected_years_are_not_celebrated():
    """A /<slug>/<year>/ page the site redirects to the current year means the day does not occur
    in that civil year (e.g. Septuagesimae 2029, 3. So. n. Epiphanias 2030). The suffix 2027 is the
    current church year's own page and is skipped."""
    checked = 0
    for slug, years in DATES.items():
        for y, e in years.items():
            if y in ("", "2027") or e.get("final", e["url"]) == e["url"] or slug not in OGTL_DAYS:
                continue
            yy = int(y)
            ours = [d for ay in (yy - 1, yy) for d, k, _ in german_year(ay).placements
                    if k == slug and d.year == yy]
            assert ours == [], (slug, y, ours)
            checked += 1
    assert checked >= 5


def test_stale_current_pages_are_not_celebrated_this_year():
    """When the unsuffixed (current-year) page still shows an earlier year's date, the day has no
    date in church year 2026/27: Septuagesimae, Sexagesimae, 4. So. v. d. Passionszeit."""
    stale = [s for s, v in DATES.items() if v.get("", {}).get("date")
             and church_year(date.fromisoformat(v[""]["date"])) < 2026]
    assert {"septuagesimae", "sexagesimae", "4-sonntag-vor-der-passionszeit"} <= set(stale)
    keys = {k for _, k, _ in german_year(2026).placements}
    assert not keys & set(stale)


def test_days_after_ash_wednesday_are_violet():
    """Thursday to Saturday after Aschermittwoch belong to the Passiontide, not to Estomihi."""
    from datetime import date
    from liturgical_calendar.calculator import LiturgicalCalendar
    cal = LiturgicalCalendar(2026)
    for lect in ("ogtl", "selk"):
        assert cal.lookup(date(2027, 2, 9), lect)["farbe"] == "Grün"      # Tuesday before
        for day in (10, 11, 12, 13):
            r = cal.lookup(date(2027, 2, day), lect)
            assert r["farbe"] == "Violett", (lect, day, r["name"])
        assert cal.lookup(date(2027, 2, 14), lect)["slot"] != "aschermittwoch"  # Invokavit


def test_reformationsfest_takes_a_sunday():
    """Owner's decision: on a Sunday 31 October the Reformationsfest leads (red), the Sunday is the alternative."""
    from datetime import date
    from liturgical_calendar.calculator import LiturgicalCalendar
    for lect in ("ogtl", "selk"):
        r = LiturgicalCalendar(2026).lookup(date(2027, 10, 31), lect)      # a Sunday
        assert r["slot"] == "reformationsfest" and r["farbe"] == "Rot"
        assert [a["name"] for a in r["alternatives"]] == ["23. Sonntag nach Trinitatis"]
        m = LiturgicalCalendar(2026).lookup(date(2027, 11, 2), lect)       # the week follows the Sunday
        assert m["slot"] == "23-sonntag-nach-trinitatis" and m["farbe"] == "Grün"
        w = LiturgicalCalendar(2025).lookup(date(2026, 10, 31), lect)      # a Saturday
        assert w["slot"] != "reformationsfest"


def test_no_selk_reasons_in_public_data(client=None):
    """Owner's decision: the SELK paper's stated reasons are not published — not in the data, API or pages."""
    from liturgical_calendar.data import ogtl as O
    import inspect
    src = inspect.getsource(O)
    assert "'reason'" not in src and "glattgeb" not in src and "Jungfrauengeburt" not in src
    cal = LiturgicalCalendar(2026)
    r = cal.lookup(date(2026, 11, 29), "selk")
    assert r["selk_rulings"] and all("reason" not in x for x in r["selk_rulings"])
