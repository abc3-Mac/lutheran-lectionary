#!/usr/bin/env python3
"""Join the proofread page transcriptions of the 1888 Kirchen-Gesangbuch Passion harmony into a reading text.

Input: sources/german/kirchen-gesangbuch-1888/transcription/p469..p476.checked.txt (one line per printed
line; "## " headings; lines starting with two spaces open a paragraph; [[header/signature]] lines), and
the same pages as pNNN.fraktur.txt, in which the long s (ſ) is marked where the page prints one.
Output: passionsharmonie.txt (paragraphs, end-of-line hyphens closed up), a list of the joins made, and
passionsharmonie-fraktur.txt (the same text with ſ, for the Fraktur display only).
"""
import pathlib
import re

D = pathlib.Path(__file__).resolve().parent.parent / "sources/german/kirchen-gesangbuch-1888"


def build(kind, out_name):
    paras, joins, title = [], [], []
    cur = None
    for p in range(469, 477):
        for raw in (D / f"transcription/p{p}.{kind}.txt").read_text(encoding="utf-8").splitlines():
            if not raw.strip() or raw.startswith("[["):
                continue
            if raw.startswith("## "):
                if cur is not None:
                    paras.append(cur)
                    cur = None
                h = raw[3:].strip()
                if "Lection" in h:
                    paras.append("## " + h)
                else:
                    title.append(h)
                continue
            new_para = raw.startswith("  ")
            line = raw.strip()
            if new_para or cur is None:
                if cur is not None:
                    paras.append(cur)
                cur = line
            elif cur.endswith("-"):
                joins.append(f"p{p}: {cur.rsplit(' ', 1)[-1]}|{line.split(' ', 1)[0]}")
                cur = cur[:-1] + line
            else:
                cur = cur + " " + line
    if cur is not None:
        paras.append(cur)
    # The reading text carries no doubt marks: the three [?] in the page files are worn umlaut dots on
    # words that can only be read one way (see NOTES.md); the page files keep the marks.
    paras = [re.sub(r" ?\[\?\]", "", x) for x in paras]
    out = ["# " + " ".join(title), ""]
    for x in paras:
        out += [x, ""]
    (D / out_name).write_text("\n".join(out), encoding="utf-8")
    if kind == "checked":
        (D / "passionsharmonie-joins.txt").write_text("\n".join(joins) + "\n", encoding="utf-8")
    words = sum(len(x.split()) for x in paras if not x.startswith("## "))
    print(f"{kind}:", len([x for x in paras if x.startswith('## ')]), "Lectionen;", len(paras), "blocks;",
          words, "words;", len(joins), "hyphen joins")


build("checked", "passionsharmonie.txt")
build("fraktur", "passionsharmonie-fraktur.txt")
plain = (D / "passionsharmonie.txt").read_text(encoding="utf-8")
frak = (D / "passionsharmonie-fraktur.txt").read_text(encoding="utf-8")
assert frak.replace("ſ", "s") == plain, "the Fraktur text differs from the reading text in more than s/ſ"
print("long s:", frak.count("ſ"), "round s:", frak.count("s"))
