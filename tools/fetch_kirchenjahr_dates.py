#!/usr/bin/env python3
"""Collect slug -> date for every dated day page on kirchenjahr-evangelisch.de (one request every 3 s).

The site has one page per day and church year: /<slug>/ is the current church year, /<slug>/<year>/
(year = the civil year of that occurrence) the following ones. Each page's "Steckbrief" carries a
"Datum" and marks one Perikopenreihe as "aktuelle Reihe" with the year's Predigttext. These dates are
the goldens the German calendar rules in liturgical_calendar/german.py must reproduce.

Also probes slugs for the lesser feasts that paper 203 has and the cached site extract lacks, and
records their reference fields (fetch_kirchenjahr.extract -- references only, none of the prose).

Usage: fetch_kirchenjahr_dates.py <repo-root> [cache-dir]
Writes sources/german/kirchenjahr-dates.json and extends sources/german/kirchenjahr-evangelisch.json.
"""
import json, os, re, sys, time, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_kirchenjahr import BASE, UA, extract, text_of  # noqa: E402

YEARS = ("", "2027", "2028", "2029")
# 2030 pages for the Epiphany time: the year shape (1st Sunday after Epiphanias on 13 January,
# Septuagesimae on 17 February) that 2027-2029 do not show.
EXTRA_YEARS = {s: ("2030",) for s in ("1-sonntag-nach-epiphanias", "2-sonntag-nach-epiphanias",
                                       "3-sonntag-nach-epiphanias", "letzter-sonntag-nach-epiphanias",
                                       "4-sonntag-vor-der-passionszeit", "septuagesimae")}

# Lesser feasts listed on /weitere-feste-und-gedenktage/ (2026-11-30) that the 80-day extract lacks.
LESSER = [
    "tag-der-beschneidung-und-namengebung-jesu", "tag-der-berufung-des-apostels-paulus",
    "tag-des-gedenkens-an-die-opfer-des-nationalsozialismus", "tag-der-darstellung-jesu-im-tempel-lichtmess",
    "tag-des-apostels-matthias", "tag-der-ankuendigung-der-geburt-jesu-mariae-verkuendigung",
    "tag-des-evangelisten-markus", "tag-der-apostel-philippus-und-jakobus-des-juengeren",
    "gedenktag-des-augsburger-bekenntnisses", "tag-der-apostel-petrus-und-paulus",
    "tag-des-besuchs-marias-bei-elisabeth-heimsuchung", "tag-des-apostels-thomas", "tag-der-maria-magdalena",
    "tag-des-apostels-jakobus-des-aelteren", "tag-des-apostels-bartholomaeus",
    "tag-der-enthauptung-johannes-des-taeufers", "tag-des-apostels-und-evangelisten-matthaeus",
    "tag-des-evangelisten-lukas", "tag-der-apostel-simon-und-judas", "gedenktag-der-heiligen",
    "tag-des-gedenkens-an-die-novemberpogrome", "tag-des-apostels-andreas", "tag-des-erzmaertyrers-stephanus",
    "tag-des-apostels-und-evangelisten-johannes", "tag-der-unschuldigen-kinder",
]
# Guesses for the three paper-203 days with no link anywhere on the site.
PROBES = ["5-sonntag-vor-der-passionszeit", "24-sonntag-nach-trinitatis", "kirchweih", "kirchweihfest",
          "tag-der-kirchweihe", "kirchweihtag", "gedenktag-der-kirchweihe"]


def get(url, cache, key):
    path = os.path.join(cache, key + ".html") if cache else None
    if path and os.path.exists(path):
        meta = json.load(open(path + ".json"))
        return open(path).read(), meta["final"], meta["status"]
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        r = urllib.request.urlopen(req, timeout=30)
        page, final, status = r.read().decode("utf-8", "replace"), r.geturl(), r.status
    except urllib.error.HTTPError as e:
        page, final, status = "", url, e.code
    time.sleep(3)
    if path:
        open(path, "w").write(page)
        json.dump({"final": final, "status": status}, open(path + ".json", "w"))
    return page, final, status


def dated(page):
    L = text_of(page)
    d = {}
    for i, x in enumerate(L):
        if x == "Datum" and i + 1 < len(L) and re.match(r"^\d\d\.\d\d\.\d{4}$", L[i + 1]):
            dd, mm, yy = L[i + 1].split(".")
            d["date"] = f"{yy}-{mm}-{dd}"
            break
    for i, x in enumerate(L):
        m = re.match(r"^Perikopenreihe (I|II|III|IV|V|VI), aktuelle Reihe$", x)
        if m:
            d["reihe"] = m.group(1)
            d["predigttext"] = L[i + 1]
            break
    m = re.search(r"<title>(.*?)</title>", page, re.S)
    d["title"] = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
    return d


def main(root, cache=None):
    if cache:
        os.makedirs(cache, exist_ok=True)
    ref_path = os.path.join(root, "sources/german/kirchenjahr-evangelisch.json")
    out_path = os.path.join(root, "sources/german/kirchenjahr-dates.json")
    refs = json.load(open(ref_path))
    slugs = list(dict.fromkeys(sorted(refs) + LESSER + PROBES))
    res = json.load(open(out_path)) if os.path.exists(out_path) else {}
    for n, slug in enumerate(slugs):
        for y in YEARS + EXTRA_YEARS.get(slug, ()):
            if slug in PROBES and y:
                if not res.get(slug, {}).get("", {}).get("date"):
                    continue           # probe only the current year of a guessed slug
            url = f"{BASE}/{slug}/" + (f"{y}/" if y else "")
            page, final, status = get(url, cache, f"{slug}_{y or 'cur'}")
            entry = {"url": url, "status": status}
            if final != url:
                entry["final"] = final
            if status == 200 and page:
                entry.update(dated(page))
                # a lesser feast has a Datum; Kirchweih (no fixed day) has a page without one
                if not y and slug not in refs and ("date" in entry or slug in PROBES):
                    refs[slug] = dict(extract(page), url=url, added_by="fetch_kirchenjahr_dates.py")
            res.setdefault(slug, {})[y] = entry
            print(n + 1, len(slugs), slug, y or "cur", status, entry.get("date"), entry.get("reihe"), flush=True)
        json.dump(res, open(out_path, "w"), ensure_ascii=False, indent=1, sort_keys=True)
        json.dump(refs, open(ref_path, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
