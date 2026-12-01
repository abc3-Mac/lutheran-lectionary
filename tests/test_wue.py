"""German order as Württemberg enacted it (lectionary "wue"): Amtsblatt der Evangelischen Landeskirche
in Württemberg 68 (2019) Nr. 20. Generated data (tools/gen_wue.py), the W series, titles, colours,
hymns, the further days and Württemberg's precedence rules, in every output. The ogtl / selk / LSB
outputs are covered, unchanged, by the existing tests."""

import calendar
import json
import os
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pytest

from app import app
from liturgical_calendar.data.ogtl import OGTL_DAYS
from liturgical_calendar.data.wue import W_CORRECTIONS, WUE_DAYS
from liturgical_calendar.german import (GERMAN_LECTIONARIES, LECTIONARY_LABELS, WUE_SOURCE, WUE_SOURCE_URL,
                                        GermanYear, _days, german_year)
from liturgical_calendar.german_refs import BOOKS, alternatives, to_english
from test_ogtl_exports import pdf_text, _events, _ev

SRC = os.path.join(ROOT, "sources/german/wuerttemberg-2019.json")


@pytest.fixture(scope="module")
def client():
    return app.test_client()


@pytest.fixture(scope="module")
def source():
    # The extracted Amtsblatt record carries Bible verse text and is kept out of the public repository;
    # the tests that read it are skipped there.
    if not os.path.exists(SRC):
        pytest.skip("private source sources/german/wuerttemberg-2019.json not present")
    return json.load(open(SRC, encoding="utf-8"))


def api(client, d, lect="wue"):
    r = client.get(f"/api/day/{d}?lectionary={lect}")
    assert r.status_code == 200, (d, lect)
    return r.get_json()


# --- the generated data ------------------------------------------------------------------

def test_lectionary_registered():
    assert "wue" in GERMAN_LECTIONARIES
    assert LECTIONARY_LABELS["wue"] == "German Order — Württemberg"


def test_generated_table_matches_generator():
    """The data module is exactly what tools/gen_wue.py builds from the JSON (no hand edits)."""
    if not os.path.exists(SRC):
        pytest.skip("private source sources/german/wuerttemberg-2019.json not present")
    import gen_wue
    table, corrections, _ = gen_wue.build()
    assert table == WUE_DAYS
    assert [{"day": k, "printed": p, "corrected": c, "page": pg} for k, p, c, pg in corrections] == W_CORRECTIONS


def test_all_76_w_texts_present(source):
    printed = [d for d in source["days"] if d.get("w")]
    assert len(printed) == 76
    with_w = {k: v for k, v in WUE_DAYS.items() if v["w"]}
    assert len(with_w) == 76
    assert sorted(v["w"] for v in with_w.values()) == sorted(d["w"] for d in printed)


@pytest.mark.parametrize("key", sorted(k for k, v in WUE_DAYS.items() if v["w"]))
def test_w_text_maps_to_a_german_reference(key):
    ref = WUE_DAYS[key]["w_ref"]
    assert ref
    for part in alternatives(ref):
        assert to_english(part), (key, part)
        book = part.split(" ")[0] if not part[0].isdigit() else " ".join(part.split(" ")[:2])
        assert book in BOOKS, (key, part)
        assert "-" not in part and "+" not in part, part      # site notation: "–", "."


def test_w_site_form_examples():
    assert WUE_DAYS["1-advent"]["w_ref"] == "Hebr 10,19–25"
    assert WUE_DAYS["7-sonntag-nach-trinitatis"]["w_ref"] == "1. Kor 10,16.17"           # printed 16+17
    assert WUE_DAYS["christfest-ii"]["w_ref"] == "Offb 7,9–12(13–17)"                      # printed .(13-17)
    assert WUE_DAYS["ewigkeitssonntag"]["w_ref"] == "Ps 111"


def test_corrections_table():
    assert W_CORRECTIONS == [{"day": "21-sonntag-nach-trinitatis",
                              "printed": "1. Korinther 12,12-14.(15-25.)26-17",
                              "corrected": "1. Korinther 12,12-14.(15-25.)26-27", "page": 468}]
    e = WUE_DAYS["21-sonntag-nach-trinitatis"]
    assert e["w"] == "1. Korinther 12,12-14.(15-25.)26-17"                 # the printed form is kept
    assert e["w_ref"] == "1. Kor 12,12–14(15–25)26–27"
    assert sum(1 for v in WUE_DAYS.values() if v["w_corrected"]) == 1


def test_every_ogtl_day_mapped_and_five_new_days():
    assert set(OGTL_DAYS) <= set(WUE_DAYS)
    new = {k for k, v in WUE_DAYS.items() if v["wue_only"]}
    assert new == {"karfreitag-andacht-zur-todesstunde-jesu", "konfirmation", "valentinstag",
                   "tag-der-arbeit-bitttag-um-gesegnete-arbeit", "tag-der-deutschen-einheit"}


@pytest.mark.parametrize("key", sorted(OGTL_DAYS))
def test_ogtl_material_kept(key):
    """Readings, psalm, Hallelujavers, Wochenspruch and I-VI stay OGTL's."""
    w, o = _days("wue")[key], OGTL_DAYS[key]
    for f in ("readings", "psalm", "halleluja", "wochenspruch", "reihen", "season", "festzeit", "fixed", "name"):
        assert w[f] == o[f], (key, f)


def test_source_diffs_recorded_not_used(client):
    d = WUE_DAYS["2-advent"]["wue_source_diffs"]
    assert d["VI"] == {"wue": "Johannes 3,7-13", "ogtl": "Offb 3,7–13"}
    assert d["wochenspruch"] == {"wue": "Lukas 21,28", "ogtl": "Lk 21,28b"}
    assert _days("wue")["2-advent"]["reihen"]["VI"] == "Offb 3,7–13"
    assert WUE_DAYS["tag-des-apostels-matthias"]["wue_source_diffs"]["IV"]["wue"] == "1. Samuel 3,1-18"
    assert "wue_source_diffs" not in api(client, "2026-12-06")              # not displayed


COLOURS = {"karfreitag": "Black", "vesper-am-karfreitag": "Black", "karsamstag": "Black",
           "karfreitag-andacht-zur-todesstunde-jesu": "Black", "tag-der-unschuldigen-kinder": "White",
           "gedenktag-der-heiligen": "Red", "martinstag": "Red", "nikolaustag": "Red"}


@pytest.mark.parametrize("key,colour", sorted(COLOURS.items()))
def test_wuerttemberg_colours(key, colour):
    assert _days("wue")[key]["color"] == colour
    if key in OGTL_DAYS:
        assert OGTL_DAYS[key]["color"] != colour


def test_only_seven_colour_differences():
    diff = [k for k in OGTL_DAYS if _days("wue")[k]["color"] != OGTL_DAYS[k]["color"]]
    assert sorted(diff) == sorted(k for k in COLOURS if k in OGTL_DAYS)
    assert len(diff) == 7


@pytest.mark.parametrize("key,title", [
    ("1-advent", "Der kommende Herr"), ("christvesper", "Das Licht der Welt"),
    ("karfreitag", "Gekreuzigt und gestorben"), ("karfreitag-andacht-zur-todesstunde-jesu", "Gestorben"),
    ("trinitatis", "Der dreieinige Gott"), ("erntedank", "Segen und Dank"),
    ("reformationsfest", "Gnade und Glaube"), ("ewigkeitssonntag", "Die ewige Stadt"),
    ("konfirmation", "Der Weg zum Leben"),
])
def test_titles(key, title):
    assert WUE_DAYS[key]["title"] == title


def test_hymns_and_psalm_as_printed():
    e = _days("wue")["1-advent"]
    assert e["wochenlied"] == ["EG 4: Nun komm, der Heiden Heiland", "EG 11: Wie soll ich dich empfangen"]
    assert e["wue_wochenpsalm"] == ["EG 712: Psalm 24"]
    k = _days("wue")["karsamstag"]
    assert k["wue_wochenpsalm"] == ["Wwdl+ 88: Psalm 88", "Wwdl+ 922: Jona 2"]      # printed "oder"
    assert any(h.startswith("Wwdl+ ") for v in WUE_DAYS.values() for h in v["wochenlied"])


# --- calendar ------------------------------------------------------------------------------

def _at(ay, d, lect="wue"):
    return german_year(ay, lect).at(d)


def test_new_days_placed():
    assert ("valentinstag", "lesser") in _at(2026, date(2027, 2, 14))
    assert ("tag-der-arbeit-bitttag-um-gesegnete-arbeit", "lesser") in _at(2026, date(2027, 5, 1))
    gf = _at(2026, date(2027, 3, 26))
    assert gf == [("karfreitag", "main"), ("karfreitag-andacht-zur-todesstunde-jesu", "service"),
                  ("vesper-am-karfreitag", "service")]
    assert not any(k == "konfirmation" for _, k, _ in german_year(2026, "wue").placements)
    # nothing of this in the OGTL calendar
    assert not any(k in WUE_DAYS and WUE_DAYS[k]["wue_only"] for _, k, _ in german_year(2026, "ogtl").placements)


def test_erntedank_2027_and_3_oktober(client):
    d = date(2027, 10, 3)
    assert d.isoweekday() == 7
    assert _at(2026, d) == [("erntedank", "main"), ("19-sonntag-nach-trinitatis", "alternative"),
                            ("tag-der-deutschen-einheit", "lesser")]
    j = api(client, d)
    assert j["slot"] == "erntedank" and j["title"] == "Segen und Dank"
    assert [a["name"] for a in j["alternatives"]] == ["19. Sonntag nach Trinitatis"]
    assert j["minor_feast"]["name"] == "Tag der deutschen Einheit"
    assert any("Ortstradition" in n for n in j["wue_notes"])            # local option, verbatim


def test_kirchweih_2027(client):
    d = date(2027, 10, 17)                                              # 3rd Sunday in October
    assert _at(2026, d) == [("kirchweih", "main"), ("21-sonntag-nach-trinitatis", "alternative")]
    j = api(client, d)
    assert j["name"] == "Kirchweih" and j["season"] == "Trinity" and j["color"] == "Red"
    assert any("örtliche Tradition" in n for n in j["wue_notes"])
    # the week follows the regular Sunday
    assert api(client, date(2027, 10, 19))["name"] == "Woche nach 21. Sonntag nach Trinitatis"
    # OGTL places no Kirchweih
    assert _at(2026, d, "ogtl") == [("21-sonntag-nach-trinitatis", "main")]


def test_reformation_2027_on_a_sunday(client):
    d = date(2027, 10, 31)
    assert _at(2026, d) == [("reformationsfest", "main"), ("23-sonntag-nach-trinitatis", "alternative")]
    assert api(client, date(2027, 11, 2))["name"] == "Woche nach 23. Sonntag nach Trinitatis"


def test_reformation_on_a_weekday_and_following_sunday():
    assert ("reformationsfest", "main") in _at(2027, date(2028, 10, 31))          # Tuesday
    assert _at(2027, date(2028, 11, 5)) == [("21-sonntag-nach-trinitatis", "main"),
                                            ("reformationsfest", "alternative")]
    assert ("reformationsfest", "lesser") in _at(2027, date(2028, 10, 31), "ogtl")


def test_lesser_day_on_sunday_yields():
    assert _at(2026, date(2027, 2, 14))[0] == ("invokavit", "main")            # Valentinstag 2027


@pytest.mark.parametrize("ay", range(1990, 2100))
def test_dropout_thresholds_of_the_amtsblatt(ay):
    """The Sundays the Amtsblatt says drop out by the date of Easter (pp. 452-454, 468-469)."""
    gy = GermanYear(ay, "wue")
    present = {k for _, k, r in gy.placements if r in ("main", "alternative")}
    e = gy.easter
    leap = calendar.isleap(e.year)
    expect = {
        "5-sonntag-vor-der-passionszeit": e >= date(e.year, 4, 20 if leap else 21),
        "4-sonntag-vor-der-passionszeit": e >= date(e.year, 4, 13 if leap else 14),
        "septuagesimae": not e < date(e.year, 4, 6 if leap else 7),
        "sexagesimae": not e < date(e.year, 3, 30 if leap else 31),
        "20-sonntag-nach-trinitatis": not e > date(e.year, 4, 23),
        "21-sonntag-nach-trinitatis": not e > date(e.year, 4, 16),
        "22-sonntag-nach-trinitatis": not e > date(e.year, 4, 9),
        "23-sonntag-nach-trinitatis": e < date(e.year, 4, 3),
        "24-sonntag-nach-trinitatis": e < date(e.year, 3, 27),
        "3-sonntag-nach-epiphanias": date(ay + 1, 1, 6).isoweekday() != 7,
    }
    for k, v in expect.items():
        assert (k in present) == v, (ay, e, k)


# --- outputs ---------------------------------------------------------------------------

def test_api_day(client):
    j = api(client, "2026-11-29")
    assert j["lectionary"] == "wue" and j["name"] == "1. Sonntag im Advent"
    assert j["title"] == "Der kommende Herr"
    assert j["wue_reihe"] == "Hebr 10,19–25" and j["wue_reihe_printed"] == "Hebräer 10,19-25"
    assert j["reihe"] == "III" and j["predigttext"] == OGTL_DAYS["1-advent"]["reihen"]["III"]
    assert j["wochenspruch"] == "Sach 9,9b"                               # OGTL's
    assert j["wochenlied"][0] == "EG 4: Nun komm, der Heiden Heiland"
    assert WUE_SOURCE in j["source"]
    o = api(client, "2026-11-29", "ogtl")
    for k in ("title", "wue_reihe", "wue_wochenpsalm", "wue_notes"):
        assert k not in o
    gf = api(client, "2027-03-26")
    assert gf["color"] == "Black" and gf["title"] == "Gekreuzigt und gestorben"
    assert [(s["name"], s.get("wue_reihe")) for s in gf["other_services"]] == [
        ("Karfreitag (Andacht zur Todesstunde Jesu)", "Mt 27,31–56"), ("Vesper am Karfreitag", "Mt 27,57–66")]
    assert api(client, "2027-11-07")["wue_reihe"] is not None
    c = api(client, "2027-11-07")
    assert c["slot"] == "drittletzter-sonntag-des-kirchenjahres"


def test_api_calendar_and_today(client):
    j = client.get("/api/calendar/2026?lectionary=wue").get_json()
    assert j["lectionary"] == "wue"
    names = {(e["date"], e["name"]) for e in j["events"]}
    assert ("2027-02-14", "Valentinstag") in names
    assert ("2027-10-17", "Kirchweih") in names
    t = client.get("/api/today?date=2027-10-17&lectionary=wue").get_json()
    assert t["name"] == "Kirchweih"


def test_day_page(client):
    h = client.get("/day/2026-11-29?lectionary=wue").data.decode()
    assert "Der kommende Herr" in h
    assert "Württembergische Reihe (W)" in h and "Hebr 10,19–25" in h
    assert "Hebrews 10:19-25" in h                                          # clickable, English API ref
    assert "EG 712: Psalm 24" in h
    assert WUE_SOURCE in h and WUE_SOURCE_URL in h
    h = client.get("/day/2027-11-14?lectionary=wue").data.decode()
    assert "Drittetzten" in h                                               # rubric verbatim (printed slip)
    h = client.get("/day/2026-11-29?lectionary=ogtl").data.decode()
    assert "Württembergische Reihe" not in h and "Der kommende Herr" not in h


def test_lectionary_picker_and_settings(client):
    for url in ("/", "/settings", "/calendar?lectionary=wue", "/propers?lectionary=wue", "/wheel?lectionary=wue",
                "/search?lectionary=wue", "/lookup?lectionary=wue"):
        h = client.get(url).data.decode()
        assert "German Order — Württemberg" in h, url


def test_propers_table(client):
    h = client.get("/propers?year=2026&lectionary=wue").data.decode()
    assert "<th>Württembergische Reihe (W)</th>" in h
    assert "Hebr 10,19–25" in h and "Konfirmation" in h and "No fixed date" in h
    assert "Konfirmation" not in client.get("/propers?year=2026&lectionary=ogtl").data.decode()
    t = pdf_text(client.get("/propers/pdf?year=2026&lectionary=wue").data)
    assert "Württembergische Reihe (W)" in t and "Hebr 10,19–25" in t and "Konfirmation" in t


def test_day_pdfs(client):
    for style in ("", "&style=document"):
        r = client.get(f"/day/2026-11-29/pdf?lectionary=wue{style}")
        assert r.status_code == 200 and r.data.startswith(b"%PDF")
        t = pdf_text(r.data)
        assert "Der kommende Herr" in t and "Hebr 10,19–25" in t and "EG 712: Psalm 24" in t, style
        t = pdf_text(client.get(f"/day/2027-03-26/pdf?lectionary=wue{style}").data)
        assert "Andacht zur Todesstunde Jesu" in t and "Mt 27,31–56" in t


def test_year_pdf(client):
    r = client.get("/pdf?year=2026&lectionary=wue")
    assert r.status_code == 200
    t = pdf_text(r.data)
    assert "German Order — Württemberg" in t and "W Hebr 10,19–25" in t


def test_ical(client):
    evs = _events(client.get("/export/ical?year=2026&lectionary=wue").data)
    adv = _ev(evs, date(2026, 11, 29), "1. Sonntag im Advent")
    desc = str(adv["DESCRIPTION"])
    assert desc.startswith("Der kommende Herr")
    assert "Württembergische Reihe (W): Hebr 10,19–25" in desc
    assert "Wochenpsalm: EG 712: Psalm 24" in desc
    _ev(evs, date(2027, 3, 26), "Andacht zur Todesstunde")
    _ev(evs, date(2027, 2, 14), "Valentinstag")
    ern = _ev(evs, date(2027, 10, 3), "Erntedankfest")
    assert "Also appointed: 19. Sonntag nach Trinitatis" in str(ern["DESCRIPTION"])
    no_minor = _events(client.get("/export/ical?year=2026&lectionary=wue&minor=0").data)
    assert not [e for e in no_minor.get(date(2027, 2, 14), []) if "Valentinstag" in str(e["SUMMARY"])]


def test_wheels(client):
    for style in ("", "&style=weeks"):
        svg = client.get(f"/wheel.svg?year=2026&lectionary=wue{style}").data.decode()
        assert "German Order (OGTL, EKD 2018) — Württemberg — Predigtreihe III" in svg
        assert "Der kommende Herr" not in svg                                # titles not on the wheel


def test_search(client):
    h = client.get("/search?q=Hebr+10,19&year=2026&lectionary=wue").data.decode()
    assert "1. Sonntag im Advent" in h
    h = client.get("/search?q=Hebr+10,19&year=2026&lectionary=ogtl").data.decode()
    assert "1. Sonntag im Advent" not in h
