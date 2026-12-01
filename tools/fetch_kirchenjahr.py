#!/usr/bin/env python3
"""Fetch the reference fields of each day page on kirchenjahr-evangelisch.de (one request every 3 s).

Keeps only citations (Bible references, hymn numbers and titles, day name, colour) -- none of the
site's prose. Used to cross-check sources/german/selk-2018-203.json and to supply what paper 203
lacks: Wochenspruch reference, psalm, Wochenlied, Hallelujavers, sermon series I-VI.
Usage: fetch_kirchenjahr.py <home.html> <out.json>
"""
import html, json, re, sys, time, urllib.request

UA = "Mozilla/5.0 (research; lectionary reference check)"
BASE = "https://kirchenjahr-evangelisch.de"
SKIP = {"andachten", "datenschutz", "einstellungen", "impressum", "kirchenjahr", "kontakt", "material", "wp-json"}


def text_of(page):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
    return [l.strip() for l in t.split("\n") if l.strip()]


def after(lines, label, start=0, n=1):
    for i in range(start, len(lines)):
        if lines[i] == label:
            return lines[i + 1:i + 1 + n], i
    return [], -1


def extract(page):
    L = text_of(page)
    d = {}
    m = re.search(r"<title>(.*?)</title>", page, re.S)
    d["title"] = html.unescape(m.group(1)).strip() if m else ""
    for key, label in (("farbe", "Liturgische Farbe"), ("name", "Name des Feiertags"), ("festzeit", "Festzeit")):
        v, _ = after(L, label)
        d[key] = v[0] if v else ""
    v, i = after(L, "Wochenspruch", n=3)
    d["spruch_ref"] = next((x for x in v if re.match(r"^(\d\. )?[A-ZÄÖÜ][a-zäöü]+ \d", x)), "")
    v, i = after(L, "Wochenpsalm")
    d["psalm"] = v[0] if v else ""
    lied, j = [], -1
    for k, x in enumerate(L):
        if x == "Wochenlied":
            j = k
            break
    if j >= 0:
        for x in L[j + 1:j + 8]:
            if x == "©":  # the site marks a copyrighted hymn; the next line may be a second hymn
                continue
            if re.match(r"^EG(\.?E)? ?\d+", x):
                lied.append(re.sub(r"^EGE ", "EG.E ", x))  # the site writes "EGE" on four Sundays
            else:
                break
    d["lied"] = lied
    for key, label in (("eingangspsalm", "Eingangspsalm:"), ("ot", "AT-Lesung:"), ("ep", "Epistel:"),
                       ("go", "Evangelium:"), ("halleluja", "Hallelujavers:")):
        v, _ = after(L, label)
        d[key] = v[0] if v else ""
    reihen = {}
    for r in ("I", "II", "III", "IV", "V", "VI"):
        for k, x in enumerate(L):
            if x.startswith(f"Perikopenreihe {r}") and (x == f"Perikopenreihe {r}" or x.startswith(f"Perikopenreihe {r},")):
                reihen[r] = L[k + 1]
                break
    d["reihen"] = reihen
    return d


def main(home, out):
    s = open(home).read()
    slugs = sorted({m for m in re.findall(r'href="(?:https://kirchenjahr-evangelisch\.de)?/([a-z0-9\-]+)/(?:\d{4}/)?"', s)} - SKIP)
    res = {}
    for n, slug in enumerate(slugs):
        url = f"{BASE}/{slug}/"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            page = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
            res[slug] = extract(page)
            res[slug]["url"] = url
        except Exception as e:  # noqa: BLE001
            res[slug] = {"error": str(e), "url": url}
        print(n + 1, len(slugs), slug, res[slug].get("go", res[slug].get("error")), flush=True)
        json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
        time.sleep(3)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
