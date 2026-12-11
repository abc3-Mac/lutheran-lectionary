"""Löhe's Martyrologium (Nürnberg, 1868): generated data file, loader and text rendering."""

import calendar
import json
import os
import re
import subprocess
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pytest

from liturgical_calendar import martyrologium as MT

SRC = os.path.join(ROOT, "sources/german/loehe-martyrologium-1868/text")
OUT = os.path.join(ROOT, "liturgical_calendar/data/martyrologium_1868.json")
ALL = [e for M in MT.months() for e in M["entries"]]
RAW = ("*", "[[", "]]", "‹", "›", "{{", "}}")


def _texts():
    """Every text field of the whole book, with a label: (label, text, lang)."""
    for e in ALL:
        w = f"{e['month']}/{e['day']}"
        yield w + " de", e["de"], "de"
        yield w + " de_f", e["de_f"], "de"
        yield w + " en", e["en"], "en"
        for i, n in enumerate(e["notes"], 1):
            yield f"{w} note {i}", n, "en"
    for group in (MT.preface(), MT.names(), MT.table(), list(MT.front().values())):
        for r in group:
            w = f"{r.get('n') or r.get('month', '')}/{r.get('day', '')}"
            for k in ("de", "de_f"):
                if k in r:
                    yield f"{w} {k}", r[k], "de"
            yield w + " en", r["en"], "en"
            for n in r["notes"]:
                yield w + " note", n, "en"
            for fn in r.get("footnotes", []):
                yield w + " fn de", fn["de"], "de"
                yield w + " fn en", fn["en"], "en"


# --- counts and structure --------------------------------------------------------

def test_365_days_month_lengths():
    assert MT.meta()["days"] == 365 == len(ALL)
    assert [len(M["entries"]) for M in MT.months()] == [calendar.monthrange(2023, m)[1] for m in range(1, 13)]
    assert [len(M["entries"]) for M in MT.months()] == [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    for M in MT.months():
        assert [e["day"] for e in M["entries"]] == list(range(1, len(M["entries"]) + 1))
        assert all(e["month"] == M["month"] for e in M["entries"])
        assert M["heading_de"] and M["heading_en"]


def test_month_headings():
    assert MT.month(1)["heading_de"] == "Januar oder Wintermonat"
    assert MT.month(1)["heading_en"] == "January, or the Winter Month"
    assert MT.month(0) is None and MT.month(13) is None


def test_every_entry_complete():
    for e in ALL:
        for k in ("title_de", "title_en", "de", "de_f", "en"):
            assert e[k], (e["month"], e["day"], k)
        assert e["scan"] == e["page"] + 4
        assert isinstance(e["notes"], list)


def test_de_f_reduces_to_de():
    for e in ALL:
        assert e["de_f"].replace("‹", "").replace("›", "").replace("ſ", "s") == e["de"], (e["month"], e["day"])
    for p in MT.preface():
        assert p["de_f"].replace("‹", "").replace("›", "").replace("ſ", "s") == p["de"], p["n"]


def test_markers_match_notes_for_every_day():
    for e in ALL:
        want = list(range(1, len(e["notes"]) + 1))
        for k in ("de", "de_f", "en"):
            assert sorted(int(n) for n in re.findall(r"\[\[(\d+)\]\]", e[k])) == want, (e["month"], e["day"], k)
        assert "notes_unanchored" not in e


def test_side_parts():
    assert len(MT.preface()) == 16 and [p["n"] for p in MT.preface()] == list(range(1, 17))
    assert len(MT.names()) == 365
    assert [(r["month"], r["day"]) for r in MT.names()] == [(e["month"], e["day"]) for e in ALL]
    assert len(MT.table()) == 122
    assert {r.get("col") for r in MT.table()} == {None, "left", "right"}
    assert set(MT.front()) == {"title", "imprint", "halftitle", "hebrews"}


def test_meta():
    m = MT.meta()
    assert m["edition"] == ("Wilhelm Löhe, Martyrologium. Zur Erklärung der herkömmlichen Kalendernamen. "
                            "Nürnberg: Gottfr. Löhe, 1868")
    assert m["scan_id"] == "bsb10932554"
    assert MT.scan_url(31) == "https://www.digitale-sammlungen.de/en/view/bsb10932554?page=31"
    assert m["word_count_de"] > 50000 and m["word_count_en"] > 50000
    for k in ("title_de", "title_en", "author", "place", "year", "citation", "scan_url"):
        assert m[k]


def test_generated_file_equals_fresh_run(tmp_path):
    """Re-running the generator gives the committed file byte for byte."""
    src_link = tmp_path / "sources/german/loehe-martyrologium-1868"
    src_link.parent.mkdir(parents=True)
    os.symlink(os.path.join(ROOT, "sources/german/loehe-martyrologium-1868"), src_link)
    (tmp_path / "liturgical_calendar/data").mkdir(parents=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "tools/gen_martyrologium.py"), str(tmp_path)],
                   check=True, capture_output=True)
    with open(OUT, "rb") as a, open(tmp_path / "liturgical_calendar/data/martyrologium_1868.json", "rb") as b:
        assert a.read() == b.read()


def test_texts_verbatim_from_source():
    for m in range(1, 13):
        with open(os.path.join(SRC, f"{m:02}.json"), encoding="utf-8") as f:
            src = json.load(f)
        for s, e in zip(src["entries"], MT.month(m)["entries"]):
            assert (s["de"], s["de_f"], s["en"], s["notes"], s["page"]) == \
                   (e["de"], e["de_f"], e["en"], e["notes"], e["page"])


# --- sample content ---------------------------------------------------------------

@pytest.mark.parametrize("m,d,de,en", [
    (1, 1, "des HErrn Beschneidungstag", "the day of the Lord's circumcision"),
    (3, 7, "Vivia Perpetua", "of a noble family, married to a man of her own rank"),
    (6, 24, "Johannes", "John"),
    (9, 20, "Fausta", "Evilasius"),
    (12, 25, "Ermuntre Dich mein schwacher Geist", "Bestir thyself, my feeble spirit"),
])
def test_sample_content(m, d, de, en):
    e = MT.entry(m, d)
    assert de in e["de"] and en in e["en"]


@pytest.mark.parametrize("m,d,de,en", [
    (1, 1, "Die Octave des Weihnachtsfestes", "The octave of the feast of Christmas"),
    (1, 9, "Julian der Gastfreund und Basilissa", "Julian the Hospitable and Basilissa"),
    (2, 14, "Cyrillus und Methodius", "Cyril and Methodius"),
    (3, 28, "Malchus, Priscus und Alexander", "Malchus, Priscus and Alexander"),
    (7, 12, "Heinrich II.", "Henry II"),
    (7, 27, "Sieben Schläfer", "Seven Sleepers"),
    (12, 20, "Ammon, Zenon, Ptolomäus, Ingenes und Theophilus", "Ammon, Zeno, Ptolemy, Ingenes and Theophilus"),
])
def test_titles(m, d, de, en):
    e = MT.entry(m, d)
    assert (e["title_de"], e["title_en"]) == (de, en)


def test_titles_plain():
    for e in ALL:
        for k in ("title_de", "title_en"):
            t = e[k]
            assert not any(x in t for x in RAW), (e["month"], e["day"], t)
            assert t == t.strip() and not t.endswith((",", ":", ";")), (e["month"], e["day"], t)


# --- lookup -------------------------------------------------------------------------

def test_entry_and_invalid_dates():
    assert MT.entry(2, 29) is None
    for m, d in [(0, 1), (13, 1), (4, 31), (1, 0), (1, 32), (2, 30)]:
        assert MT.entry(m, d) is None
    assert MT.entry(12, 31)["day"] == 31
    assert MT.for_date(date(2024, 2, 29)) is None
    assert MT.for_date(date(2024, 3, 1)) is MT.entry(3, 1)
    assert MT.for_date(date(2026, 12, 10))["title_de"] == MT.entry(12, 10)["title_de"]


def test_neighbours():
    assert MT.neighbours(12, 31) == ((12, 30), (1, 1))
    assert MT.neighbours(1, 1) == ((12, 31), (1, 2))
    assert MT.neighbours(2, 28) == ((2, 27), (3, 1))
    assert MT.neighbours(3, 1) == ((2, 28), (3, 2))
    assert MT.neighbours(2, 29) == ((2, 28), (3, 1))
    assert MT.neighbours(4, 30) == ((4, 29), (5, 1))
    assert MT.neighbours(4, 31) is None and MT.neighbours(13, 1) is None
    # walking forward visits every day once
    seen, cur = [], (1, 1)
    for _ in range(365):
        seen.append(cur)
        cur = MT.neighbours(*cur)[1]
    assert cur == (1, 1) and len(set(seen)) == 365


# --- rendering ---------------------------------------------------------------------

def test_render_escapes():
    h = MT.render_html("a < b & c > d \"q\"", lang="en")
    assert h == '<p>a &lt; b &amp; c &gt; d &#34;q&#34;</p>'
    assert "<script>" not in MT.render_html("**<script>**", lang="de")


def test_render_each_kind():
    assert MT.render_html("**Name,** text", lang="de") == "<p><strong>Name,</strong> text</p>"
    assert MT.render_html("ein *Wort*", lang="de") == '<p>ein <em class="mt-sperr">Wort</em></p>'
    assert MT.render_html("a *word*", lang="en") == "<p>a <em>word</em></p>"
    assert MT.render_html("‹Roma›", lang="de", fraktur=True) == '<p><span class="mt-antiqua">Roma</span></p>'
    assert MT.render_html("‹Roma›", lang="de") == "<p>Roma</p>"
    assert MT.render_html("x.[[2]]", lang="en", note_prefix="d-") == \
        '<p>x.<sup class="mt-fn"><a href="#d-n2" id="d-r2">2</a></sup></p>'
    assert MT.render_html("eins\n\nzwei", lang="de") == "<p>eins</p>\n<p>zwei</p>"
    assert MT.render_html("a, / b, / c", lang="de") == "<p>a,<br>\nb,<br>\nc</p>"
    assert MT.render_html("a / b\n\nc/d", lang="de") == "<p>a<br>\nb</p>\n<p>c/d</p>"
    with pytest.raises(ValueError):
        MT.render_html("x", lang="fr")


def test_render_verse_days():
    for m, d in [(12, 25), (12, 30)]:
        e = MT.entry(m, d)
        assert "<br>" in MT.render_html(e["de"], lang="de") and "<br>" in MT.render_html(e["en"], lang="en")
    assert "<br>" not in MT.render_html(MT.entry(1, 1)["de"], lang="de")


def test_render_whole_book_leaves_no_raw_markup():
    n = 0
    for label, text, lang in _texts():
        for fr in (False, True):
            h = str(MT.render_html(text, lang=lang, fraktur=fr))
            assert not any(x in h for x in RAW), (label, fr, [x for x in RAW if x in h])
            n += 1
    assert n > 2 * 365 * 3


def test_render_note_links_whole_book():
    for e in ALL:
        h = str(MT.render_html(e["en"], lang="en", note_prefix="x"))
        for i in range(1, len(e["notes"]) + 1):
            assert f'href="#xn{i}" id="xr{i}"' in h


def test_render_fraktur_long_s_and_antiqua():
    hits = [e for e in ALL if "‹" in e["de_f"]]
    assert hits, "some entry sets words in roman type"
    h = str(MT.render_html(hits[0]["de_f"], lang="de", fraktur=True))
    assert 'class="mt-antiqua"' in h and "ſ" in h


def test_plain_whole_book():
    for label, text, lang in _texts():
        p = MT.plain(text)
        assert not any(x in p for x in RAW), label
    assert MT.plain("**Abel.** 1. Mos. *4*.[[1]] ‹x›") == "Abel. 1. Mos. 4. x"


# --- the alphabetical register ---------------------------------------------------------

REG = [r for r in MT.register() if r.get("kind") != "heading"]


def test_register_counts_and_order():
    rows = MT.register()
    assert rows[0].get("kind") == "heading" and "Register" in rows[0]["de"]
    assert len(REG) == 464
    assert [r["n"] for r in rows] == list(range(1, len(rows) + 1))
    letters = [r["letter"] for r in REG]
    groups = [L for i, L in enumerate(letters) if i == 0 or letters[i - 1] != L]
    assert len(groups) == len(set(groups))                          # each letter one run
    assert groups[0] == "A" and "Z" in groups
    for r in rows:
        assert r["scan"] == r["page"] + 4
        assert 235 <= r["page"] <= 243
        assert r["de"] and r["en"] and isinstance(r["notes"], list)


def test_register_dates_valid_and_targets_exist():
    undated = []
    for r in REG:
        days = MT.register_dates(r)
        if not days:
            undated.append(r["n"])
        for m, d in days:
            assert MT.entry(m, d) is not None, (r["n"], m, d)
        if r.get("book_date"):
            assert MT.entry(*r["book_date"]) is not None, r["n"]
    assert undated == [187]                                         # Gregory of Nyssa: no date
    assert MT.register_dates({"dates": [[1, 2], [3, 4]], "month": 1, "day": 2}) == [(1, 2), (3, 4)]
    assert MT.register_dates({"month": None, "day": None}) == []


def test_register_render_clean():
    for r in MT.register():
        for k, lang in (("de", "de"), ("en", "en")):
            h = str(MT.render_html(r[k], lang=lang))
            assert not any(x in h for x in ("[[", "‹", "**")), (r["n"], k)


def _gen_with_f(tmp_path, files):
    """Run the generator on a copy of the source with extra *-f.jsonl files; return the JSON."""
    import shutil
    src = tmp_path / "sources/german/loehe-martyrologium-1868/text"
    shutil.copytree(SRC, src)
    for name, rows in files.items():
        with open(src / name, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (tmp_path / "liturgical_calendar/data").mkdir(parents=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "tools/gen_martyrologium.py"), str(tmp_path)],
                   check=True, capture_output=True)
    with open(tmp_path / "liturgical_calendar/data/martyrologium_1868.json", encoding="utf-8") as f:
        return json.load(f)


def _longs(de):
    """A long-s form that reduces to ``de``: every s before a letter becomes ſ, the first word in ‹ ›."""
    t = re.sub(r"s(?=[a-zäöü])", "ſ", de)
    return re.sub(r"^(\w+)", r"‹\1›", t, count=1)


def test_optional_long_s_companion_files(tmp_path):
    with open(os.path.join(SRC, "register.jsonl"), encoding="utf-8") as f:
        reg = [json.loads(l) for l in f if l.strip()]
    with open(os.path.join(SRC, "list.jsonl"), encoding="utf-8") as f:
        lst = [json.loads(l) for l in f if l.strip()]
    with open(os.path.join(SRC, "zeittafel.jsonl"), encoding="utf-8") as f:
        zt = [json.loads(l) for l in f if l.strip()]
    data = _gen_with_f(tmp_path, {
        "register-f.jsonl": [{"n": r["n"], "de": r["de"], "de_f": _longs(r["de"])} for r in reg],
        "list-f.jsonl": [{"month": r["month"], "day": r["day"], "de_f": _longs(r["de"])} for r in lst],
        "zeittafel-f.jsonl": [{"n": r["n"], "de_f": _longs(r["de"])} for r in zt],
    })
    for part in ("register", "names", "table"):
        rows = data[part]
        assert all(r.get("de_f") for r in rows), part
        assert all(r["de_f"].replace("‹", "").replace("›", "").replace("ſ", "s") == r["de"] for r in rows), part
    assert data["register"][1]["de_f"].startswith("‹Aaron›")
    # the shipped data carries the checked long-s forms (companion files present since 11 Dec 2026)
    for r in MT.register() + MT.names() + MT.table():
        assert r["de_f"].replace("‹", "").replace("›", "").replace("ſ", "s") == r["de"]


def test_long_s_companion_must_match(tmp_path):
    with open(os.path.join(SRC, "register.jsonl"), encoding="utf-8") as f:
        reg = [json.loads(l) for l in f if l.strip()]
    bad = [{"n": r["n"], "de_f": _longs(r["de"])} for r in reg]
    bad[3]["de_f"] = bad[3]["de_f"] + " x"
    with pytest.raises(subprocess.CalledProcessError):
        _gen_with_f(tmp_path, {"register-f.jsonl": bad})
