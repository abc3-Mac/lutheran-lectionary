#!/usr/bin/env python3
"""Generate liturgical_calendar/data/wue.py: the German order as Württemberg enacted it.

  sources/german/wuerttemberg-2019.json   Amtsblatt der Evangelischen Landeskirche in Württemberg 68
                                          (2019) Nr. 20, pp. 449-479, read by tools/parse_wuerttemberg.py
  liturgical_calendar/data/ogtl.py        the OGTL table (tools/gen_ogtl.py), for the comparison

Nothing liturgical is typed here. This file only says
  * which printed day is which OGTL day (OGTL_MAP, read from tools/parse_wuerttemberg.py),
  * the keys of the five printed days OGTL lacks (NEW_KEYS),
  * the misprint corrections for W references (W_CORRECTIONS, printed form -> corrected form),
  * how the printed colours are spelled in the app's vocabulary (gen_ogtl.COLOR).

Rules ("let the documents speak"): readings, psalm reference, Hallelujavers, Wochenspruch reference
and the sermon series I-VI stay as in OGTL for days OGTL has; every disagreement of the printed
I-VI and Wochenspruch with OGTL is written into `wue_source_diffs` (not displayed). Württemberg's
own material is: the W text, the theme title, the colour, the Wochenlieder and the Wochenpsalm (with
hymnal numbers), the rubrics (verbatim), and complete records for the five days OGTL lacks.
Usage: gen_wue.py [repo-root]
"""
import ast
import json
import os
import re
import sys

ROOT = (sys.argv[1] if __name__ == "__main__" and len(sys.argv) > 1
        else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from liturgical_calendar.german_refs import alternatives, site_form, to_english  # noqa: E402
from liturgical_calendar.data.ogtl import OGTL_DAYS  # noqa: E402
from gen_ogtl import COLOR, MONTHS  # noqa: E402

SRC = os.path.join(ROOT, "sources/german/wuerttemberg-2019.json")
PARSER = os.path.join(ROOT, "tools/parse_wuerttemberg.py")
OUT = os.path.join(ROOT, "liturgical_calendar/data/wue.py")

# Printed name -> OGTL key, where the names differ: the parser's own table (read, not imported, so
# this generator does not need PyMuPDF). Days whose printed name equals the OGTL name map by name.
def _ogtl_map():
    tree = ast.parse(open(PARSER, encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "OGTL_MAP" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("OGTL_MAP not found in tools/parse_wuerttemberg.py")


OGTL_MAP = _ogtl_map()

# The printed days OGTL has no counterpart for: key, built like the OGTL keys (slug of the name).
NEW_KEYS = {
    "Karfreitag (Andacht zur Todesstunde Jesu)": "karfreitag-andacht-zur-todesstunde-jesu",
    "Konfirmation": "konfirmation",
    "14. Februar – Valentinstag": "valentinstag",
    "1. Mai – Tag der Arbeit – Bitttag um gesegnete Arbeit": "tag-der-arbeit-bitttag-um-gesegnete-arbeit",
    "3. Oktober – Tag der deutschen Einheit": "tag-der-deutschen-einheit",
}
# How each new day is placed in the calendar (german.py reads this; the dates come from the names).
NEW_ROLES = {
    "karfreitag-andacht-zur-todesstunde-jesu": "service:karfreitag",   # a further service on Good Friday
    "konfirmation": "undated",                                          # no date: propers table only
    "valentinstag": "lesser", "tag-der-arbeit-bitttag-um-gesegnete-arbeit": "lesser",
    "tag-der-deutschen-einheit": "lesser",
}

# W references that cannot be valid as printed: printed form -> (corrected form, printed page).
# Only references whose verse range runs backwards (or is otherwise impossible) are corrected here;
# the printed form stays in the data (`w`), the corrected one is `w_corrected`.
W_CORRECTIONS = {
    # 21. Sonntag nach Trinitatis: "26-17" runs backwards; the pericope is 1 Cor 12,12-27.
    "1. Korinther 12,12-14.(15-25.)26-17": ("1. Korinther 12,12-14.(15-25.)26-27", 468),
}

REIHEN = ("I", "II", "III", "IV", "V", "VI")


def _key(name):
    if name in NEW_KEYS:
        return NEW_KEYS[name]
    if name in OGTL_MAP:
        return OGTL_MAP[name]
    for k, v in OGTL_DAYS.items():
        if v["name"] == name:
            return k
    raise SystemExit(f"no key for printed day {name!r}")


def _color(farbe):
    """'schwarz (oder violett)' -> 'Black', 'grün oder violett' -> 'Green': the first colour named."""
    if not farbe:
        return None
    first = re.split(r"[\s(]", farbe.strip(), maxsplit=1)[0]
    c = COLOR.get(first.capitalize())
    if c is None:
        raise SystemExit(f"unknown colour {farbe!r}")
    return c


def _backwards_range(ref):
    """True when a same-chapter verse range runs backwards ('26-17')."""
    for part in ref.split(";"):
        spec = part.split(",", 1)[1] if "," in part else ""
        for a, b in re.findall(r"(?<![\d,])(\d+)[a-c]?[-–](\d+)(?![\d,])", spec):
            if int(b) < int(a):
                return True
    return False


def _hymnal_items(printed):
    """'Psalm 24 (EG 712)' / 'Psalm 88 (Wwdl+ 88) oder Jona 2 (Wwdl+ 922)' -> [{title, number}]."""
    items = []
    for alt in alternatives(printed or ""):
        m = re.fullmatch(r"(.+?)\s*\(([^()]+)\)", alt)
        items.append({"title": m.group(1), "number": m.group(2)} if m else {"title": alt, "number": None})
    return items


def _line(item):
    """Same form as the OGTL Wochenlied lines: 'EG 4: Nun komm, der Heiden Heiland'."""
    return f"{item['number']}: {item['title']}" if item.get("number") else item["title"]


def _cmp(ref):
    """Comparison key (notation-free): the English reference without spaces."""
    if not ref:
        return None
    ref = re.sub(r"\s*\[\+\]", "", ref)            # OGTL's editorial "[+]" marker
    s = site_form(ref) or ref
    en = [to_english(a) for a in alternatives(s)]
    if all(en):
        return " oder ".join(e.replace(" ", "") for e in en)
    return re.sub(r"\s+", "", s)


def _fixed(name):
    head = name.split(" – ")[0]
    m = re.fullmatch(r"(\d+)\. (" + "|".join(MONTHS) + r")", head)
    return [f"{MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"] if m else []


def _display_name(name):
    """A new day's name without its printed date ('14. Februar – Valentinstag' -> 'Valentinstag')."""
    return name.split(" – ", 1)[1] if _fixed(name) else name


def build():
    src = json.load(open(SRC, encoding="utf-8"))
    days = [d for d in src["days"] if not d.get("no_texts")]
    table, w_count, corrections, colour_diffs = {}, 0, [], []
    prev_order = -1.0
    new_n = 0
    for d in days:
        key = _key(d["name"])
        o = OGTL_DAYS.get(key)
        e = {
            "wue_name": d["name"], "page": d["page"], "section": d["section"],
            "title": d["title"], "farbe": d["farbe"], "color": _color(d["farbe"]),
        }
        # --- W text --------------------------------------------------------------------
        w = d.get("w")
        e["w"] = w
        e["w_corrected"] = None
        if w:
            w_count += 1
            fixed = w
            if w in W_CORRECTIONS:
                fixed, page = W_CORRECTIONS[w]
                e["w_corrected"] = {"printed": w, "corrected": fixed, "page": page}
                corrections.append((key, w, fixed, page))
            if _backwards_range(fixed):
                raise SystemExit(f"W reference cannot be valid as printed, add a correction: {w!r} ({key})")
            e["w_ref"] = site_form(fixed)
            if not e["w_ref"] or not all(to_english(a) for a in alternatives(e["w_ref"])):
                raise SystemExit(f"W reference does not map: {w!r} ({key})")
        else:
            e["w_ref"] = None
        # --- hymns, psalm, rubrics -------------------------------------------------------
        e["wochenlied"] = [_line(h) for h in d["wochenlieder"]]
        e["wochenlieder"] = [dict(h) for h in d["wochenlieder"]]
        e["wochenpsalm_printed"] = d["wochenpsalm"]
        e["wue_wochenpsalm"] = [_line(i) for i in _hymnal_items(d["wochenpsalm"])]
        e["spruch_printed"] = d["wochenspruch_ref"]
        e["labels"] = dict(d.get("labels") or {})
        e["notes"] = list(d["notes"])
        # --- comparison with OGTL (recorded, not displayed) ------------------------------
        diffs = {}
        if o is not None:
            for r in REIHEN:
                a, b = d["reihen"].get(r), o["reihen"].get(r)
                if (a or b) and _cmp(a) != _cmp(b):
                    diffs[r] = {"wue": a, "ogtl": b}
            if _cmp(d["wochenspruch_ref"]) != _cmp(o["wochenspruch"]):
                diffs["wochenspruch"] = {"wue": d["wochenspruch_ref"], "ogtl": o["wochenspruch"]}
            if e["color"] != o["color"]:
                colour_diffs.append((key, d["farbe"], o["farbe"]))
            prev_order = float(o["order"])
            e["wue_only"] = False
        else:
            # --- a day OGTL lacks: a complete record from the Amtsblatt ------------------
            new_n += 1
            role = NEW_ROLES[key]
            e.update({
                "wue_only": True, "role": role,
                "order": prev_order + 0.1 * new_n if role.startswith("service") else 200.0 + new_n,
                "paper_name": None, "site_slug": None, "single_source": False, "inherited_from": None,
                "name": _display_name(d["name"]), "fixed": _fixed(d["name"]),
                "festzeit": None, "season": None,
                "readings": {"ot": None, "ep": None, "go": None},   # the Amtsblatt prints no readings
                "source_diffs": {}, "psalm": None, "halleluja": None,
                "wochenspruch": site_form(d["wochenspruch_ref"]) or d["wochenspruch_ref"],
                "reihen": {r: (site_form(v) or v) for r, v in d["reihen"].items()},
                "reihen_printed": dict(d["reihen"]),
                "selk": {}, "selk_note": None, "selk_name": None,
            })
        e["wue_source_diffs"] = diffs
        table[key] = e
    assert w_count == 76, w_count
    assert {k for k, v in table.items() if not v["wue_only"]} == set(OGTL_DAYS), "every OGTL day mapped"
    return table, corrections, colour_diffs


HEADER = '''"""GENERATED by tools/gen_wue.py -- do not edit by hand.

The German order (OGTL 2018) as the Evangelische Landeskirche in Württemberg enacted it:
Amtsblatt der Evangelischen Landeskirche in Württemberg 68 (2019), Nr. 20 (30 August 2019),
pp. 449-479, "Anlage zum Perikopengesetz - Liturgischer Kalender".
Source data: sources/german/wuerttemberg-2019.json (tools/parse_wuerttemberg.py).

One record per day: Württemberg's own material (W text, theme title, colour, Wochenlieder,
Wochenpsalm, rubrics) for the OGTL days, overlaid on OGTL_DAYS at run time; complete records for
the days OGTL lacks (`wue_only`). `wue_source_diffs` records where the printed I-VI and Wochenspruch
differ from OGTL (OGTL's form is used). References, hymn numbers/titles, names, colours and the
printed rubrics only -- no verse texts.
"""

'''


def main():
    table, corrections, colour_diffs = build()
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(HEADER)
        f.write(f"W_CORRECTIONS = {[{'day': k, 'printed': p, 'corrected': c, 'page': pg} for k, p, c, pg in corrections]!r}\n\n")
        f.write("WUE_DAYS = {\n")
        for key, e in table.items():
            f.write(f"    {key!r}: {e!r},\n")
        f.write("}\n")
    n_diff = sum(len([k for k in e["wue_source_diffs"] if k in REIHEN]) for e in table.values())
    print(f"{len(table)} days ({sum(e['wue_only'] for e in table.values())} Württemberg only), "
          f"{sum(1 for e in table.values() if e['w'])} W texts, {len(corrections)} corrections, "
          f"{n_diff} I-VI differences recorded")
    for c in colour_diffs:
        print("colour", c)
    for c in corrections:
        print("corrected", c)


if __name__ == "__main__":
    main()
