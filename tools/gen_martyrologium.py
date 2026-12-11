#!/usr/bin/env python3
"""Generate liturgical_calendar/data/martyrologium_1868.json from the proofread source text.

  sources/german/loehe-martyrologium-1868/text/01.json … 12.json   (the 365 days)
  sources/german/loehe-martyrologium-1868/text/vorwort.jsonl       (Löhe's preface)
  sources/german/loehe-martyrologium-1868/text/list.jsonl          (his list of calendar names)
  sources/german/loehe-martyrologium-1868/text/zeittafel.jsonl     (chronological table)
  sources/german/loehe-martyrologium-1868/text/register.jsonl      (alphabetical index, pp. 235–243)
  sources/german/loehe-martyrologium-1868/text/front.jsonl         (title page, imprint, …)

The list, the table and the register have a long-s form (``de_f``) only if a companion file
``list-f.jsonl`` / ``zeittafel-f.jsonl`` / ``register-f.jsonl`` lies beside them: same lines in the same
order, each with ``de_f`` (ſ, roman words in ‹ ›). Without it the pages set the plain ``de`` in Fraktur.

Nothing is retyped or normalised here: every text field is copied verbatim, old spelling included
("HErr", "Theil", "Martyrer"). The generator validates the source (calendar complete, long-s form
reduces to the plain form, note markers, balanced markup), derives a short title for each day and
writes one compact, deterministic JSON file. Re-run after any change to the source files; never
edit the generated file by hand.
Usage: gen_martyrologium.py [repo-root]
"""
import calendar, json, os, re, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REL = "sources/german/loehe-martyrologium-1868/text"
SRC = os.path.join(ROOT, REL)
OUT = os.path.join(ROOT, "liturgical_calendar/data/martyrologium_1868.json")

AUTHOR = "Wilhelm Löhe"
PLACE = "Nürnberg"
YEAR = 1868
EDITION = ("Wilhelm Löhe, Martyrologium. Zur Erklärung der herkömmlichen Kalendernamen. "
           "Nürnberg: Gottfr. Löhe, 1868")
SCAN_ID = "bsb10932554"
SCAN_URL = f"https://www.digitale-sammlungen.de/en/view/{SCAN_ID}"
CITATION = (EDITION + ". Copy of the Bayerische Staatsbibliothek, München, " + SCAN_ID +
            " (digitale-sammlungen.de). Public domain.")
SCAN_OFFSET = 4          # scan image number = printed page + 4

MARKER = re.compile(r"\[\[(\d+)\]\]")
PRINT_MARKER = re.compile(r"\{\{([a-z])\}\}")      # Löhe's own printed footnotes (front matter only)
BOLD = re.compile(r"\*\*(.+?)\*\*", re.S)
# What may stand between two bold runs that belong to one name ("Cyrillus und Methodius").
JOIN = re.compile(r"^\s*(?:,|,?\s*(?:und|oder|and|or))?\s*$")
APPOSED = re.compile(r"(?:^|[\s,—])(?:und|and)(?:\s+\S+){0,2}\s*$")
UND = re.compile(r"(?:^|[\s,—])und(?:\s+\S+){0,2}\s*$")
ROMAN_END = re.compile(r"\b[IVX]+\.$")


def plain(text):
    """Text with all markup and note markers removed (kept in step with martyrologium.plain)."""
    t = MARKER.sub("", text)
    t = PRINT_MARKER.sub("", t)
    return t.replace("**", "").replace("*", "").replace("‹", "").replace("›", "")


def reduce_f(text):
    return text.replace("‹", "").replace("›", "").replace("ſ", "s")


def check_balanced(where, text):
    for i, p in enumerate(text.split("\n\n"), 1):
        assert p.count("**") % 2 == 0, f"{where}: unbalanced ** in paragraph {i}: {p[:70]!r}"
        assert p.replace("**", "").count("*") % 2 == 0, f"{where}: unbalanced * in paragraph {i}: {p[:70]!r}"
        depth = 0
        for ch in p:
            if ch == "‹":
                depth += 1
                assert depth == 1, f"{where}: nested ‹ in paragraph {i}"
            elif ch == "›":
                depth -= 1
                assert depth == 0, f"{where}: › without ‹ in paragraph {i}"
        assert depth == 0, f"{where}: ‹ not closed in paragraph {i}"


def check_notes(where, item, failures):
    """Markers [[n]] must be the same in every text field and equal 1…len(notes).

    Returns False (and records the failure) if not; the item then carries notes_unanchored."""
    fields = [f for f in ("de", "de_f", "en") if f in item]
    sets = {f: sorted(int(n) for n in MARKER.findall(item[f])) for f in fields}
    want = list(range(1, len(item.get("notes", [])) + 1))
    ok = all(s == want for s in sets.values())
    if not ok:
        failures.append((where, len(want), {f: s for f, s in sets.items()}))
    pf = {f: sorted(PRINT_MARKER.findall(item[f])) for f in fields}
    pwant = [chr(ord("a") + i) for i in range(len(item.get("footnotes", [])))]
    assert all(s == pwant for s in pf.values()), f"{where}: printed footnote markers {pf} vs {pwant}"
    return ok


# Short titles set by hand where the rule (first bold run) gives too little. The words are the
# book's own: 27 January prints "Johannes" and, later in the sentence, "Chrysostomus" in bold.
TITLE_OVERRIDES = {
    (1, 27): {"de": "Johannes Chrysostomus", "en": "John Chrysostom"},
}


def day_title(text):
    """Short name of the day: the first bold run, joined with the bold runs that follow it when only
    a comma, "und"/"oder" ("and"/"or") stands between them, as the print joins several saints."""
    para = text.split("\n\n")[0]
    runs = list(BOLD.finditer(para))
    if not runs:
        return ""
    out = runs[0].group(1)
    end = runs[0].end()
    for r in runs[1:]:
        gap = plain(para[end:r.start()])
        if JOIN.match(gap):
            out = _join(out, gap, r.group(1))
        elif ". " not in gap and APPOSED.search(gap):
            # "**Julian der Gastfreund,** Märtyrer, und seine Gattin **Basilissa**": a second saint
            # named in the same sentence after a description of the first.
            out = out.rstrip().rstrip(",") + (" und " if UND.search(gap) else " and ") + r.group(1)
        else:
            break
        end = r.end()
    t = " ".join(plain(out).split())
    if runs[0].start() > 0:          # "Am heutigen Tage gedenkt die Kirche der sogenannten **sieben Schläfer**"
        t = t[:1].upper() + t[1:]
    t = t.rstrip(",;:").rstrip()
    if t.endswith(".") and not ROMAN_END.search(t):
        t = t[:-1].rstrip()
    return t


def _join(left, gap, right):
    g = " ".join(gap.split())
    left = left.rstrip()
    if g == ",":
        return left + ", " + right
    if g.startswith(","):            # ", und"
        return left + g + " " + right
    if g:
        return left + " " + g + " " + right
    return left + " " + right        # "**Malchus,** **Priscus**": the comma is inside the run


def read_jsonl(name):
    with open(os.path.join(SRC, name), encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def read_with_f(name, key):
    """Read ``name`` and, if ``<stem>-f.jsonl`` exists beside it, take each line's ``de_f`` from it.
    The companion file must have the same lines in the same order (checked on ``key`` and on ``de``
    where the companion carries them)."""
    rows = read_jsonl(name)
    fname = name[:-len(".jsonl")] + "-f.jsonl"
    if not os.path.exists(os.path.join(SRC, fname)):
        return rows
    frows = read_jsonl(fname)
    assert len(frows) == len(rows), f"{fname}: {len(frows)} lines, {name} has {len(rows)}"
    for i, (r, f) in enumerate(zip(rows, frows), 1):
        for k in key + ("de",):
            if k in f:
                assert f[k] == r.get(k), f"{fname} line {i}: {k} {f[k]!r} differs from {name} ({r.get(k)!r})"
        if f.get("de_f"):
            r["de_f"] = f["de_f"]
    return rows


def valid_day(m, d):
    """A day the book has an entry for (any day of a non-leap year)."""
    return isinstance(m, int) and isinstance(d, int) and 1 <= m <= 12 and 1 <= d <= calendar.monthrange(2023, m)[1]


def words(texts):
    return sum(len(plain(t).replace(" / ", " ").split()) for t in texts)


def main():
    failures, report = [], []
    months, n_days = [], 0
    for m in range(1, 13):
        with open(os.path.join(SRC, f"{m:02}.json"), encoding="utf-8") as f:
            src = json.load(f)
        assert src["month"] == m, f"{m:02}.json: month {src['month']}"
        ndays = calendar.monthrange(2023, m)[1]          # a non-leap year: no 29 February
        days = [e["day"] for e in src["entries"]]
        assert days == list(range(1, ndays + 1)), f"{m:02}.json: days {days} (want 1…{ndays})"
        entries = []
        for e in src["entries"]:
            where = f"{m}/{e['day']}"
            for k in ("de", "de_f", "en"):
                check_balanced(f"{where} {k}", e[k])
            for i, n in enumerate(e["notes"], 1):
                check_balanced(f"{where} note {i}", n)
            assert reduce_f(e["de_f"]) == e["de"], f"{where}: de_f does not reduce to de"
            out = {"month": m, "day": e["day"], "page": e["page"], "scan": e["page"] + SCAN_OFFSET,
                   "title_de": TITLE_OVERRIDES.get((m, e["day"]), {}).get("de") or day_title(e["de"]),
                   "title_en": TITLE_OVERRIDES.get((m, e["day"]), {}).get("en") or day_title(e["en"]),
                   "de": e["de"], "de_f": e["de_f"], "en": e["en"], "notes": e["notes"]}
            if not check_notes(where, e, failures):
                out["notes_unanchored"] = True
            for k in ("title_de", "title_en"):
                if not out[k]:
                    report.append(f"{where}: no {k}")
            entries.append(out)
        n_days += len(entries)
        months.append({"month": m, "heading_de": src["heading_de"], "heading_en": src["heading_en"],
                       "entries": entries})
    assert len(months) == 12 and n_days == 365, (len(months), n_days)

    def side(rows, label, key):
        out = []
        for r in rows:
            where = f"{label} {r.get(key)}" if key else label
            for k in ("de", "de_f", "en"):
                if k in r:
                    check_balanced(f"{where} {k}", r[k])
            for i, n in enumerate(r.get("notes", []), 1):
                check_balanced(f"{where} note {i}", n)
            if "de_f" in r:
                assert reduce_f(r["de_f"]) == r["de"], f"{where}: de_f does not reduce to de"
            r = dict(r)
            if "page" in r and "scan" not in r:
                r["scan"] = r["page"] + SCAN_OFFSET
            if not check_notes(where, r, failures):
                r["notes_unanchored"] = True
            out.append(r)
        return out

    preface = side(read_jsonl("vorwort.jsonl"), "vorwort", "n")
    assert [p["n"] for p in preface] == list(range(1, len(preface) + 1)), "vorwort: n not 1…N"
    names = read_with_f("list.jsonl", ("month", "day"))
    assert [(r["month"], r["day"]) for r in names] == [(e["month"], e["day"]) for M in months
                                                       for e in M["entries"]], "list: days differ from calendar"
    names = [dict(r, where=f"{r['month']}/{r['day']}") for r in names]
    names = side(names, "list", "where")
    for r in names:
        del r["where"]
    table = side(read_with_f("zeittafel.jsonl", ("n",)), "zeittafel", "n")
    assert [r["n"] for r in table] == list(range(1, len(table) + 1)), "zeittafel: n not 1…N"
    register = side(read_with_f("register.jsonl", ("n",)), "register", "n")
    assert [r["n"] for r in register] == list(range(1, len(register) + 1)), "register: n not 1…N"
    letters = []
    for r in register:
        if r.get("kind") == "heading":
            continue
        where = f"register {r['n']}"
        assert r.get("letter") and r.get("de") and r.get("en"), f"{where}: letter, de and en required"
        if not letters or letters[-1] != r["letter"]:
            assert r["letter"] not in letters, f"{where}: letter {r['letter']} not contiguous"
            letters.append(r["letter"])
        if r.get("month") is not None or r.get("day") is not None:
            assert valid_day(r.get("month"), r.get("day")), f"{where}: no such day {r.get('month')}/{r.get('day')}"
        for md in r.get("dates") or []:
            assert valid_day(*md), f"{where}: no such day in dates {md}"
        if r.get("book_date") is not None:
            assert valid_day(*r["book_date"]), f"{where}: no such day in book_date {r['book_date']}"
    front_rows = side(read_jsonl("front.jsonl"), "front", "key")
    front = {r.pop("key"): r for r in front_rows}

    # The title page must print what the edition string says.
    tp = " ".join(front["title"]["de"].split())
    for part in ("Martyrologium.", "Zur Erklärung der herkömmlichen Kalendernamen.", "Wilhelm Löhe.",
                 "Nürnberg,", "Gottfr. Löhe.", "1868."):
        assert part in tp, f"title page lacks {part!r}: {tp!r}"
    title_en = " ".join(front["title"]["en"].split())

    all_entries = [e for M in months for e in M["entries"]]
    meta = {
        "title_de": "Martyrologium. Zur Erklärung der herkömmlichen Kalendernamen.",
        "title_en": "Martyrologium: For the Explanation of the Traditional Calendar Names",
        "author": AUTHOR, "place": PLACE, "year": YEAR, "edition": EDITION, "citation": CITATION,
        "scan_id": SCAN_ID, "scan_url": SCAN_URL, "source_dir": REL,
        "word_count_de": words(e["de"] for e in all_entries),
        "word_count_en": words(e["en"] for e in all_entries),
        "days": n_days,
    }
    assert "Traditional Calendar Names" in title_en, title_en
    data = {"meta": meta, "months": months, "preface": preface, "names": names, "table": table,
            "register": register, "front": front}
    blob = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(blob)

    for where, want, sets in failures:
        print(f"notes_unanchored: {where}: {want} note(s), markers {sets}")
    for line in report:
        print(line)
    print(f"{n_days} days, {len(preface)} preface paragraphs, {len(names)} names, {len(table)} table lines, "
          f"{sum(1 for r in register if r.get('kind') != 'heading')} register entries, "
          f"{meta['word_count_de']} words de / {meta['word_count_en']} en -> {OUT}")


if __name__ == "__main__":
    main()
