#!/usr/bin/env python3
"""Parse the Württemberg liturgical calendar (Anlage zum Perikopengesetz, 2019) from the PDF.

Source: docs/german/sources/wuerttemberg-amtsblatt/kabl-44146.pdf -- Amtsblatt der Evangelischen
Landeskirche in Württemberg, Bd. 68 Nr. 20, 30 August 2019, printed pp. 445-492 (PDF page 1 =
printed 445). The annex "Anhang zu Artikel 2 Nummer 8 / Anlage zum Perikopengesetz /
Liturgischer Kalender" runs from the lower right of p. 449 to the end of p. 479.

Everything is read from the PDF text layer with PyMuPDF (fitz); nothing is typed by hand.

Layout facts the parser relies on (all measured from the text layer, see the report):
  * two columns; the left column starts at x=56.7 on odd printed pages and x=85.0 on even ones,
    the right column 241.3 pt further right;
  * inside a column: labels ("Wochenspruch:", "I", "W", ...), day names (bold), theme titles
    (italic) and rubrics start at offset 0; field values start at offset ~72; the colour and the
    Wochenspruch reference are right-aligned (offset > 80);
  * running heads (page number, "Bd. 68", "Nr. 20", "30. August 2019") sit at y < 45.

Usage:
  python3 tools/parse_wuerttemberg.py            # writes sources/german/wuerttemberg-2019.json
  python3 tools/parse_wuerttemberg.py --compare  # also prints the comparison with OGTL_DAYS
"""

import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "docs/german/sources/wuerttemberg-amtsblatt/kabl-44146.pdf"
OUT = ROOT / "sources/german/wuerttemberg-2019.json"

FIRST_PRINTED = 445          # PDF page 1
ANNEX_START = (449, 1)       # printed page, column
ANNEX_LAST_PAGE = 479
COL_SHIFT = 241.3
VALUE_OFF = 60               # value column is at ~72
RIGHT_OFF = 80               # right-aligned colour / reference

SECTION_HEADINGS = {
    "Anhang zu Artikel 2 Nummer 8:", "Anlage zum Perikopengesetz", "Liturgischer Kalender",
    "Sonntage und kirchliche Feiertage", "Allgemein begangene Tage", "Besondere Gedenktage",
    "Weitere Tage", "Weitere kirchliche Tage", "Weitere weltliche Tage",
}
COLOUR_RE = re.compile(r"^(violett|weiß|grün|rot|schwarz)\b.*$")

LABELS = [  # printed label (without colon) -> field
    (r"(Wochen|Tages)spruch", "spruch"),
    (r"(Wochen|Tages)lied(er)?", "lieder"),
    (r"(Wochen|Tages)n?psalm", "psalm"),        # "Tagesnpsalm" is printed once (Karsamstag)
    (r"Württembergische Reihe \(W\)", "W"),
    (r"VI|IV|V|III|II|I|W", "reihe"),
]


def segtext(segs):
    """Concatenate the spans of one line; a space only where the PDF leaves a real gap
    (kerned words are split into spans, e.g. "violet" + "t")."""
    out, prev = "", None
    for sg in segs:
        if prev is not None and sg["x"] - prev["x1"] > 1.5 and not out.endswith((" ", "\t")) \
                and not sg["text"].startswith((" ", "\t")):
            out += " "
        out += sg["text"]
        prev = sg
    return out


def clean(t: str) -> str:
    t = t.replace("\t", " ").replace("\xa0", " ")
    return unicodedata.normalize("NFC", t)


# --------------------------------------------------------------------------------------------
# 1. text layer -> ordered lines of (page, col, y, segments)
# --------------------------------------------------------------------------------------------

def read_lines(pdf=PDF):
    doc = fitz.open(pdf)
    out = []
    for i in range(ANNEX_START[0] - FIRST_PRINTED, ANNEX_LAST_PAGE - FIRST_PRINTED + 1):
        page = FIRST_PRINTED + i
        left = 56.69 if page % 2 == 1 else 85.04
        spans = []
        for b in doc[i].get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for s in ln["spans"]:
                    if not s["text"].replace("\t", "").strip():
                        continue
                    y = s["bbox"][1]
                    if y < 45:                       # running head
                        continue
                    x = s["bbox"][0]
                    col = 0 if x < left + 236 else 1
                    style = "B" if "Bold" in s["font"] else ("I" if "Ital" in s["font"] else "")
                    spans.append(dict(col=col, y=y, x=x - left - col * COL_SHIFT,
                                      x1=s["bbox"][2] - left - col * COL_SHIFT,
                                      style=style, text=s["text"]))
        for col in (0, 1):
            if (page, col) < ANNEX_START:
                continue
            if (page, col) == ANNEX_START:            # the law's text above "Anhang zu ..."
                cs_all = [s for s in spans if s["col"] == col]
                start_y = min(s["y"] for s in cs_all if s["text"].startswith("Anhang zu Artikel"))
                spans = [s for s in spans if s["col"] != col or s["y"] >= start_y - 1]
            cs = sorted((s for s in spans if s["col"] == col), key=lambda s: s["y"])
            groups = []
            for s in cs:                              # merge spans whose tops differ by < 2.5 pt
                if groups and abs(groups[-1][0]["y"] - s["y"]) < 2.5:
                    groups[-1].append(s)
                else:
                    groups.append([s])
            for g in groups:
                g.sort(key=lambda s: s["x"])
                out.append(dict(page=page, col=col, y=round(min(s["y"] for s in g), 1), segs=g))
    return out


# --------------------------------------------------------------------------------------------
# 2. joining wrapped lines
# --------------------------------------------------------------------------------------------

def join_prose(parts):
    """Join wrapped prose lines; undo end-of-line hyphenation (incl. soft hyphens)."""
    out = ""
    for raw in parts:
        t = clean(raw)
        if not out:
            out = t.strip()
            continue
        prev = out.rstrip()
        nxt = t.strip()
        if prev.endswith("\xad"):
            out = prev[:-1] + nxt
        elif re.search(r"[A-Za-zäöüß]-$", prev) and nxt[:1].islower():
            out = prev[:-1] + nxt                     # "Erzmär- / tyrers" -> "Erzmärtyrers"
        elif prev.endswith("-") and nxt[:1].isupper() and re.search(r"[A-Za-zäöüß]-$", prev):
            out = prev + nxt                          # "AT- / Lesungen" (keep the hyphen)
        else:
            out = prev + " " + nxt
    return re.sub(r"\s+", " ", out.replace("\xad", "")).strip()


def join_ref(parts):
    """Join a Bible reference that wraps: no space unless the PDF has one at the line end."""
    out = ""
    for raw in parts:
        t = clean(raw).replace("\xad", "")
        if not out:
            out = t
            continue
        if out != out.rstrip() or out.rstrip().endswith(";"):
            out = out.rstrip() + " " + t.strip()
        else:
            out = out + t.strip()
    return re.sub(r"\s+", " ", out).strip()


def join_note(lines):
    """A rubric paragraph: lines joined as prose; a line that ends short without a trailing
    space and is followed by a capitalised/numbered line (list items, sub-headings) keeps
    its line break, and "– " bullets start a new line."""
    chunks, cur = [], []
    for ln in lines:
        txt = ln["text"]
        bullet = clean(txt).strip().startswith("– ")
        if cur and (bullet or (not cur[-1]["text"].endswith((" ", "\t", "-", "\xad"))
                               and cur[-1]["x1"] < 160
                               and re.match(r"[A-ZÄÖÜ0-9–]", clean(txt).strip()))):
            chunks.append(cur)
            cur = []
        cur.append(ln)
    if cur:
        chunks.append(cur)
    return "\n".join(join_prose([c["text"] for c in ch]) for ch in chunks)


# --------------------------------------------------------------------------------------------
# 3. state machine
# --------------------------------------------------------------------------------------------

def label_of(text):
    t = clean(text).strip().rstrip(":").strip()
    for pat, field in LABELS:
        if re.fullmatch(pat, t):
            return field, t
    return None, None


def parse(lines):
    days, general = [], []
    day = None
    heading = None              # current section heading
    field = None                # (kind, key) currently receiving continuation lines
    buf = defaultdict(list)     # raw parts per field key
    note_lines = []             # lines of the current rubric paragraph
    note_owner = None
    motto = None
    prev_line = None
    pending_w = False

    def flush_note():
        nonlocal note_lines, note_owner
        if note_lines:
            text = join_note(note_lines)
            if note_owner is None:
                general.append(dict(page=note_lines[0]["page"], heading=heading, text=text))
            else:
                note_owner["notes"].append(text)
        note_lines, note_owner = [], None

    def finish_day():
        nonlocal day, buf, motto
        flush_note()
        if day is None:
            return
        if motto:
            day["motto"] = dict(label=motto["label"], source=motto["source"],
                                text=join_prose(motto["text"]))
        if "spruch" in buf and "spruch_ref" not in buf and len(buf["spruch"]) == 1 and \
                re.fullmatch(r"(?:[1-5]\. )?[A-ZÄÖÜ][a-zäöü]+ \d+,[\d.,a-z\-–]+", clean(buf["spruch"][0]).strip()):
            # 30 Nov (Andreas): "Tagesspruch:  Jesaja 52,7" -- only the reference is printed
            buf["spruch_ref"] = buf.pop("spruch")
            day["other"].append("Tagesspruch printed as reference only (no verse text)")
        for key, parts in buf.items():
            if key == "spruch":
                day["wochenspruch_text"] = join_prose(parts)
            elif key == "spruch_ref":
                day["wochenspruch_ref"] = join_ref(parts)
            elif key == "lieder":
                day["wochenlieder_raw"] = join_prose(parts)
                day["wochenlieder"] = split_hymns(day["wochenlieder_raw"])
            elif key == "psalm":
                day["wochenpsalm"] = join_prose(parts)
            elif key == "W":
                day["w"] = join_ref(parts)
            elif key in ("I", "II", "III", "IV", "V", "VI"):
                day["reihen"][key] = join_ref(parts)
            elif key == "name":
                pass
        day["name"] = join_prose(day.pop("_name_parts"))
        days.append(day)
        day, buf, motto = None, defaultdict(list), None

    for ln in lines:
        segs = ln["segs"]
        first = segs[0]
        ftext = clean(first["text"]).strip()
        new_par = prev_line is None or prev_line["col"] != ln["col"] or prev_line["page"] != ln["page"] \
            or ln["y"] - prev_line["y"] > 16
        right = [s for s in segs if s["x"] > RIGHT_OFF]
        left = [s for s in segs if s["x"] <= RIGHT_OFF]

        # --- bold: section heading or day name ---------------------------------------------
        if first["style"] == "B" and (first["x"] < 5 or ftext in SECTION_HEADINGS):
            name_text = clean(segtext(left)).strip()
            if name_text in SECTION_HEADINGS:
                finish_day()
                heading = name_text
                field = None
            elif day is not None and field == ("name",) and not new_par:
                day["_name_parts"].append(segtext(left))
            else:
                finish_day()
                day = dict(name=None, _name_parts=[segtext(left)],
                           page=ln["page"], section=heading, farbe=None, title=None,
                           wochenspruch_text=None, wochenspruch_ref=None, wochenlieder=[],
                           wochenpsalm=None, reihen={}, w=None, notes=[], labels={}, other=[])
                field = ("name",)
            if right and day is not None:
                c = clean(segtext(right)).strip()
                if COLOUR_RE.match(c):
                    day["farbe"] = c
                else:
                    day["other"].append(c)
            prev_line = ln
            continue

        # --- right-aligned only: colour (in the header) or the Wochenspruch reference --------
        if not left and right:
            c = clean(segtext(right)).strip()
            if day is not None and day["title"] is None and not buf and COLOUR_RE.match(c):
                day["farbe"] = c
            elif day is not None and field and field[0] == "spruch":
                buf["spruch_ref"].append(segtext(right))
                field = ("spruch_ref",)
            else:
                raise ValueError(f"unplaced right-aligned text {c!r} p.{ln['page']}")
            prev_line = ln
            continue

        # --- italic at offset 0: theme title or the Latin-name motto -------------------------
        if first["style"] == "I" and first["x"] < 5:
            flush_note()
            if ftext.endswith(":"):
                motto = dict(label=ftext, source=clean(segtext(segs[1:])).strip(),
                             text=[])
                field = ("motto",)
            else:
                if day["title"] is not None:
                    raise ValueError(f"second title {ftext!r} p.{ln['page']}")
                day["title"] = ftext
                field = ("title",)
            prev_line = ln
            continue

        # Okuli/Judika/Rogate/Exaudi: the "nach Psalm ..." span sits 1 pt above the italic label
        if any(s["style"] == "I" for s in segs) and first["x"] > 5:
            ital = [s for s in segs if s["style"] == "I"][0]
            rest = [s for s in segs if s is not ital]
            motto = dict(label=clean(ital["text"]).strip(),
                         source=clean(segtext(rest)).strip(), text=[])
            field = ("motto",)
            prev_line = ln
            continue

        # --- labelled field at offset 0 ------------------------------------------------------
        kind, printed = (label_of(first["text"]) if first["x"] < 5 else (None, None))
        if kind:
            flush_note()
            value_parts = [s["text"] for s in segs[1:]]
            if kind == "W":
                pending_w = True
                day["labels"]["W"] = printed
                field = ("W",)
            elif kind == "reihe":
                key = printed
                field = (key,)
                if key == "W":
                    day["labels"].setdefault("W", "W")
            else:
                key = kind
                day["labels"][kind] = printed
                field = (key,)
            if value_parts:
                buf[field[0]].append(" ".join(value_parts))
            prev_line = ln
            continue

        # --- value continuation (offset ~72) -------------------------------------------------
        if first["x"] > VALUE_OFF and first["x"] <= RIGHT_OFF:
            if field is None or field[0] in ("name", "title", "motto"):
                raise ValueError(f"orphan value {ftext!r} p.{ln['page']}")
            if field[0] == "spruch_ref":
                raise ValueError(f"text after reference {ftext!r} p.{ln['page']}")
            buf[field[0]].append(segtext(segs))
            prev_line = ln
            continue

        # --- plain text at offset 0 (or a bullet continuation at ~11): rubric / motto text ----
        if first["x"] < 30 and first["style"] == "":
            if field == ("motto",):
                motto["text"].append(segtext(segs))
            elif field == ("name",) and ftext.startswith("("):
                # "(70 Tage vor Ostern)" under Septuagesimä / Sexagesimä, colour to the right
                day["other"].append(clean(segtext(left)).strip())
                if right:
                    day["farbe"] = clean(segtext(right)).strip()
            else:
                owner = day
                # notes before a day's first field belong to that day; a paragraph after the
                # day's texts (none occur in this source) would be reported as general.
                continues = (note_lines and not new_par) or (
                    note_lines and (prev_line["col"] != ln["col"] or prev_line["page"] != ln["page"])
                    and not join_note(note_lines).rstrip().endswith((".", ":", "!", "?")))
                if not continues:
                    flush_note()
                    note_owner = owner
                note_lines.append(dict(text=segtext(segs), x1=segs[-1]["x1"],
                                       page=ln["page"]))
                field = ("note",)
            prev_line = ln
            continue

        raise ValueError(f"unclassified line p.{ln['page']} col {ln['col']} y {ln['y']}: "
                         f"{[(round(s['x']), s['style'], s['text']) for s in segs]}")

    finish_day()
    return days, general


HYMN_RE = re.compile(r"\s*(.*?)\s*\(((?:EG|Wwdl\+?|KuS|NL|HuT|freiTöne)[^()]*)\)\s*(?:oder\s*)?")


def split_hymns(raw):
    out, pos = [], 0
    for m in HYMN_RE.finditer(raw):
        if m.start() != pos:
            break
        out.append(dict(title=m.group(1), number=m.group(2)))
        pos = m.end()
    if pos != len(raw):
        out.append(dict(title=raw[pos:].strip(), number=None, unparsed=True))
    return out


# --------------------------------------------------------------------------------------------
# 4. the rest of the issue (what follows the calendar)
# --------------------------------------------------------------------------------------------

def later_contents(pdf=PDF):
    """Bold headings after the calendar (pp. 480-492): the issue's other publications."""
    doc = fitz.open(pdf)
    items, last = [], None
    for i in range(ANNEX_LAST_PAGE + 1 - FIRST_PRINTED, len(doc)):
        page = FIRST_PRINTED + i
        lines = []
        for b in doc[i].get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                sp = [s for s in ln["spans"] if s["text"].strip()]
                if sp and all("Bold" in s["font"] for s in sp) and sp[0]["size"] > 10.5:
                    lines.append((sp[0]["bbox"][0] > 300, ln["bbox"][1], clean("".join(s["text"] for s in sp)).strip()))
        for col, y, t in sorted(lines):
            if last and last[0] == (page, col) and y - last[1] < 20:
                items[-1]["text"] = join_prose([items[-1]["text"], t])
            else:
                items.append(dict(page=page, text=t))
            last = ((page, col), y)
    return items


def law_text(pdf=PDF):
    """Articles 1 and 2 of the amending law (pp. 447-448): the rules that govern the calendar
    (Feiertagsordnung § 1, Perikopengesetz §§ 1-7). Paragraphs as printed, lines joined."""
    doc = fitz.open(pdf)
    paras, cur, prev = [], [], None
    active = False
    for page in (447, 448):
        left = 56.69 if page % 2 == 1 else 85.04
        lines = []
        for b in doc[page - FIRST_PRINTED].get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                sp = [s for s in ln["spans"] if s["text"].replace("\t", "").strip()]
                if not sp or ln["bbox"][1] < 45:
                    continue
                col = 0 if sp[0]["bbox"][0] < left + 236 else 1
                lines.append((col, round(ln["bbox"][1], 1), "".join(s["text"] for s in sp)))
        for col, y, t in sorted(lines):
            tt = clean(t).strip()
            if tt == "Artikel 1":
                active = True
            if tt == "Artikel 3":
                active = False
            if not active:
                continue
            if prev and (prev[0] != (page, col) or y - prev[1] > 16) and cur:
                if not (prev[0] != (page, col) and not join_prose(cur).endswith((".", ":", ";", "“"))):
                    paras.append(join_prose(cur))
                    cur = []
            cur.append(t)
            prev = ((page, col), y)
    if cur:
        paras.append(join_prose(cur))
    return paras


def main():
    lines = read_lines()
    days, general = parse(lines)
    for d in days:
        if not d["other"]:
            d["other"] = []
    data = dict(
        source=dict(
            file="docs/german/sources/wuerttemberg-amtsblatt/kabl-44146.pdf",
            title="Amtsblatt der Evangelischen Landeskirche in Württemberg, Bd. 68 Nr. 20, "
                  "30. August 2019, Anhang zu Artikel 2 Nummer 8: Anlage zum Perikopengesetz – "
                  "Liturgischer Kalender",
            pages="449-479",
            extracted_by="tools/parse_wuerttemberg.py (PyMuPDF text layer)",
        ),
        field_notes=dict(
            farbe="liturgical colour as printed (right-aligned next to the day name)",
            wochenspruch_text="Wochenspruch or Tagesspruch text (see labels.spruch for which)",
            wochenlieder="list of {title, number} as printed; wochenlieder_raw = joined text",
            wochenpsalm="Wochenpsalm/Tagespsalm as printed, incl. hymnal number and 'oder' alternative",
            reihen="sermon texts I-VI as printed",
            w="Württembergische Reihe (W) as printed; null if none",
            motto="for Sundays with Latin names: the italic name label, its source and the text",
            section="annex sub-heading under which the day is printed",
            no_texts="true for a record that prints no texts: the headings that introduce the two "
                     "propria of the 10th Sunday after Trinity and of the Last Sunday of the church "
                     "year, and the 3 July cross-reference for St Thomas",
            labels="the field labels exactly as printed for this day",
        ),
        general_notes=general,
        general_notes_comment="The annex prints no rubric outside a day entry: every rubric sits under "
                              "a day heading (see days[].notes, incl. the no_texts headings of the "
                              "10th Sunday after Trinity and of the Last Sunday of the church year). "
                              "The general rules are in the law itself: see law_articles_1_2.",
        law_articles_1_2=law_text(),
        beilagen_comment="Art. 2 Nr. 8 says Anlage 1 'mit den Beilagen 1 bis 4' receives the version of "
                         "the Anhang; the Anhang printed here (pp. 449-479) contains only the "
                         "'Liturgischer Kalender'. No Beilagen are printed in this issue; pp. 480-492 "
                         "hold other enactments (later_contents).",
        later_contents=later_contents(),
        days=days,
    )
    for d in days:
        d["no_texts"] = not d["reihen"] and d["wochenspruch_text"] is None
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(days)} day records, {sum(1 for d in days if d['w'])} with W, "
          f"{len(general)} general notes -> {OUT.relative_to(ROOT)}")
    if "--compare" in sys.argv:
        compare(days)


# --------------------------------------------------------------------------------------------
# 5. comparison with OGTL_DAYS (normalised copies only; stored text is never altered)
# --------------------------------------------------------------------------------------------

FULL = {
    "Mose": None, "Josua": "Jos", "Richter": "Ri", "Rut": "Rut", "Samuel": "Sam", "Könige": "Kön",
    "Chronik": "Chr", "Esra": "Esr", "Nehemia": "Neh", "Ester": "Est", "Hiob": "Hiob",
    "Psalm": "Ps", "Psalmen": "Ps", "Sprüche": "Spr", "Prediger Salomo": "Pred", "Prediger": "Pred",
    "Hoheslied": "Hld", "Jesaja": "Jes", "Jeremia": "Jer", "Klagelieder": "Klgl",
    "Hesekiel": "Hes", "Daniel": "Dan", "Hosea": "Hos", "Joel": "Joel", "Amos": "Am",
    "Obadja": "Obd", "Jona": "Jona", "Micha": "Mi", "Nahum": "Nah", "Habakuk": "Hab",
    "Zefanja": "Zef", "Haggai": "Hag", "Sacharja": "Sach", "Maleachi": "Mal",
    "Matthäus": "Mt", "Markus": "Mk", "Lukas": "Lk", "Johannes": "Joh",
    "Apostelgeschichte": "Apg", "Römer": "Röm", "Korinther": "Kor", "Galater": "Gal",
    "Epheser": "Eph", "Philipper": "Phil", "Kolosser": "Kol", "Thessalonicher": "Thess",
    "Timotheus": "Tim", "Titus": "Tit", "Philemon": "Phlm", "Hebräer": "Hebr",
    "Jakobus": "Jak", "Petrus": "Petr", "Judas": "Jud", "Offenbarung": "Offb",
    "Ex": "2. Mose", "Mi": "Mi", "Am": "Am", "Dan": "Dan", "Ez": "Hes", "Sir": "Sir",
}


def norm_ref(r):
    """Comparison key: book abbreviation, dashes, spaces, '.' next to brackets."""
    if r is None:
        return None
    s = r.replace("–", "-").replace("—", "-").replace("\xa0", " ")
    s = re.sub(r"\s*\[\+\]", "", s)

    def book(m):
        num, name = m.group(1), m.group(2)
        ab = FULL.get(name, name)
        if name == "Mose":
            return f"{num}Mose"
        if name == "Ex":
            return "2Mose"
        return f"{num or ''}{ab}"
    s = s.replace("Offenbarung an Johannes", "Offenbarung").replace("Jesus Sirach", "Sir")
    s = re.sub(r"(?:(\d)\.\s*)?(Prediger Salomo|[A-ZÄÖÜ][a-zäöü]+)(?=\s*[\d(])", book, s)
    s = re.sub(r"\s+", "", s)
    s = s.replace(".(", "(").replace(".)", ")")
    s = re.sub(r"\.$", "", s)
    s = re.sub(r"\b(Ps\d+),1-\d+$", r"\1", s)      # "Ps 24,1-10" == whole psalm in OGTL style
    return s


OGTL_MAP = {  # Württemberg printed name -> OGTL key (only where the names differ)
    "1. Sonntag nach dem Christfest": "1-sonntag-nach-christfest",
    "2. Sonntag nach dem Christfest": "2-sonntag-nach-christfest",
    "Epiphanias (Erscheinungsfest)": "epiphanias",
    "Septuagesimä (3. Sonntag vor der Passionszeit)": "septuagesimae",
    "Sexagesimä (2. Sonntag vor der Passionszeit)": "sexagesimae",
    "Estomihi (Sonntag vor der Passionszeit)": "estomihi",
    "Invokavit (1. Sonntag der Passionszeit)": "invokavit",
    "Reminiszere (2. Sonntag der Passionszeit)": "reminiszere",
    "Okuli (3. Sonntag der Passionszeit)": "okuli",
    "Lätare (4. Sonntag der Passionszeit)": "laetare",
    "Judika (5. Sonntag der Passionszeit)": "judika",
    "Palmsonntag (6. Sonntag der Passionszeit)": "palmsonntag",
    "Gründonnerstag (Tag der Einsetzung des Heiligen Abendmahles)": "gruendonnerstag",
    "Karfreitag (Tag der Kreuzigung des Herrn)": "karfreitag",
    "Karfreitag (Vesper)": "vesper-am-karfreitag",
    "Ostersonntag (Tag der Auferstehung des Herrn)": "ostersonntag",
    "Ostermontag (und Osterwoche)": "ostermontag",
    "Quasimodogeniti (1. Sonntag nach Ostern)": "quasimodogeniti",
    "Miserikordias Domini (2. Sonntag nach Ostern)": "miserikordias-domini",
    "Jubilate (3. Sonntag nach Ostern)": "jubilate",
    "Kantate (4. Sonntag nach Ostern)": "kantate",
    "Rogate (5. Sonntag nach Ostern)": "rogate",
    "Exaudi (6. Sonntag nach Ostern)": "exaudi",
    "Pfingstsonntag (Tag der Ausgießung des Heiligen Geistes)": "pfingstsonntag",
    "Pfingstmontag (und Pfingstwoche)": "pfingstmontag",
    "Trinitatis (Tag der Heiligen Dreifaltigkeit)": "trinitatis",
    "Israelsonntag: Kirche und Israel":
        "10-sonntag-nach-trinitatis-israelsonntag-kirche-und-israel",
    "Israelsonntag: Gedenktag der Zerstörung Jerusalems":
        "10-sonntag-nach-trinitatis-israelsonntag-gedenktag-der-zerstoerung-jerusalems",
    "Erntedankfest (Erster Sonntag im Oktober / Sonntag nach Michaelis)": "erntedank",
    "Gedenktag der Reformation (31. Oktober) / Reformationsfest": "reformationsfest",
    "Ewigkeitssonntag": "ewigkeitssonntag",
    "Totensonntag (Gedenktag der Entschlafenen)": "totensonntag",
    "25. Juni – Gedenktag des Augsburger Bekenntnisses": "gedenktag-des-augsburger-bekenntnisses",
    "Kirchweihfest": "kirchweih",
    "30. November – Tag des Apostels Andreas": "tag-des-apostels-andreas",
    "21. Dezember – Tag des Apostels Thomas": "tag-des-apostels-thomas",
    "26. Dezember – Tag des Erzmärtyrers Stephanus": "tag-des-erzmaertyrers-stephanus",
    "27. Dezember – Tag des Apostels und Evangelisten Johannes":
        "tag-des-apostels-und-evangelisten-johannes",
    "28. Dezember – Tag der unschuldigen Kinder": "tag-der-unschuldigen-kinder",
    "1. Januar – Tag der Beschneidung und Namengebung Jesu":
        "tag-der-beschneidung-und-namengebung-jesu",
    "25. Januar – Tag der Berufung des Apostels Paulus": "tag-der-berufung-des-apostels-paulus",
    "2. Februar – Tag der Darstellung Jesu im Tempel (Lichtmess)":
        "tag-der-darstellung-jesu-im-tempel-lichtmess",
    "24. Februar – Tag des Apostels Matthias": "tag-des-apostels-matthias",
    "25. März – Tag der Ankündigung der Geburt Jesu (Mariä Verkündigung)":
        "tag-der-ankuendigung-der-geburt-jesu-mariae-verkuendigung",
    "25. April – Tag des Evangelisten Markus": "tag-des-evangelisten-markus",
    "3. Mai – Tag der Apostel Philippus und Jakobus des Jüngeren":
        "tag-der-apostel-philippus-und-jakobus-des-juengeren",
    "24. Juni – Tag der Geburt Johannes des Täufers (Johannis)":
        "tag-der-geburt-johannes-des-taeufers-johannis",
    "29. Juni – Tag der Apostel Petrus und Paulus": "tag-der-apostel-petrus-und-paulus",
    "2. Juli – Tag des Besuchs Marias bei Elisabeth (Heimsuchung)":
        "tag-des-besuchs-marias-bei-elisabeth-heimsuchung",
    "3. Juli – Tag des Apostels Thomas": "tag-des-apostels-thomas",
    "22. Juli – Tag der Maria Magdalena": "tag-der-maria-magdalena",
    "25. Juli – Tag des Apostels Jakobus des Älteren": "tag-des-apostels-jakobus-des-aelteren",
    "24. August – Tag des Apostels Bartholomäus": "tag-des-apostels-bartholomaeus",
    "29. August – Tag der Enthauptung Johannes des Täufers":
        "tag-der-enthauptung-johannes-des-taeufers",
    "21. September – Tag des Apostels und Evangelisten Matthäus":
        "tag-des-apostels-und-evangelisten-matthaeus",
    "29. September – Tag des Erzengels Michael und aller Engel (Michaelis)":
        "tag-des-erzengels-michael-und-aller-engel-michaelis",
    "18. Oktober – Tag des Evangelisten Lukas": "tag-des-evangelisten-lukas",
    "28. Oktober – Tag der Apostel Simon und Judas": "tag-der-apostel-simon-und-judas",
    "1. November – Gedenktag der Heiligen (Allerheiligen)": "gedenktag-der-heiligen",
    "11. November – Martinstag (Bischof Martin von Tours)": "martinstag",
    "6. Dezember – Nikolaustag (Bischof Nikolaus von Myra)": "nikolaustag",
    "Aschermittwoch": "aschermittwoch",
    "27. Januar – Tag des Gedenkens an die Opfer des Nationalsozialismus":
        "tag-des-gedenkens-an-die-opfer-des-nationalsozialismus",
    "9. November – Tag des Gedenkens an die Novemberpogrome":
        "tag-des-gedenkens-an-die-novemberpogrome",
}


def loose_ref(r):
    """Second, looser key used only to label a difference as 'notation only': 'f' = next verse,
    'n.n+1' = 'n-n+1', 'oder' = ';', whole chapter = 'c,1-last'."""
    s = norm_ref(r)
    if s is None:
        return None
    s = s.replace("oder", ";")
    s = re.sub(r"(\d+)f\.?(?=$|[.;)(])", lambda m: f"{m.group(1)}-{int(m.group(1)) + 1}", s)
    s = re.sub(r"(?<![\d-])(\d+)([a-c]?)\.(\d+)(?![\d-])",
               lambda m: f"{m.group(1)}{m.group(2)}-{m.group(3)}"
               if int(m.group(3)) == int(m.group(1)) + 1 else m.group(0), s)
    return s


def whole_chapter_equal(a, b):
    """'Klagelieder 5' vs 'Klgl 5,1-22': one side names the whole chapter."""
    x, y = norm_ref(a) or "", norm_ref(b) or ""
    return bool(re.fullmatch(re.escape(x) + r",1-\d+", y) or re.fullmatch(re.escape(y) + r",1-\d+", x))


def ogtl_key(name, ogtl):
    if name in OGTL_MAP:
        return OGTL_MAP[name]
    for k, v in ogtl.items():
        if v["name"] == name:
            return k
    return None


def num_list(s):
    return re.findall(r"(EG|Wwdl\+?)\s*(\d+(?:\.\d+)?)", s or "")


def compare(days):
    sys.path.insert(0, str(ROOT))
    from liturgical_calendar.data.ogtl import OGTL_DAYS as ogtl
    used = set()
    print("\n== mapping")
    for d in days:
        if d.get("no_texts"):
            continue
        k = ogtl_key(d["name"], ogtl)
        d["_ogtl"] = k
        if k:
            used.add(k)
        else:
            print(f"  no OGTL counterpart: {d['name']} (p. {d['page']})")
    for k in ogtl:
        if k not in used:
            print(f"  OGTL day without Württemberg entry: {k} ({ogtl[k]['name']})")

    print("\n== series I-VI")
    agree = total = notation = 0
    for d in days:
        k = d.get("_ogtl")
        if not k:
            continue
        o = ogtl[k]
        for r in ("I", "II", "III", "IV", "V", "VI"):
            a, b = d["reihen"].get(r), o["reihen"].get(r)
            if a is None and b is None:
                continue
            total += 1
            if norm_ref(a) == norm_ref(b):
                agree += 1
            elif loose_ref(a) == loose_ref(b) or whole_chapter_equal(a, b):
                notation += 1
                print(f"  NOTATION p.{d['page']} {d['name']} {r}: W={a!r}  OGTL={b!r}")
            else:
                print(f"  DIFF     p.{d['page']} {d['name']} {r}: W={a!r}  OGTL={b!r}")
    print(f"  identical after normalisation {agree}/{total}; notation-only {notation}")

    print("\n== colour")
    for d in days:
        k = d.get("_ogtl")
        if k and (d["farbe"] or "").lower() != (ogtl[k]["farbe"] or "").lower():
            print(f"  p.{d['page']} {d['name']}: W={d['farbe']!r} OGTL={ogtl[k]['farbe']!r}")
    print("\n== Wochenspruch reference")
    for d in days:
        k = d.get("_ogtl")
        if k and norm_ref(d["wochenspruch_ref"]) != norm_ref(ogtl[k]["wochenspruch"]):
            print(f"  p.{d['page']} {d['name']}: W={d['wochenspruch_ref']!r} OGTL={ogtl[k]['wochenspruch']!r}")
    print("\n== Wochenlieder numbers")
    for d in days:
        k = d.get("_ogtl")
        if not k:
            continue
        a = [h["number"] for h in d["wochenlieder"]]
        b = ogtl[k]["wochenlied"] or []
        bn = [x.split(":")[0].strip() for x in b]
        if [re.sub(r"\s+", " ", x or "") for x in a] != bn:
            print(f"  p.{d['page']} {d['name']}: W={a} OGTL={bn}")
    print("\n== psalm (number only; W prints the hymnal psalm, OGTL the reading psalm)")
    for d in days:
        k = d.get("_ogtl")
        if not k:
            continue
        a = re.findall(r"Psalm (\d+)", d["wochenpsalm"] or "")
        b = re.findall(r"Ps\s*(\d+)", ogtl[k]["psalm"] or "")
        if a[:1] != b[:1]:
            print(f"  p.{d['page']} {d['name']}: W={d['wochenpsalm']!r} OGTL={ogtl[k]['psalm']!r}")


if __name__ == "__main__":
    main()
