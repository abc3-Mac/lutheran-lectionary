#!/usr/bin/env python3
"""Generate liturgical_calendar/data/ogtl.py from the two German sources.

  sources/german/selk-2018-203.json           SELK synod paper 203 (tools/parse_selk_203.py):
                                              Revision 2017 readings + SELK exceptions, 108 days
  sources/german/kirchenjahr-evangelisch.json kirchenjahr-evangelisch.de reference fields
                                              (tools/fetch_kirchenjahr.py, fetch_kirchenjahr_dates.py)

Nothing liturgical is typed here. This file only says which paper-203 row is which site page
(KEYS) and how to spell colours/seasons in the app's English vocabulary. Where the two sources
disagree on a reading the site's form wins (paper 203 has typos); every disagreement is written
into the generated table (`source_diffs`) and printed.
Usage: gen_ogtl.py [repo-root]
"""
import json, os, re, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from liturgical_calendar.german_refs import alternatives, is_reference  # noqa: E402

PAPER = os.path.join(ROOT, "sources/german/selk-2018-203.json")
SITE = os.path.join(ROOT, "sources/german/kirchenjahr-evangelisch.json")
OUT = os.path.join(ROOT, "liturgical_calendar/data/ogtl.py")

# paper-203 day name -> (key, site slug or None). The key is the site slug, or one built the
# same way for the three days the site has no page for.
KEYS = [
    ("1. Advent", "1-advent"), ("2. Advent", "2-advent"), ("3. Advent", "3-advent"), ("4. Advent", "4-advent"),
    ("Christvesper", "christvesper"), ("Christnacht", "christnacht"),
    ("Christfest I", "christfest-i"), ("Christfest II", "christfest-ii"),
    ("1. So. n. dem Christfest", "1-sonntag-nach-christfest"), ("Altjahrsabend", "altjahrsabend"),
    ("Neujahrstag", "neujahrstag"), ("2. So. n. d. Christfest", "2-sonntag-nach-christfest"),
    ("Epiphanias", "epiphanias"), ("1. So. n. Epiphanias", "1-sonntag-nach-epiphanias"),
    ("2. So. n. Epiphanias", "2-sonntag-nach-epiphanias"), ("3. So. n. Epiphanias", "3-sonntag-nach-epiphanias"),
    ("Letzter So. n. Epiphanias", "letzter-sonntag-nach-epiphanias"),
    ("5. So. v. d. Passionszeit/ ehem. 5. So. n. Epiphanias", "5-sonntag-vor-der-passionszeit"),
    ("4. So. v. d. Passionszeit/ ehem. 4. So. n. Epiphanias", "4-sonntag-vor-der-passionszeit"),
    ("Septuagesimae", "septuagesimae"), ("Sexagesimae", "sexagesimae"), ("Estomihi", "estomihi"),
    ("Aschermittwoch", "aschermittwoch"), ("Invokavit", "invokavit"), ("Reminiszere", "reminiszere"),
    ("Okuli", "okuli"), ("Lätare", "laetare"), ("Judika", "judika"), ("Palmarum", "palmsonntag"),
    ("Gründonnerstag", "gruendonnerstag"), ("Karfreitag", "karfreitag"),
    ("Karfreitag Vesper", "vesper-am-karfreitag"), ("Karsamstag", "karsamstag"), ("Osternacht", "osternacht"),
    ("Ostersonntag", "ostersonntag"), ("Ostermontag", "ostermontag"), ("Quasimodogeniti", "quasimodogeniti"),
    ("Miserikordias Domini", "miserikordias-domini"), ("Jubilate", "jubilate"), ("Kantate", "kantate"),
    ("Rogate", "rogate"), ("Christi Himmelfahrt", "christi-himmelfahrt"), ("Exaudi", "exaudi"),
    ("Pfingstsonntag", "pfingstsonntag"), ("Pfingstmontag", "pfingstmontag"), ("Trinitatis", "trinitatis"),
] + [(f"{n}. So. n. Trinitatis", f"{n}-sonntag-nach-trinitatis") for n in range(1, 10)] + [
    ("10. So. n. Trinitatis: Kirche und Israel", "10-sonntag-nach-trinitatis-israelsonntag-kirche-und-israel"),
    ("10. So. n. Trinitatis: Zerstörung Jerusalems",
     "10-sonntag-nach-trinitatis-israelsonntag-gedenktag-der-zerstoerung-jerusalems"),
] + [(f"{n}. So. n. Trinitatis", f"{n}-sonntag-nach-trinitatis") for n in range(11, 25)] + [
    ("Drittletzter So. im Kirchenj.", "drittletzter-sonntag-des-kirchenjahres"),
    ("Vorletzter So. im Kirchenj.", "vorletzter-sonntag-des-kirchenjahres"),
    ("Bußund Bettag", "buss-und-bettag"), ("Ewigkeitssonntag", "ewigkeitssonntag"),
    ("Gedenktag der Entschlafenen", "totensonntag"),
    ("1. Januar: Tag der Beschneidung und Namensgebung Jesu", "tag-der-beschneidung-und-namengebung-jesu"),
    ("25. Januar: Tag der Berufung des Apostels Paulus", "tag-der-berufung-des-apostels-paulus"),
    ("27. Januar: Tag des Gedenkens an die Opfer des Nationalsozialismus",
     "tag-des-gedenkens-an-die-opfer-des-nationalsozialismus"),
    ("2. Februar: Tag der Darstellung des Herrn im Tempel (Lichtmess)", "tag-der-darstellung-jesu-im-tempel-lichtmess"),
    ("24. Februar: Tag des Apostels Matthias", "tag-des-apostels-matthias"),
    ("25. März: Tag der Ankündigung der Geburt des Herrn (Mariä Verkündigung)",
     "tag-der-ankuendigung-der-geburt-jesu-mariae-verkuendigung"),
    ("25. April: Tag des Evangelisten Markus", "tag-des-evangelisten-markus"),
    ("3. Mai: Tag der Apostel Philippus und Jakobus des Jüngeren", "tag-der-apostel-philippus-und-jakobus-des-juengeren"),
    ("24. Juni: Tag der Geburt Johannes des Täufers (Johannis)", "tag-der-geburt-johannes-des-taeufers-johannis"),
    ("25. Juni: Gedenktag der Augsburgischen Konfession", "gedenktag-des-augsburger-bekenntnisses"),
    ("29. Juni: Tag der Apostel Petrus und Paulus", "tag-der-apostel-petrus-und-paulus"),
    ("2. Juli: Tag des Besuchs Marias bei Elisabeth (Heimsuchung)", "tag-des-besuchs-marias-bei-elisabeth-heimsuchung"),
    ("3. Juli oder 21. Dezember: Tag des Apostels Thomas", "tag-des-apostels-thomas"),
    ("22. Juli: Tag der Maria Magdalena", "tag-der-maria-magdalena"),
    ("25. Juli: Tag des Apostels Jakobus d.Ä.", "tag-des-apostels-jakobus-des-aelteren"),
    ("24. August: Tag des Apostels Bartholomäus", "tag-des-apostels-bartholomaeus"),
    ("29. August: Tag der Enthauptung Johannes des Täufers", "tag-der-enthauptung-johannes-des-taeufers"),
    ("21. September: Tag des Apostels und Evangelisten Matthäus", "tag-des-apostels-und-evangelisten-matthaeus"),
    ("29. September: Tag des Erzengels Michael und aller Engel (Michaelis)",
     "tag-des-erzengels-michael-und-aller-engel-michaelis"),
    ("Erster Sonntag im Oktober - Erntedankfest", "erntedank"),
    ("18. Oktober: Tag des Evangelisten Lukas", "tag-des-evangelisten-lukas"),
    ("28. Oktober: Tag der Apostel Simon und Judas", "tag-der-apostel-simon-und-judas"),
    ("31. Oktober: Gedenktag der Reformation (Reformationsfest)", "reformationsfest"),
    ("1. November: Gedenktag der Heiligen", "gedenktag-der-heiligen"),
    ("9. November: Tag des Gedenkens an die Novemberpogro me", "tag-des-gedenkens-an-die-novemberpogrome"),
    ("11. November: Martinstag (Bischof Martin von Tours)", "martinstag"),
    ("30. November: Tag des Apostels Andreas", "tag-des-apostels-andreas"),
    ("6. Dezember: Nikolaustag (Bischof Nikolaus von Myra)", "nikolaustag"),
    ("26. Dezember: Tag des Erzmärtyrers Stephanus", "tag-des-erzmaertyrers-stephanus"),
    ("27. Dezember: Tag des Apostels und Evangelisten Johannes", "tag-des-apostels-und-evangelisten-johannes"),
    ("28. Dezember: Tag der unschuldigen Kinder", "tag-der-unschuldigen-kinder"),
    ("Kirchweih", "kirchweih"),
]

# The two days with no page on the site get colour and season from their neighbour in the
# same group (an inference, flagged as `inherited_from` in the table and in the report).
INHERIT = {"5-sonntag-vor-der-passionszeit": "4-sonntag-vor-der-passionszeit",
           "24-sonntag-nach-trinitatis": "23-sonntag-nach-trinitatis"}

COLOR = {"Violett": "Purple", "Weiß": "White", "Grün": "Green", "Rot": "Red", "Schwarz": "Black"}
SEASON = {"Adventszeit": "Advent", "Weihnachtszeit": "Christmas", "Epiphaniaszeit": "Epiphany",
          "Vor-Passion": "Pre-Lent", "Passionszeit": "Lent", "Österliche Freudenzeit": "Easter",
          "Trinitatiszeit": "Trinity", "Ende des Kirchenjahres": "End of the Church Year"}
MONTHS = {m: i + 1 for i, m in enumerate(["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
                                          "August", "September", "Oktober", "November", "Dezember"])}
ABBR = [(r"\bSo\.", "Sonntag"), (r"\bv\. d\.", "vor der"), (r"\bn\. d\.", "nach dem"), (r"\bn\.", "nach"),
        (r"\bim Kirchenj\.", "des Kirchenjahres")]


def norm(ref):
    return re.sub(r"\s+", "", ref.replace("–", "-")).rstrip(".")


def fixed_dates(paper_name):
    """'3. Juli oder 21. Dezember: ...' -> ['07-03', '12-21'] (dates printed in the paper's day name)."""
    head = paper_name.split(":")[0]
    return [f"{MONTHS[m]:02d}-{int(d):02d}" for d, m in re.findall(r"(\d+)\. (" + "|".join(MONTHS) + r")\b", head)]


def paper_display_name(paper_name):
    name = paper_name.split("/")[0].strip()
    if ":" in name and fixed_dates(name):
        name = name.split(":", 1)[1].strip()
    for pat, rep in ABBR:
        name = re.sub(pat, rep, name)
    return name


def build():
    paper = json.load(open(PAPER))
    site = json.load(open(SITE))
    by_name = {d["name"]: d for d in paper}
    assert len(paper) == 108 and len(KEYS) == 108 and set(by_name) == {n for n, _ in KEYS}
    table, diffs, selk_count = {}, [], {"replacement": 0, "note": 0, "day_note": 0}
    for order, (pname, key) in enumerate(KEYS):
        p = by_name[pname]
        s = site.get(key)
        single = s is None          # paper 203 only: no page on kirchenjahr-evangelisch.de
        e = {"order": order, "paper_name": pname, "site_slug": key if s else None, "single_source": single}
        e["name"] = (s.get("title") if s else "") or paper_display_name(pname)
        e["fixed"] = fixed_dates(pname)
        src_s = s or site.get(INHERIT.get(key, ""))
        e["inherited_from"] = INHERIT.get(key) if s is None else None
        farbe = src_s.get("farbe") if src_s else ""
        e["farbe"] = farbe or None
        e["color"] = COLOR.get(farbe) if farbe else None
        fz = src_s.get("festzeit") if src_s else ""
        e["festzeit"] = fz or None
        e["season"] = SEASON.get(fz) if fz else None
        readings, src = {}, {}
        for k in ("ot", "ep", "go"):
            pr = p["rows"].get(k, {}).get("rev2017", "")
            sr = (s or {}).get(k, "")
            readings[k] = sr or pr or None
            if sr and pr and norm(sr) != norm(pr):
                diffs.append((key, k, pr, sr))
                src[k] = {"paper": pr, "site": sr}
        e["readings"] = readings
        e["source_diffs"] = src
        e["psalm"] = (s or {}).get("psalm") or None
        e["wochenspruch"] = (s or {}).get("spruch_ref") or None
        e["wochenlied"] = list((s or {}).get("lied") or [])
        e["halleluja"] = (s or {}).get("halleluja") or None
        e["reihen"] = dict((s or {}).get("reihen") or {})
        selk = {}
        for k in ("ot", "ep", "go"):
            row = p["rows"].get(k)
            if row and row["selk"]:
                is_ref = is_reference(row["selk"])
                # The paper's stated reasons are NOT carried into the public data (owner's decision,
                # 30 Nov 2026): only the ruling itself.
                selk[k] = {"text": row["selk"], "replacement": is_ref,
                           "alternatives": alternatives(row["selk"]) if is_ref else []}
                selk_count["replacement" if is_ref else "note"] += 1
        e["selk"] = selk
        note = p.get("note") or {}
        if note.get("selk"):
            e["selk_note"] = {"text": note["selk"]}
            e["selk_name"] = paper_display_name(pname)
            selk_count["day_note"] += 1
        else:
            e["selk_note"] = None
            e["selk_name"] = None
        table[key] = e
    return table, diffs, selk_count


HEADER = '''"""GENERATED by tools/gen_ogtl.py -- do not edit by hand.

German lectionary: "Ordnung gottesdienstlicher Texte und Lieder" (EKD/VELKD/UEK, in force since
1st Sunday in Advent 2018) and its reception by the SELK.

Sources:
  sources/german/selk-2018-203.json            SELK Sondersynode 2018, paper 203 (Revision 2017
                                               readings, SELK exceptions)
  sources/german/kirchenjahr-evangelisch.json  kirchenjahr-evangelisch.de (VELKD/ELKB/Nordkirche):
                                               day name, colour, season, Wochenspruch reference,
                                               psalm, Wochenlied, Hallelujavers, Predigtreihen I-VI

References are kept in the sources' German notation (see liturgical_calendar/german_refs.py).
Only references, hymn numbers/titles, names and colours are stored -- no verse texts.
"""

'''


def main():
    table, diffs, cnt = build()
    with open(OUT, "w") as f:
        f.write(HEADER)
        f.write(f"SELK_RULINGS = {cnt!r}\n\n")
        f.write("OGTL_DAYS = {\n")
        for key, e in table.items():
            f.write(f"    {key!r}: {e!r},\n")
        f.write("}\n")
    print(f"{len(table)} days, {sum(e['single_source'] for e in table.values())} single-source; SELK {cnt}")
    for d in diffs:
        print("diff", d)


if __name__ == "__main__":
    main()
