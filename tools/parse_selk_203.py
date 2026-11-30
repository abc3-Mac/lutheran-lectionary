#!/usr/bin/env python3
"""Parse SELK Sondersynode 2018 paper 203 (readings table) by word position.

Columns: day/label | ELKG | Revision 2017 (EKD OGTL) | SELK Sonderregelung | Begründung.
Usage: parse_selk_203.py <pdf> <out.json>     (needs poppler's pdftotext)
Nothing is typed by hand: every value comes from the PDF's own text layer.
"""
import json, re, subprocess, sys
from collections import defaultdict

LABELS = {"AT": "ot", "Epistel": "ep", "Evangelium": "go"}
COLS = ["elkg", "rev2017", "selk", "reason"]


def words(pdf):
    out = subprocess.run(["pdftotext", "-tsv", pdf, "-"], capture_output=True, text=True, check=True).stdout
    pages = defaultdict(list)
    for line in out.splitlines()[1:]:
        f = line.split("\t")
        if len(f) < 12 or f[0] != "5":
            continue
        pages[int(f[1])].append((float(f[6]), float(f[7]), f[11]))
    return pages


def lines_of(ws):
    """Group words into visual lines (y within 3 pt), each sorted by x."""
    ws = sorted(ws, key=lambda w: (w[1], w[0]))
    lines, cur, cy = [], [], None
    for x, y, t in ws:
        if cy is None or abs(y - cy) > 3.0:
            if cur:
                lines.append((cy, sorted(cur)))
            cur, cy = [], y
        cur.append((x, t))
    if cur:
        lines.append((cy, sorted(cur)))
    return lines


def join(parts):
    s = " ".join(parts)
    s = re.sub(r"(\d)- (\d)", r"\1-\2", s)          # "13,8- 12" -> "13,8-12"
    s = re.sub(r"([a-zäöüß])- ([a-zäöüß])", r"\1\2", s)  # hyphenated German words
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse(pdf):
    pages = words(pdf)
    days, day, row = [], None, None
    pending_head, pre, last_y, last_page = [], [], 0.0, 0
    head_note, note_active = {k: [] for k in COLS}, False
    for pno in sorted(pages):
        ls = lines_of(pages[pno])
        hdr = [(y, l) for y, l in ls if any(t == "Sonntag/Text" for _, t in l)]
        if not hdr:
            continue  # title page
        hy, hl = hdr[0]
        xs = {t: x for x, t in hl}
        # header words on the same line: Sonntag/Text, ELKG, Revision, Sonderrege-, Begründung/
        cx = [xs["ELKG"], xs["Revision"], xs["Sonderrege-"], xs["Begründung/"]]
        bounds = [cx[0] - 6, cx[1] - 6, cx[2] - 6, cx[3] - 6]
        # header block ends at the line holding "2017)" in the Sonderregelung column
        end = max(y for y, l in ls if y >= hy and y < hy + 120 and any(t in ("2017)", "2017") for _, t in l))
        for y, l in ls:
            if y <= end + 1:
                continue
            cells = [[], [], [], [], []]
            for x, t in l:
                c = 0
                for i, b in enumerate(bounds):
                    if x >= b:
                        c = i + 1
                cells[c].append(t)
            c0 = " ".join(cells[0])
            if c0 in LABELS:
                if pending_head:
                    day = {"name": join(pending_head), "page": pno,
                           "note": {k: join(v) for k, v in head_note.items() if v}, "rows": {}}
                    days.append(day)
                    pending_head, head_note, note_active = [], {k: [] for k in COLS}, False
                row = {k: [] for k in COLS}
                key = LABELS[c0]
                if key in day["rows"]:
                    raise SystemExit(f"duplicate {c0} in {day['name']} p{pno}")
                day["rows"][key] = row
                for pre_cells in pre:      # cell text that began above its label line
                    for i, k in enumerate(COLS):
                        row[k].extend(pre_cells[i + 1])
                pre = []
            elif c0:
                if pre:
                    raise SystemExit(f"text before heading p{pno} y{y}: {pre}")
                pending_head.append(c0)
                row = None
                if any(cells[1:]):         # a ruling about the day itself
                    note_active = True
                    for i, k in enumerate(COLS):
                        head_note[k].extend(cells[i + 1])
                last_y, last_page = y, pno
                continue
            elif note_active and pending_head and last_page == pno and y - last_y <= 17.5:
                for i, k in enumerate(COLS):
                    head_note[k].extend(cells[i + 1])
                last_y, last_page = y, pno
                continue
            elif row is None or (last_page == pno and y - last_y > 17.5):
                pre.append(cells)          # belongs to the next label
                last_y, last_page = y, pno
                continue
            for i, k in enumerate(COLS):
                row[k].extend(cells[i + 1])
            last_y, last_page = y, pno
    for d in days:
        for r in d["rows"].values():
            for k in COLS:
                r[k] = join(r[k])
    return days


if __name__ == "__main__":
    days = parse(sys.argv[1])
    json.dump(days, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
    n = sum(len(d["rows"]) for d in days)
    print(f"{len(days)} days, {n} reading rows, {sum(1 for d in days for r in d['rows'].values() if r['selk'])} SELK special rulings")
