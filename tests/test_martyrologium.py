"""Löhe's Martyrologium (1868): pages, API, reading controls, the setting and the day line."""

import os
import re
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pytest

from liturgical_calendar import martyrologium as MT

DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
PAGES = ["/martyrologium", "/martyrologium/vorwort", "/martyrologium/namen", "/martyrologium/zeittafel"]


@pytest.fixture
def client():
    import app as A
    A.app.config["TESTING"] = True
    return A.app.test_client()


def _html(client, url):
    r = client.get(url)
    assert r.status_code == 200, url
    return r.get_data(as_text=True)


def _ids(html):
    return re.findall(r'\sid="([^"]+)"', html)


def _assert_clean(html, url):
    """No raw source markup in a rendered page, and no duplicate ids."""
    for raw in ("[[", "]]", "‹", "›", "**", "{{"):
        assert raw not in html, (url, raw)
    ids = _ids(html)
    dups = sorted({i for i in ids if ids.count(i) > 1})
    assert not dups, (url, dups[:10])


# --- routes -------------------------------------------------------------------

@pytest.mark.parametrize("url", PAGES)
def test_pages_ok_and_clean(client, url):
    _assert_clean(_html(client, url), url)


@pytest.mark.parametrize("m", range(1, 13))
def test_month_pages(client, m):
    html = _html(client, f"/martyrologium/{m}")
    M = MT.month(m)
    assert M["heading_en"] in html and M["heading_de"] in html
    for e in M["entries"]:
        assert f'href="/martyrologium/{m}/{e["day"]}"' in html
    # teasers, not the full text
    longest = max(M["entries"], key=lambda e: len(e["en"]))
    assert MT.plain(longest["en"]).split("\n\n")[-1][-60:] not in html
    _assert_clean(html, f"/martyrologium/{m}")


@pytest.mark.parametrize("m", range(1, 13))
def test_a_day_in_each_month(client, m):
    d = min(m + 10, DAYS_IN_MONTH[m - 1])
    url = f"/martyrologium/{m}/{d}"
    html = _html(client, url)
    e = MT.entry(m, d)
    assert e["title_en"] in html
    assert 'lang="de"' in html
    assert f"Printed page {e['page']}" in html and f"?page={e['scan']}" in html
    assert 'class="mt-text mt-de-plain' in html and 'class="mt-text mt-de-fraktur' in html
    prev, nxt = MT.neighbours(m, d)
    assert f'href="/martyrologium/{prev[0]}/{prev[1]}"' in html
    assert f'href="/martyrologium/{nxt[0]}/{nxt[1]}"' in html
    _assert_clean(html, url)


def test_every_day_page_is_clean(client):
    for M in MT.months():
        for e in M["entries"]:
            url = f"/martyrologium/{e['month']}/{e['day']}"
            _assert_clean(_html(client, url), url)


def test_christmas_hymn_lines(client):
    html = _html(client, "/martyrologium/12/25")
    assert "Ermuntre Dich mein schwacher Geist,<br>" in html
    assert "Weicht hunderttausend Sonnen nicht." in html
    assert " / " not in re.sub(r"<[^>]+>", "", html.split('<article class="mt-day">')[1].split("</article>")[0])


def test_notes_numbered_with_back_links(client):
    html = _html(client, "/martyrologium/12/25")
    e = MT.entry(12, 25)
    assert len(e["notes"]) >= 1
    assert 'href="#d-n1"' in html and 'id="d-r1"' in html          # German marker → note
    assert 'href="#e-n1"' in html and 'id="e-r1"' in html          # English marker → note
    assert 'href="#f-n1"' in html and 'id="f-r1"' in html          # Fraktur form marker → note
    assert 'id="d-n1"' in html and 'id="e-n1"' in html and 'id="f-n1"' in html
    assert 'class="mt-back" href="#d-r1"' in html and "↩" in html


def test_wrap_neighbours_on_day_pages(client):
    html = _html(client, "/martyrologium/12/31")
    assert 'href="/martyrologium/1/1"' in html
    html = _html(client, "/martyrologium/1/1")
    assert 'href="/martyrologium/12/31"' in html


def test_feb_29_page(client):
    r = client.get("/martyrologium/2/29")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "no entry for 29 February" in html
    assert 'href="/martyrologium/2/28"' in html and 'href="/martyrologium/3/1"' in html
    assert 'href="/martyrologium/3/1"' in _html(client, "/martyrologium/2/28")


@pytest.mark.parametrize("url", ["/martyrologium/0", "/martyrologium/13", "/martyrologium/2/30",
                                 "/martyrologium/4/31", "/martyrologium/13/1", "/martyrologium/1/0",
                                 "/martyrologium/1/32"])
def test_invalid_dates_404(client, url):
    assert client.get(url).status_code == 404


def test_today_redirect(client):
    r = client.get("/martyrologium/today")
    assert r.status_code == 302
    t = date.today()
    assert r.headers["Location"].endswith(f"/martyrologium/{t.month}/{t.day}")
    assert client.get("/martyrologium/today", follow_redirects=True).status_code == 200


def test_hub(client):
    html = _html(client, "/martyrologium")
    for m in range(1, 13):
        assert f'href="/martyrologium/{m}"' in html
        assert MT.month(m)["heading_en"] in html
    for u in ("/martyrologium/vorwort", "/martyrologium/namen", "/martyrologium/zeittafel"):
        assert f'href="{u}"' in html
    assert "Today:" in html and "deaconesses of Neuendettelsau" in html
    assert "Public domain" in html and "made for this site in 2026" in html
    assert "!" not in re.sub(r"<[^>]+>|<!--.*?-->", "", html.split('class="mt-intro"')[1].split("</p>")[0])


def test_preface_page(client):
    html = _html(client, "/martyrologium/vorwort")
    assert html.index("Ebräer 12") < html.index(MT.plain(MT.preface()[0]["de"])[:40])
    assert "Zur Erklärung" in html                                  # title page
    assert 'href="#hb-d-fa"' in html and 'id="hb-d-fa"' in html      # Löhe's printed footnote
    assert "Sirach 44" in html
    for p in MT.preface():
        assert f'id="v{p["n"]}-d-r1"' in html if "[[1]]" in p["de"] else True
    # notes that refer to the whole item: shown without a marker
    assert "mt-notes-unanchored" in html


def test_names_page_links_every_day(client):
    html = _html(client, "/martyrologium/namen")
    for L in MT.names():
        assert f'href="/martyrologium/{L["month"]}/{L["day"]}"' in html
    assert "Chrysostom" in html                                      # an unanchored note's line
    assert "typeface only" in html


def test_table_two_columns(client):
    html = _html(client, "/martyrologium/zeittafel")
    assert html.count('class="mt-cols"') == 2
    assert "Occident." in html and "Orient." in html
    assert "typeface only" in html


# --- reading controls -----------------------------------------------------------

@pytest.mark.parametrize("url", ["/martyrologium/3/17", "/martyrologium/vorwort",
                                 "/martyrologium/namen", "/martyrologium/zeittafel"])
def test_reading_controls(client, url):
    html = _html(client, url)
    assert 'class="mt-root mt-lang-both"' in html                    # no JavaScript: both
    assert 'data-lang="en"' in html and 'data-lang="de"' in html and 'data-lang="both"' in html
    assert "lcms_martyrologium_lang" in html
    assert 'id="mt-fraktur"' in html and "lcms_fraktur" in html and "document.fonts.check" in html
    assert "UnifrakturMaguntia" in html


def test_fraktur_form_rendered_server_side(client):
    html = _html(client, "/martyrologium/12/25")
    assert "Geburtstag Jeſu." in html
    frak = html.split('class="mt-text mt-de-fraktur fk-text" hidden>')[1].split("</div>")[0]
    assert "ſ" in frak and "<strong>" in frak


def test_shared_fraktur_partial_on_passion_harmony(client):
    html = _html(client, "/lent/passionsharmonie")
    assert "lcmsFraktur(" in html and 'id="phg-fraktur"' in html and "document.fonts.check" in html
    assert html.count("@font-face") == 1


# --- API ------------------------------------------------------------------------

def test_api_index(client):
    d = client.get("/api/martyrologium").get_json()
    assert d["meta"]["days"] == 365 and d["meta"]["scan_id"] == "bsb10932554"
    assert [M["month"] for M in d["months"]] == list(range(1, 13))
    assert [len(M["days"]) for M in d["months"]] == DAYS_IN_MONTH
    assert set(d["months"][0]["days"][0]) == {"day", "title_de", "title_en"}
    assert "de" not in d["months"][0]["days"][0]


def test_api_month(client):
    d = client.get("/api/martyrologium/2").get_json()
    assert d["month"] == 2 and len(d["entries"]) == 28
    assert {"heading_de", "heading_en"} <= set(d)


def test_api_day(client):
    r = client.get("/api/martyrologium/12/25")
    assert r.status_code == 200
    d = r.get_json()
    for k in ("month", "day", "title_de", "title_en", "de", "de_f", "en", "notes", "page", "scan_url",
              "de_plain", "en_plain"):
        assert k in d, k
    assert d["scan_url"].endswith(f"?page={MT.entry(12, 25)['scan']}")
    assert "**" not in d["de_plain"] and "[[" not in d["en_plain"]


@pytest.mark.parametrize("url", ["/api/martyrologium/2/29", "/api/martyrologium/2/30",
                                 "/api/martyrologium/13", "/api/martyrologium/13/1", "/api/martyrologium/0/5"])
def test_api_404(client, url):
    r = client.get(url)
    assert r.status_code == 404
    assert "error" in r.get_json()


# --- the setting and the day line ---------------------------------------------------



def test_setting_on_settings_page(client):
    html = _html(client, "/settings")
    assert 'name="set-martyrologium"' in html and "lcms_martyrologium" in html


def test_line_absent_by_default(client):
    html = _html(client, "/lookup?date=2026-12-25&lectionary=three_year")
    assert "result-martyrologium" not in html
    html = _html(client, "/day/2026-12-25")
    assert "result-martyrologium" not in html
    assert "today-martyrologium" not in _html(client, "/")


@pytest.mark.parametrize("lect", ["three_year", "one_year", "ogtl", "selk", "wue"])
def test_line_on_lookup_with_query(client, lect):
    html = _html(client, f"/lookup?date=2026-12-26&lectionary={lect}&martyrologium=1")
    e = MT.entry(12, 26)
    assert "result-martyrologium" in html
    assert 'href="/martyrologium/12/26"' in html and e["title_en"] in html


def test_line_with_cookie_and_override(client):
    client.set_cookie("lcms_martyrologium", "1")
    assert "result-martyrologium" in _html(client, "/day/2026-12-25")
    assert "today-martyrologium" in _html(client, "/")
    assert "result-martyrologium" not in _html(client, "/day/2026-12-25?martyrologium=0")


def test_line_absent_on_feb_29(client):
    html = _html(client, "/lookup?date=2028-02-29&lectionary=three_year&martyrologium=1")
    assert "result-martyrologium" not in html


def test_line_never_changes_the_day(client):
    off = _html(client, "/lookup?date=2026-12-26&lectionary=three_year")
    on = _html(client, "/lookup?date=2026-12-26&lectionary=three_year&martyrologium=1")
    strip = lambda h: re.sub(r'\s*<div class="result-commemoration result-martyrologium">.*?</div>', "", h)
    # apart from the line itself (and the echoed query), the page is the same
    assert strip(on).replace("&amp;martyrologium=1", "").replace("&martyrologium=1", "") == \
        off.replace("&amp;martyrologium=1", "")


@pytest.mark.parametrize("url", ["/api/day/2026-12-25?lectionary=three_year",
                                 "/api/today?date=2026-12-25&lectionary=three_year",
                                 "/api/today?date=2026-12-25&lectionary=ogtl"])
def test_api_day_and_today_unchanged(client, url):
    plain = client.get(url).get_json()
    client.set_cookie("lcms_martyrologium", "1")
    with_cookie = client.get(url).get_json()
    with_query = client.get(url + "&martyrologium=1").get_json()
    assert set(plain) == set(with_cookie) == set(with_query)
    assert plain == with_cookie == with_query
    assert not any("martyrolog" in k for k in plain)


def test_entry_points(client):
    assert 'href="/martyrologium"' in _html(client, "/almanac")
    assert "Löhe&#39;s Martyrologium (1868)" in _html(client, "/almanac") or \
        "Löhe's Martyrologium (1868)" in _html(client, "/almanac")
    assert 'href="/martyrologium"' in _html(client, "/about")
