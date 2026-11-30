"""The German Passion harmony of the Kirchen-Gesangbuch (St. Louis, 1888): data, page, API, routing."""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pytest

from liturgical_calendar.data import passionsharmonie_1888 as PHG

SRC = os.path.join(ROOT, "sources/german/kirchen-gesangbuch-1888/passionsharmonie.txt")
HEADINGS = ["Erste Lection.", "Zweite Lection.", "Dritte Lection.", "Vierte Lection.", "Fünfte Lection."]


@pytest.fixture(scope="module")
def client():
    import app as A
    return A.app.test_client()


def _all_text():
    return " ".join(p for L in PHG.LECTIONEN for p in L["paragraphs"])


# --- data -------------------------------------------------------------------

def test_five_lectionen_in_order():
    assert [L["heading"] for L in PHG.LECTIONEN] == HEADINGS
    assert [L["n"] for L in PHG.LECTIONEN] == [1, 2, 3, 4, 5]
    assert [L["anchor"] for L in PHG.LECTIONEN] == [f"lection-{i}" for i in range(1, 6)]
    assert all(L["paragraphs"] for L in PHG.LECTIONEN)


def test_title():
    assert PHG.TITLE == ("Die Geschichte des Leidens und Sterbens unsers HErrn und Heilandes JEsu Christi, "
                         "in fünf Theile eingerichtet.")


def test_word_count_matches_source():
    words = len(_all_text().split())
    assert words == 5310 == PHG.WORD_COUNT
    with open(SRC, encoding="utf-8") as f:
        src_words = sum(len(l.split()) for l in f.read().splitlines() if l.strip() and not l.startswith("#"))
    assert words == src_words


def test_paragraphs_verbatim_from_source():
    with open(SRC, encoding="utf-8") as f:
        blocks = [b.strip("\n") for b in f.read().split("\n\n") if b.strip() and not b.startswith("#")]
    assert [p for L in PHG.LECTIONEN for p in L["paragraphs"]] == blocks


def test_first_and_last_sentences():
    first = PHG.LECTIONEN[0]["paragraphs"][0]
    last = PHG.LECTIONEN[-1]["paragraphs"][-1]
    assert first.startswith("Und da sie den Lobgesang gesprochen hatten, ging JEsus hinaus")
    assert last.endswith("und versiegelten den Stein.")


@pytest.mark.parametrize("s", ["knieete nieder", "Sie schrieen aber; Weg", "Tüchern. und", "darzu",
                               "JEsus", "HErr"])
def test_spot_strings_verbatim(s):
    assert s in _all_text()


def test_no_doubt_marks():
    assert "[?]" not in _all_text()


# --- page and API -------------------------------------------------------------

def test_page_ok_and_complete(client):
    r = client.get("/lent/passionsharmonie")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "[?]" not in html
    for i, h in enumerate(HEADINGS, 1):
        assert f'id="lection-{i}"' in html and f'href="#lection-{i}"' in html and h in html
    assert "Und da sie den Lobgesang gesprochen hatten" in html
    assert "und versiegelten den Stein." in html
    assert "Public domain" in html
    assert "without assigning them to days" in html
    assert 'id="phg-fraktur"' in html and "document.fonts.check" in html
    assert "/lent/passion" in html                       # cross-link to the CSB page


def test_api_matches_data(client):
    r = client.get("/api/passionsharmonie")
    assert r.status_code == 200
    d = r.get_json()
    assert d["title"] == PHG.TITLE
    assert d["schedule"] is None
    assert d["word_count"] == 5310
    assert [L["heading"] for L in d["lectionen"]] == HEADINGS
    assert [L["paragraphs"] for L in d["lectionen"]] == [L["paragraphs"] for L in PHG.LECTIONEN]


def test_lent_hub_links_harmony(client):
    html = client.get("/lent").get_data(as_text=True)
    assert 'href="/lent/passionsharmonie"' in html
    assert 'href="/lent/passion"' in html


# --- routing by lectionary ------------------------------------------------------

@pytest.mark.parametrize("lect", ["ogtl", "selk"])
def test_german_lectionary_lands_on_harmony(client, lect):
    r = client.get(f"/lent/passion?lectionary={lect}")
    assert r.status_code == 302
    assert r.headers["Location"].endswith(f"/lent/passionsharmonie?lectionary={lect}")
    r = client.get(f"/lent/passion?lectionary={lect}", follow_redirects=True)
    assert r.status_code == 200 and "Erste Lection." in r.get_data(as_text=True)


@pytest.mark.parametrize("lect", ["ogtl", "selk"])
def test_csb_page_stays_reachable_under_german_order(client, lect):
    r = client.get(f"/lent/passion?lectionary={lect}&view=csb&year=2027")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "Part 7" in html or "Part 1" in html
    assert f'href="/lent/passionsharmonie?lectionary={lect}"' in html


@pytest.mark.parametrize("schedule", ["wednesdays", "holy_week"])
def test_lsb_passion_page_unchanged(client, schedule):
    """The LSB series see exactly the page they always did: no redirect, no German cross-link."""
    bare = client.get(f"/lent/passion?schedule={schedule}&year=2027")
    assert bare.status_code == 200
    html = bare.get_data(as_text=True)
    assert "passionsharmonie" not in html and "view=csb" not in html
    for lect in ("three_year", "one_year"):
        r = client.get(f"/lent/passion?lectionary={lect}&schedule={schedule}&year=2027")
        assert r.status_code == 200
        assert r.data == bare.data


def test_fraktur_text_is_the_same_wording_with_long_s():
    """The Fraktur form differs from the reading text only by ſ for s, as marked from the 1888 pages."""
    from liturgical_calendar.data import passionsharmonie_1888 as PHG
    assert PHG.TITLE_FRAKTUR.replace("ſ", "s") == PHG.TITLE and "Geſchichte" in PHG.TITLE_FRAKTUR
    n = 0
    for L in PHG.LECTIONEN:
        assert L["heading_fraktur"].replace("ſ", "s") == L["heading"]
        assert [p.replace("ſ", "s") for p in L["paragraphs_fraktur"]] == L["paragraphs"]
        n += sum(p.count("ſ") for p in L["paragraphs_fraktur"])
    assert n > 900
    text = " ".join(p for L in PHG.LECTIONEN for p in L["paragraphs_fraktur"])
    # long s inside words, round s at the end of a word and at a join, as the page prints them
    for w in ("ſprach", "JEſus", "iſt", "Menſchen", "laſſen", "Eſſig", "Gethſemane", "Iſrael",
              "Kriegsknechte", "alsbald", "ausgegangen", "desſelbigen", "Blutstropfen", "ſechste", "das ", "aus "):
        assert w in text, w
    assert "ſ " not in text and not text.endswith("ſ")      # never a long s at the end of a word
