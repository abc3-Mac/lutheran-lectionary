"""
Liturgical Calendar Web Application — LCMS Lutheran Service Book
Flask web app with calendar view, date lookup, PDF export, and file naming.
"""

import os
import re
import sys
from datetime import date, datetime, timedelta
from functools import lru_cache
from flask import Flask, render_template, request, send_file, jsonify, abort, redirect
from markupsafe import Markup
import io

# When launched from inside a macOS .app bundle, __file__ is inside Resources/.
# Set the working directory to the folder containing app.py so that Flask can
# find templates/ and static/ via relative paths.
_HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(_HERE)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from liturgical_calendar.calculator import (LiturgicalCalendar, advent1_for_year, daily_readings, slot_readings,
                                             _sanctoral_feast_for_date as sanctoral_feast_for_date)
from liturgical_calendar.data.hymn_of_the_day import hymn_of_the_day
from liturgical_calendar.data.civil_holidays import civil_holidays_for
from liturgical_calendar.data.commemorations import commemoration_for_date, format_commemoration
from liturgical_calendar.utils import parse_readings, file_label, season_color_class, bg_url
from liturgical_calendar.german import (GERMAN_LECTIONARIES, LECTIONARY_LABELS, LECTIONARY_SUBTITLES,
                                        WUE_SOURCE, WUE_SOURCE_URL, WUE_W_LABEL, parse_german_readings,
                                        reihe_for, search_haystack, search_matches, weekday_name)
from liturgical_calendar.german_names import short_name as short_german_name
from liturgical_calendar.german_refs import to_english
from liturgical_calendar import daily_psalms as DP
from liturgical_calendar import martyrologium as MT

app = Flask(__name__, template_folder=os.path.join(_HERE, "templates"),
            static_folder=os.path.join(_HERE, "static"))
app.jinja_env.globals.update(
    enumerate=enumerate, bg_url=bg_url, format_commemoration=format_commemoration,
    german_labels=LECTIONARY_LABELS, german_reihe=reihe_for, german_ref=to_english,
    german_subtitles=LECTIONARY_SUBTITLES, wue_source=WUE_SOURCE, wue_source_url=WUE_SOURCE_URL,
    wue_w_label=WUE_W_LABEL, mt_render=MT.render_html,
)


def _read_version() -> str:
    """Running version string for the update banner / footer.

    Resolution order:
      1. APP_VERSION env var (set at Docker build time from the git tag).
      2. A VERSION file next to app.py (build-time fallback).
      3. "dev" when running from a source checkout with neither set.
    """
    env = os.environ.get("APP_VERSION", "").strip()
    if env:
        return env
    try:
        with open(os.path.join(_HERE, "VERSION"), "r", encoding="utf-8") as fh:
            v = fh.read().strip()
            if v:
                return v
    except OSError:
        pass
    return "dev"


APP_VERSION = _read_version()


@app.context_processor
def inject_version():
    return {"app_version": APP_VERSION}

# Umami analytics — injected via env vars so the tracking code never lives in the repo.
# Set UMAMI_SCRIPT_URL and UMAMI_WEBSITE_ID in your Docker/Portainer environment to enable.
_UMAMI_SCRIPT_URL = os.environ.get("UMAMI_SCRIPT_URL", "")
_UMAMI_WEBSITE_ID = os.environ.get("UMAMI_WEBSITE_ID", "")

@app.context_processor
def inject_umami():
    return {
        "umami_script_url": _UMAMI_SCRIPT_URL,
        "umami_website_id": _UMAMI_WEBSITE_ID,
    }

SERIES_CHOICES = [
    ("three_year", "Three-Year Series (A/B/C)"),
    ("one_year",   "One-Year (Historic) Series"),
]

# Every lectionary the selectors offer: the two LSB series plus the German orders.
ALL_SERIES_CHOICES = SERIES_CHOICES + [(k, LECTIONARY_LABELS[k]) for k in GERMAN_LECTIONARIES]

MIN_YEAR = 1583
MAX_YEAR = 2299


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@lru_cache(maxsize=64)
def get_calendar(advent_year: int) -> LiturgicalCalendar:
    """Cached calendar factory — building a church year is pure computation,
    so instances are shared across requests. all_events() returns fresh dicts
    each call, so callers may safely mutate the events they receive."""
    return LiturgicalCalendar(advent_year)


def _current_advent_year() -> int:
    """The church year in progress today, named by the year its Advent began."""
    today = date.today()
    return today.year if today >= advent1_for_year(today.year) else today.year - 1


def _build_year_choices():
    current = date.today().year
    years = []
    for y in range(MIN_YEAR, MAX_YEAR + 1):
        label = f"{y}–{y+1}"
        years.append((y, label))
    return years


def _events_for_display(cal: LiturgicalCalendar, lectionary: str, include_minor: bool):
    """Return calendar events enriched with display data."""
    events = cal.all_events(include_minor=include_minor, lectionary=lectionary)
    for ev in events:
        ev["color_class"] = season_color_class(ev.get("color", "Green"))
        ev["date_str"]    = ev["date"].strftime("%b %-d, %Y")
        ev["day_of_week"] = ev["date"].strftime("%A")
        readings_raw = ev.get("readings")
        if lectionary in GERMAN_LECTIONARIES:
            ev["readings_parsed"] = parse_german_readings(readings_raw)
            ev["hymn"] = ev.get("wochenlied")
            continue

        # One-Year series: readings come from one_year data
        if lectionary == "one_year":
            from liturgical_calendar.data.one_year import ONE_YEAR_SLOTS
            slot_data = ONE_YEAR_SLOTS.get(ev["slot"])
            if slot_data:
                readings_raw = slot_data.get("readings")

        ev["readings_parsed"] = parse_readings(readings_raw)
        ev["hymn"] = hymn_of_the_day(ev["slot"], lectionary, ev.get("series"))
    return events


def _sanctoral_rows(cal: LiturgicalCalendar, events: list[dict], lectionary: str,
                    include_minor: bool) -> list[dict]:
    """Rows for the saints' days and fixed feasts that all_events() leaves out (St. Stephen,
    St. John, ...), for the calendar list, its PDF and the search. LSB series only.

    Taken from lookup(), so that the list agrees with the day page. A feast already shown on its
    date, as a row or as the "or ..." name, is not repeated; one that is not minor stays when
    minor feasts are off. Same rules as ``includeSanctoral`` in the apps.
    """
    if lectionary in GERMAN_LECTIONARIES:
        return []
    by_date: dict[date, list[dict]] = {}
    for ev in events:
        by_date.setdefault(ev["date"], []).append(ev)

    rows = []
    d = cal.advent_1 - timedelta(days=1)
    while (d := d + timedelta(days=1)) < cal.next_advent_1:
        feast = sanctoral_feast_for_date(d.month, d.day, lectionary)
        if not feast or (feast.get("minor") and not include_minor):
            continue
        info = cal.lookup(d, lectionary=lectionary)
        if not info or not (info.get("minor_feast") or info["slot"] == feast["slot"]):
            continue
        same_day = by_date.get(d, [])
        if any(ev["slot"] == feast["slot"] or feast["name"] in (ev["name"], ev.get("alt_name"))
               for ev in same_day):
            continue
        if same_day:
            season = same_day[0]["season"]
        elif d >= cal.holy_trinity and info["season"] == "Pentecost":
            season = "Trinity" if lectionary == "one_year" else "Ordinary Time"
        else:
            season = info["season"]
        # as on the day page: All Saints' and St. Michael's, when they are the day itself, take the
        # one-year series' own readings
        readings = (feast.get("readings") if info.get("minor_feast")
                    else slot_readings(feast["slot"], cal.series, d, lectionary))
        rows.append({
            "date":            d,
            "slot":            feast["slot"],
            "name":            feast["name"],
            "season":          season,
            "color":           feast["color"],
            "color_class":     season_color_class(feast["color"]),
            "series":          cal.series,
            "is_sunday":       False,
            "is_feast":        bool(feast.get("feast")),
            "minor":           bool(feast.get("minor")),
            "is_sanctoral":    True,
            "readings":        readings,
            "readings_parsed": parse_readings(readings),
            "hymn":            hymn_of_the_day(feast["slot"], lectionary, cal.series),
            "date_str":        d.strftime("%b %-d, %Y"),
            "day_of_week":     d.strftime("%A"),
        })
    return rows


def _with_sanctoral(cal: LiturgicalCalendar, events: list[dict], lectionary: str,
                    include_minor: bool) -> list[dict]:
    """The events and the saints' days in date order, the Sunday first when both fall on one day."""
    return sorted(events + _sanctoral_rows(cal, events, lectionary, include_minor),
                  key=lambda ev: (ev["date"], 1 if ev.get("is_sanctoral") else 0))


def _group_by_season(events):
    """Group a flat event list into season sections for display."""
    sections = []
    current_season = None
    current_group  = []
    for ev in events:
        s = ev.get("season", "")
        if s != current_season:
            if current_group:
                sections.append({"season": current_season, "events": current_group})
            current_season = s
            current_group  = [ev]
        else:
            current_group.append(ev)
    if current_group:
        sections.append({"season": current_season, "events": current_group})
    return sections


def _show_commemorations() -> bool:
    """Whether commemorations should be displayed on this request (default off).

    Explicit ?commemorations=1|0 wins; otherwise honors the browser preference
    cookie set by the Settings page.
    """
    vals = request.args.getlist("commemorations")
    if vals:
        return "1" in vals
    return request.cookies.get("lcms_commemorations") == "1"


def _show_martyrologium() -> bool:
    """Whether the Löhe's Martyrologium line should be displayed on this request (default off).

    Explicit ?martyrologium=1|0 wins; otherwise honors the browser preference
    cookie set by the Settings page.
    """
    vals = request.args.getlist("martyrologium")
    if vals:
        return "1" in vals
    return request.cookies.get("lcms_martyrologium") == "1"


def _martyrologium_line(d) -> dict | None:
    """The secondary "Löhe's Martyrologium: <title> →" line for a day view, or None (setting off,
    no date, or 29 February). Informational only: never changes the name, colour or readings."""
    if d is None or not _show_martyrologium():
        return None
    e = MT.for_date(d)
    if e is None:
        return None
    return {"title_en": e["title_en"], "title_de": e["title_de"],
            "url": f"/martyrologium/{e['month']}/{e['day']}"}


def _show_psalms() -> bool:
    """Whether the day's morning and evening psalms (TLH 1941, p. 166) are displayed (default off).

    Explicit ?psalms=1|0 wins; otherwise honors the browser preference cookie set by the Settings page.
    """
    vals = request.args.getlist("psalms")
    if vals:
        return "1" in vals
    return request.cookies.get("lcms_psalms") == "1"


def _psalms_line(d) -> dict | None:
    """Morning and evening psalms for a day view, or None. Informational only: never changes the
    day's name, colour, appointed psalm or readings."""
    return DP.for_date(d) if d is not None and _show_psalms() else None


def _day_season_and_color(cal: LiturgicalCalendar, d: date, lectionary: str,
                          sunday_by_date: dict[date, dict]) -> tuple[str, str]:
    """Seasonal name and liturgical colour for a weekday (no feast colour bleed)."""
    sun = d - timedelta(days=d.isoweekday() % 7)
    sev = sunday_by_date.get(sun)
    info = cal.lookup(d, lectionary=lectionary)
    season = sev["season"] if sev else (
        info.get("season", "") if info else ("Trinity" if lectionary == "one_year" else "Ordinary Time")
    )
    if info is None or info.get("slot") in ("holy_innocents", "st_michael"):
        color = sev["color"] if sev else "Green"
    else:
        color = info.get("color", "Green")
    return season, color


def _merge_calendar_commemorations(cal: LiturgicalCalendar, events: list[dict], lectionary: str) -> list[dict]:
    """Attach commemorations to existing calendar rows and insert secondary rows
    for commemoration dates that have no row of their own."""
    by_date: dict[date, list[dict]] = {}
    for ev in events:
        by_date.setdefault(ev["date"], []).append(ev)

    base_sundays: dict[date, dict] = {}
    for ev in cal.all_events(include_minor=False, lectionary=lectionary):
        if ev.get("is_sunday") and ev["date"] not in base_sundays:
            base_sundays[ev["date"]] = ev

    merged = list(events)
    d = cal.advent_1
    while d < cal.next_advent_1:
        comm = commemoration_for_date(d)
        if comm:
            if d in by_date:
                for ev in by_date[d]:
                    # once a day: not beside a saint's day sharing the date, nor under its own name
                    if ev.get("is_sanctoral") and (len(by_date[d]) > 1 or ev["name"] == comm["name"]):
                        continue
                    ev["commemoration"] = comm
            else:
                season, color = _day_season_and_color(cal, d, lectionary, base_sundays)
                merged.append({
                    "date":             d,
                    "slot":             None,
                    "name":             comm["name"],
                    "commemoration":    comm,
                    "is_commemoration": True,
                    "is_sunday":        False,
                    "is_feast":         False,
                    "minor":            False,
                    "season":           season,
                    "color":            color,
                    "color_class":      season_color_class(color),
                    "date_str":         d.strftime("%b %-d, %Y"),
                    "day_of_week":      d.strftime("%A"),
                    "readings_parsed":  [],
                    "hymn":             None,
                })
        d += timedelta(days=1)

    merged.sort(key=lambda e: (e["date"], 1 if e.get("is_commemoration") else 0))
    return merged


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    today = date.today()
    # Determine current church year
    current_advent_year = today.year if today >= advent1_for_year(today.year) else today.year - 1
    return render_template(
        "index.html",
        today=today,
        current_advent_year=current_advent_year,
        min_year=MIN_YEAR,
        max_year=MAX_YEAR,
        series_choices=ALL_SERIES_CHOICES,
        show_commemorations=_show_commemorations(),
        show_martyrologium=_show_martyrologium(),
        show_psalms=_show_psalms(),
    )


@app.route("/calendar")
def calendar_view():
    try:
        advent_year = int(request.args.get("year", _current_advent_year()))
    except ValueError:
        advent_year = _current_advent_year()

    advent_year = max(MIN_YEAR, min(MAX_YEAR, advent_year))

    lectionary    = request.args.get("lectionary", "three_year")
    include_minor = request.args.get("minor", "1") == "1"
    show_comm     = _show_commemorations()

    cal    = get_calendar(advent_year)
    events = _events_for_display(cal, lectionary, include_minor)
    events = _with_sanctoral(cal, events, lectionary, include_minor)
    if show_comm:
        events = _merge_calendar_commemorations(cal, events, lectionary)
    sections = _group_by_season(events)

    return render_template(
        "calendar.html",
        cal=cal,
        sections=sections,
        advent_year=advent_year,
        lectionary=lectionary,
        include_minor=include_minor,
        show_commemorations=show_comm,
        min_year=MIN_YEAR,
        max_year=MAX_YEAR,
        series_choices=ALL_SERIES_CHOICES,
    )


def _lookup_result(d: date, lectionary: str):
    """Build the lookup display dict for a date. Returns (result, error)."""
    if d < date(MIN_YEAR, 11, 27) or d > date(MAX_YEAR + 1, 11, 26):
        return None, f"Date must be between {MIN_YEAR} and {MAX_YEAR + 1}."

    ay = d.year if d >= advent1_for_year(d.year) else d.year - 1
    cal = get_calendar(ay)
    info = cal.lookup(d, lectionary=lectionary)
    if info is None:
        return None, f"No liturgical data found for {d.strftime('%B %-d, %Y')}."

    slot = info["slot"]
    is_weekday = info.get("is_weekday", False)
    gov_date = info.get("governing_date")

    readings_raw = info.get("readings")
    if lectionary == "one_year":
        from liturgical_calendar.data.one_year import ONE_YEAR_SLOTS
        od = ONE_YEAR_SLOTS.get(slot)
        if od:
            readings_raw = od.get("readings")

    sun_name = info.get("name", slot)
    display_name = f"Week of {sun_name}" if is_weekday else sun_name

    mf = info.get("minor_feast")
    minor_feast = None
    if mf:
        minor_feast = {
            "name":          mf.get("name", ""),
            "color":         mf.get("color", ""),
            "color_class":   season_color_class(mf.get("color", "")),
            "readings_parsed": parse_readings(mf.get("readings")),
            "collect":       mf.get("collect"),
            "introit_text":  mf.get("introit_text"),
            "gradual":       mf.get("gradual"),
            "source":        mf.get("source"),
        }

    if lectionary in GERMAN_LECTIONARIES:
        return _german_lookup_result(cal, d, info, lectionary), None

    result = {
        "date":            d,
        "date_str":        d.strftime("%A, %B %-d, %Y"),
        "slot":            slot,
        "church_year":     info["church_year"],
        "series":          info["series"],
        "name":            display_name,
        "sun_name":        sun_name,
        "governing_date":  gov_date,
        "is_weekday":      is_weekday,
        "eve_of":          info.get("eve_of"),
        "other_services":  [
            {"slot": o["slot"], "name": o["name"],
             "readings_parsed": parse_readings(o["readings"]),
             "hymn_of_the_day": hymn_of_the_day(o["slot"], lectionary, info.get("series"))}
            for o in info.get("other_services", [])
        ],
        "season":          info.get("season", ""),
        "color":           info.get("color", ""),
        "color_class":     season_color_class(info.get("color", "")),
        "readings_parsed": parse_readings(readings_raw),
        "file_label":      cal.file_label(gov_date or d, lectionary=lectionary),
        "minor_feast":     minor_feast,
        "commemoration":   info.get("commemoration"),
        "civil_holidays":  civil_holidays_for(d),
        "collect":         info.get("collect"),
        "introit":         info.get("introit"),
        "gradual":         info.get("gradual"),
        "source":          info.get("source"),
        "daily":           _daily_for_display(d),
        "hymn_of_the_day": hymn_of_the_day(slot, lectionary, info.get("series")),
        "alternate":       None if is_weekday else _alternate_for_display(cal, d, slot, lectionary),
    }
    return result, None


_GERMAN_FIELDS = ("lectionary", "farbe", "festzeit", "wochenspruch", "wochenpsalm", "wochenlied",
                  "hallelujavers", "reihe", "predigttext", "predigtreihen", "single_source",
                  "selk_rulings", "selk_note",
                  # Württemberg ("wue") only: theme title, W text, Wochenpsalm with hymnal number,
                  # rubrics; absent from the ogtl / selk records
                  "title", "wue_reihe", "wue_reihe_printed", "wue_reihe_corrected", "wue_wochenpsalm",
                  "wue_notes", "wue_only")
# Fields of a further service / alternative that the Württemberg order adds.
_WUE_BRIEF_FIELDS = ("title", "wue_reihe", "wue_wochenpsalm")


def _german_lookup_result(cal, d: date, info: dict, lectionary: str) -> dict:
    """The lookup display dict for the German orders (ogtl / selk): the LSB keys where they
    apply, plus the German fields (Wochenspruch, Wochenlied, Predigttext, SELK rulings ...)."""
    is_weekday = info.get("is_weekday", False)
    gov_date = info.get("governing_date")
    sun_name = info.get("name", info["slot"])
    mf = info.get("minor_feast")
    minor_feast = None
    if mf:
        minor_feast = {
            "slot":            mf.get("slot"),
            "name":            mf.get("name", ""),
            "also":            mf.get("also") or [],
            "color":           mf.get("color") or "",
            "color_class":     season_color_class(mf.get("color") or ""),
            "readings_parsed": parse_german_readings(mf.get("readings")),
            "collect": None, "introit_text": None, "gradual": None, "source": mf.get("source"),
            **{k: mf.get(k) for k in _GERMAN_FIELDS if k in mf},
        }
    alts = info.get("alternatives") or []
    alternate = None
    if alts and not is_weekday:
        a = alts[0]
        alternate = {
            "slot":            a["slot"],
            "name":            a["name"],
            "note":            f"Also appointed for this day: {a['name']}.",
            "readings_parsed": parse_german_readings(a.get("readings")),
            "hymn_of_the_day": a.get("wochenlied"),
            "collect": None, "introit": None, "gradual": None,
            **{k: a[k] for k in _WUE_BRIEF_FIELDS if k in a},
        }
    result = {
        "date":            d,
        "date_str":        d.strftime("%A, %B %-d, %Y"),
        "slot":            info["slot"],
        "church_year":     info["church_year"],
        "series":          info["series"],
        "name":            weekday_name(sun_name) if is_weekday else sun_name,
        "sun_name":        sun_name,
        "short_name":      short_german_name(sun_name),
        "governing_date":  gov_date,
        "is_weekday":      is_weekday,
        "eve_of":          None,
        "other_services":  [
            {"slot": o["slot"], "name": o["name"],
             "readings_parsed": parse_german_readings(o["readings"]),
             "hymn_of_the_day": o.get("wochenlied"),
             **{k: o[k] for k in _WUE_BRIEF_FIELDS if k in o}}
            for o in info.get("other_services", [])
        ],
        "alternatives":    [{"slot": a["slot"], "name": a["name"], "readings": a["readings"],
                             "wochenlied": a.get("wochenlied"),
                             **{k: a[k] for k in _WUE_BRIEF_FIELDS if k in a}} for a in alts],
        "season":          info.get("season") or "",
        "color":           info.get("color") or "",
        "color_class":     season_color_class(info.get("color") or ""),
        "readings_parsed": parse_german_readings(info.get("readings")),
        "readings":        info.get("readings"),
        "file_label":      cal.file_label(gov_date or d, lectionary=lectionary),
        "minor_feast":     minor_feast,
        "commemoration":   None,
        "civil_holidays":  civil_holidays_for(d),
        "collect":         None,
        "introit":         None,
        "gradual":         None,
        "source":          info.get("source"),
        "daily":           None,
        "hymn_of_the_day": info.get("wochenlied"),
        "alternate":       alternate,
        "german":          True,
    }
    for k in _GERMAN_FIELDS:
        if k in info:
            result[k] = info[k]
    return result


def _alternate_for_display(cal, d, slot, lectionary):
    """For a festival observed on a Sunday after Pentecost (Reformation, All
    Saints, St. Michael), the displaced Sunday's propers — or None."""
    if slot not in ("reformation", "all_saints", "st_michael"):
        return None
    alt_slot = cal.displaced_slot(d, lectionary)
    if alt_slot is None:
        return None
    from liturgical_calendar.calculator import slot_info
    info = slot_info(alt_slot, cal.series, d) or {}
    alt = {
        "slot":            alt_slot,
        "readings_parsed": parse_readings(info.get("readings")),
        "hymn_of_the_day": hymn_of_the_day(alt_slot, lectionary, cal.series),
        "collect": None, "introit": None, "gradual": None,
    }
    if lectionary == "one_year":
        from liturgical_calendar.data.one_year import ONE_YEAR_SLOTS
        from liturgical_calendar.data.one_year_propers import ONE_YEAR_PROPERS
        od = ONE_YEAR_SLOTS.get(alt_slot) or {}
        alt["readings_parsed"] = parse_readings(od.get("readings") or info.get("readings"))
        p = ONE_YEAR_PROPERS.get(alt_slot, {})
        alt.update(collect=p.get("collect"), introit=p.get("introit"), gradual=p.get("gradual"))
        alt["name"] = cal._trinity_ordinal_name(d)
    else:
        alt["name"] = cal._pentecost_ordinal_name(d)
    return alt


def _daily_for_display(d: date):
    """LSB daily lectionary readings with BibleGateway links, or None."""
    entry = daily_readings(d)
    if not entry:
        return None
    return [
        {"label": "Old Testament", "ref": entry["ot"], "url": bg_url(entry["ot"])},
        {"label": "New Testament", "ref": entry["nt"], "url": bg_url(entry["nt"])},
    ]


@app.route("/lookup")
def lookup():
    date_str   = request.args.get("date", "")
    lectionary = request.args.get("lectionary", "three_year")
    result     = None
    error      = None
    d          = None

    if date_str:
        try:
            d = datetime.strptime(date_str, "%Y-%m-%d").date()
            result, error = _lookup_result(d, lectionary)
        except ValueError:
            error = "Invalid date format. Please use YYYY-MM-DD."

    return render_template(
        "lookup.html",
        date_str=date_str,
        lectionary=lectionary,
        result=result,
        error=error,
        min_year=MIN_YEAR,
        max_year=MAX_YEAR,
        series_choices=ALL_SERIES_CHOICES,
        today=date.today().strftime("%Y-%m-%d"),
        show_commemorations=_show_commemorations(),
        martyrologium_line=_martyrologium_line(d if result else None),
        psalms_line=_psalms_line(d if result else None),
    )


@app.route("/day/<date_str>")
def day_permalink(date_str):
    """Shareable permalink for a specific date, e.g. /day/2026-06-07."""
    lectionary = request.args.get("lectionary", "three_year")
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        abort(404)
    result, error = _lookup_result(d, lectionary)
    if result is None:
        abort(404)
    return render_template(
        "lookup.html",
        date_str=date_str,
        lectionary=lectionary,
        result=result,
        error=error,
        min_year=MIN_YEAR,
        max_year=MAX_YEAR,
        series_choices=ALL_SERIES_CHOICES,
        today=date.today().strftime("%Y-%m-%d"),
        permalink=True,
        show_commemorations=_show_commemorations(),
        martyrologium_line=_martyrologium_line(d),
        psalms_line=_psalms_line(d),
        og_title=f"{result['name']} — {result['date_str']}",
        og_description=f"Appointed readings and liturgical information for {result['date_str']} ({result['season']}).",
    )


@app.route("/day/<date_str>/pdf")
def day_pdf(date_str):
    """One-page printable propers sheet for a single date."""
    lectionary = request.args.get("lectionary", "three_year")
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        abort(404)
    result, error = _lookup_result(d, lectionary)
    if result is None:
        abort(404)
    violet = request.args.get("historic", "1") != "0"   # one-year Advent color pref
    if request.args.get("style") == "document":
        from pdf_gen import build_day_pdf
        buf = build_day_pdf(result, lectionary, violet_advent=violet)
        style_tag = "_print"
    else:
        from pdf_gen import build_day_card_pdf   # card is the default style
        buf = build_day_card_pdf(result, lectionary, violet_advent=violet)
        style_tag = ""
    lect_tag = "1yr" if lectionary == "one_year" else lectionary if lectionary in GERMAN_LECTIONARIES else "3yr"
    filename = f"Propers_{date_str}_{lect_tag}{style_tag}.pdf"
    return send_file(buf, mimetype="application/pdf",
                     as_attachment=True, download_name=filename)


@app.route("/search")
def search():
    """Search Sundays and feasts by name, Latin introit title, or reading reference."""
    q = request.args.get("q", "").strip()
    try:
        advent_year = int(request.args.get("year", _current_advent_year()))
    except ValueError:
        advent_year = _current_advent_year()
    advent_year = max(MIN_YEAR, min(MAX_YEAR, advent_year))

    # The selected lectionary: a German order searches that order alone (German day names with
    # or without umlauts, Latin Sunday names, German or English references); anything else
    # searches both LSB series as before.
    search_lect = request.args.get("lectionary", "")
    if search_lect not in GERMAN_LECTIONARIES:
        search_lect = ""
    show_comm = _show_commemorations()
    results = []
    if len(q) >= 2 and search_lect:
        results = _german_search(q, advent_year, search_lect)
    elif len(q) >= 2:
        needle = q.lower()
        cal = get_calendar(advent_year)
        seen = set()
        for lectionary, lect_label in SERIES_CHOICES:
            events = cal.all_events(include_minor=True, lectionary=lectionary)
            for ev in _with_sanctoral(cal, events, lectionary, include_minor=True):
                hay = [ev.get("name", ""), ev.get("slot", ""), ev.get("alt_name") or ""]
                intro = ev.get("introit")
                if intro:
                    hay.append(intro.get("name", ""))
                    hay.append(intro.get("ref", ""))
                readings = ev.get("readings")
                if isinstance(readings, dict):
                    hay.extend(str(v) for v in readings.values() if v)
                if any(needle in h.lower() for h in hay):
                    key = (ev["date"], ev["name"], lectionary)
                    if key in seen:
                        continue
                    seen.add(key)
                    results.append({
                        "date":        ev["date"],
                        "date_str":    ev["date"].strftime("%a, %b %-d, %Y"),
                        "name":        ev["name"],
                        "season":      ev.get("season", ""),
                        "color_class": season_color_class(ev.get("color", "Green")),
                        "lectionary":  lectionary,
                        "lect_label":  lect_label,
                        "introit":     intro,
                    })
        if show_comm:
            base_sundays = {
                ev["date"]: ev
                for ev in cal.all_events(include_minor=False, lectionary="three_year")
                if ev.get("is_sunday")
            }
            d = cal.advent_1
            while d < cal.next_advent_1:
                comm = commemoration_for_date(d)
                if (comm and (needle in comm["name"].lower() or needle in comm["title"].lower())
                        and not any(r["date"] == d and r["name"] == comm["name"] for r in results)):
                    season, color = _day_season_and_color(cal, d, "three_year", base_sundays)
                    results.append({
                        "date":             d,
                        "date_str":         d.strftime("%a, %b %-d, %Y"),
                        "name":             format_commemoration(comm),
                        "season":           season,
                        "color_class":      season_color_class(color),
                        "lectionary":       "three_year",
                        "lect_label":       "Commemoration",
                        "introit":          None,
                        "is_commemoration": True,
                    })
                d += timedelta(days=1)
        results.sort(key=lambda r: (r["date"], 1 if r.get("is_commemoration") else 0, r["lectionary"]))

    return render_template(
        "search.html",
        q=q,
        advent_year=advent_year,
        results=results,
        search_lect=search_lect,
        show_commemorations=show_comm,
        min_year=MIN_YEAR,
        max_year=MAX_YEAR,
        series_choices=ALL_SERIES_CHOICES,
    )


def _german_search(q: str, advent_year: int, lectionary: str) -> list[dict]:
    """Search one German order's church year (every placed day: leading, alternative, other
    services and lesser feasts) by day name, Latin Sunday name or reference."""
    cal = get_calendar(advent_year)
    results, seen = [], set()
    for ev in cal.all_events(include_minor=True, lectionary=lectionary):
        if not search_matches(q, search_haystack(ev)):
            continue
        key = (ev["date"], ev["name"])
        if key in seen:
            continue
        seen.add(key)
        results.append({
            "date":        ev["date"],
            "date_str":    ev["date"].strftime("%a, %b %-d, %Y"),
            "name":        ev["name"],
            "season":      ev.get("season") or "",
            "color_class": season_color_class(ev.get("color") or "Green"),
            "lectionary":  lectionary,
            "lect_label":  LECTIONARY_LABELS[lectionary],
            "introit":     None,
            "form":        ev.get("form"),
        })
    return results


@app.route("/pdf")
def generate_pdf():
    try:
        advent_year = int(request.args.get("year", _current_advent_year()))
    except ValueError:
        advent_year = _current_advent_year()

    lectionary    = request.args.get("lectionary", "three_year")
    include_minor = request.args.get("minor", "1") == "1"

    from pdf_gen import build_pdf
    cal    = get_calendar(advent_year)
    events = _events_for_display(cal, lectionary, include_minor)
    events = _with_sanctoral(cal, events, lectionary, include_minor)

    buf = build_pdf(cal, events, lectionary)
    filename = f"Liturgical_Calendar_{advent_year}-{advent_year+1}.pdf"
    return send_file(
        buf,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )


WHEEL_STYLES = ("seasons", "weeks")
DEFAULT_WHEEL_STYLE = "seasons"


def _wheel_params():
    try:
        advent_year = int(request.args.get("year", _current_advent_year()))
    except ValueError:
        advent_year = _current_advent_year()
    advent_year   = max(MIN_YEAR, min(MAX_YEAR, advent_year))
    lectionary    = request.args.get("lectionary", "three_year")
    include_minor = request.args.get("minor", "0") == "1"
    from liturgical_calendar.wheel import DATE_STYLES, DEFAULT_DATE_STYLE
    dates = request.args.get("dates", DEFAULT_DATE_STYLE)
    if dates not in DATE_STYLES:
        dates = DEFAULT_DATE_STYLE
    style = request.args.get("style", DEFAULT_WHEEL_STYLE)
    if style not in WHEEL_STYLES:
        style = DEFAULT_WHEEL_STYLE
    # LSB commemorations belong to the LSB series; the German orders do not show them.
    include_commemorations = (_show_commemorations() if style == "weeks"
                              and lectionary not in GERMAN_LECTIONARIES else False)
    return advent_year, lectionary, include_minor, dates, style, include_commemorations


def _build_wheel(advent_year, lectionary, include_minor, dates="range",
                 style=DEFAULT_WHEEL_STYLE, *, include_links=True,
                 include_commemorations=False):
    cal    = get_calendar(advent_year)
    events = _events_for_display(cal, lectionary, include_minor)
    extra = {}
    if lectionary in GERMAN_LECTIONARIES:
        # One wedge per day: the leading day and (under the minor-feasts switch) the lesser
        # feasts; alternatives and other services of the same date are not drawn.
        from liturgical_calendar.wheel import GERMAN_SEASON_BAND
        events = [ev for ev in events if ev.get("form") in ("main", "lesser")]
        # Little room on a wheel: the short German forms ("1. So. n. Trinitatis", "Pfingstsonntag").
        from liturgical_calendar.german_names import short_name
        events = [dict(ev, name=short_name(ev["name"])) for ev in events]
        extra["season_bands"] = GERMAN_SEASON_BAND
    if style == "weeks":
        from liturgical_calendar.wheel_weeks import build_weeks_wheel_svg
        svg = build_weeks_wheel_svg(cal, events, lectionary,
                                    include_minor=include_minor,
                                    commemorations=include_commemorations,
                                    include_links=include_links, **extra)
    else:
        from liturgical_calendar.wheel import build_wheel_svg
        svg = build_wheel_svg(cal, events, lectionary,
                              include_minor=include_minor, dates=dates, **extra)
    return cal, svg


@app.route("/wheel")
def wheel_view():
    advent_year, lectionary, include_minor, dates, style, include_comm = _wheel_params()
    cal, svg = _build_wheel(advent_year, lectionary, include_minor, dates, style,
                            include_commemorations=include_comm)
    from liturgical_calendar.wheel import DATE_STYLE_CHOICES
    return render_template(
        "wheel.html",
        cal=cal,
        svg=svg,
        advent_year=advent_year,
        lectionary=lectionary,
        include_minor=include_minor,
        include_commemorations=include_comm,
        dates=dates,
        style=style,
        date_style_choices=DATE_STYLE_CHOICES,
        min_year=MIN_YEAR,
        max_year=MAX_YEAR,
        series_choices=ALL_SERIES_CHOICES,
    )


@app.route("/wheel.svg")
def wheel_svg():
    advent_year, lectionary, include_minor, dates, style, include_comm = _wheel_params()
    include_links = request.args.get("links", "1") != "0"
    _, svg = _build_wheel(advent_year, lectionary, include_minor, dates, style,
                          include_links=include_links,
                          include_commemorations=include_comm)
    resp = app.response_class(svg, mimetype="image/svg+xml")
    if request.args.get("download") == "1":
        suffix = "_weeks" if style == "weeks" else ""
        resp.headers["Content-Disposition"] = (
            f'attachment; filename="Liturgical_Year_Wheel_{advent_year}-{advent_year+1}{suffix}.svg"'
        )
    return resp


@app.route("/wheel.png")
def wheel_png():
    """High-resolution PNG of the wheel, rendered server-side so it downloads
    reliably on every browser (including iOS Safari)."""
    advent_year, lectionary, include_minor, dates, style, include_comm = _wheel_params()
    try:
        width = int(request.args.get("w", 3000))
    except ValueError:
        width = 3000
    width = max(1000, min(6000, width))
    _, svg = _build_wheel(advent_year, lectionary, include_minor, dates, style,
                          include_links=False,
                          include_commemorations=include_comm)

    from liturgical_calendar.rasterize import svg_to_png
    try:
        png = svg_to_png(svg, width=width)
    except Exception as exc:  # noqa: BLE001 - surface a clean 503 to the client
        app.logger.exception("wheel PNG rendering failed")
        abort(503, description=f"PNG rendering is unavailable: {exc}")

    resp = app.response_class(png, mimetype="image/png")
    suffix = "_weeks" if style == "weeks" else ""
    resp.headers["Content-Disposition"] = (
        f'attachment; filename="Liturgical_Year_Wheel_{advent_year}-{advent_year+1}_{lectionary}{suffix}.png"'
    )
    return resp


@app.route("/api/version")
def api_version():
    """Running version, used by the client to check for newer releases."""
    return jsonify({"version": APP_VERSION})


@app.route("/api/today")
def api_today():
    """JSON endpoint: liturgical info for today.

    Accepts ?date=YYYY-MM-DD from the browser so the result reflects the
    user's local date rather than the server's timezone.
    """
    date_param = request.args.get("date", "")
    try:
        today = datetime.strptime(date_param, "%Y-%m-%d").date() if date_param else date.today()
    except ValueError:
        today = date.today()
    lectionary = request.args.get("lectionary", "three_year")
    ay = today.year if today >= advent1_for_year(today.year) else today.year - 1
    cal = get_calendar(ay)
    info = cal.lookup(today, lectionary=lectionary)
    if info is None:
        return jsonify({"error": "No liturgical data for today."})

    is_weekday = info.get("is_weekday", False)
    gov_date = info.get("governing_date")
    sun_name = info.get("name", "")
    # Use calendar's file_label for correct ordinal naming of Proper/Trinity Sundays
    lbl = cal.file_label(gov_date or today, lectionary=lectionary)

    german = lectionary in GERMAN_LECTIONARIES
    if german:
        display_name = weekday_name(sun_name) if is_weekday else sun_name
    else:
        display_name = f"Week of {sun_name}" if is_weekday else sun_name

    mf = info.get("minor_feast")
    minor_feast = None
    if mf:
        minor_feast = {"name": mf.get("name", ""), "color": mf.get("color", "")}

    return jsonify({
        "date":         today.isoformat(),
        "church_year":  info["church_year"],
        "series":       info["series"],
        "slot":         info["slot"],
        "name":         display_name,
        "sun_name":     sun_name,
        "is_weekday":   is_weekday,
        "season":       info.get("season"),
        "color":        info.get("color"),
        "file_label":   lbl,
        "minor_feast":  minor_feast,
        "commemoration": info.get("commemoration"),
        "civil_holidays": civil_holidays_for(today),
        "daily":        None if german else _daily_for_display(today),
        "hymn_of_the_day": (info.get("wochenlied") if lectionary in GERMAN_LECTIONARIES
                            else hymn_of_the_day(info["slot"], lectionary, info.get("series"))),
    })


OCCASION_SLOTS = ("anniversary", "mission", "christian_education", "harvest",
                  "day_of_prayer", "national_tragedy")
# The book appoints the color of the season for two of them.
OCCASION_NOTES = {
    "christian_education": "No fixed date · color of the season",
    "harvest":             "No fixed date · color of the season",
}


def _propers_sections(advent_year: int):
    """One-year Sundays and feast days with propers, grouped by season."""
    from liturgical_calendar.data.one_year import ONE_YEAR_SLOTS
    cal    = get_calendar(advent_year)
    events = cal.all_events(include_minor=False, lectionary='one_year')
    entries = [
        ev for ev in events
        if (ev.get("is_sunday") or ev.get("is_feast"))
        and (ev.get("collect") or ev.get("introit"))
    ]
    for ev in entries:
        ev["color_class"] = season_color_class(ev.get("color", "Green"))
        ev["date_str"]    = ev["date"].strftime("%A, %B %-d, %Y")
        # all_events()/slot_info() return THREE-year readings for slots shared by
        # both series; use the One-Year pericopes here (as the calendar/lookup do).
        slot_data = ONE_YEAR_SLOTS.get(ev["slot"])
        readings_raw = slot_data.get("readings") if slot_data else ev.get("readings")
        ev["readings_parsed"] = parse_readings(readings_raw)
    sections = _group_by_season(entries)

    # Principal fixed-date festivals carry their own One-Year propers but aren't
    # emitted as standalone events by all_events() — append them as a Festivals
    # section rather than fragmenting the Trinity sequence.
    from liturgical_calendar.data.one_year_propers import ONE_YEAR_PROPERS
    festival_dates = [
        ("st_michael",   date(cal.civil_year, 9, 29)),
        ("reformation",  cal.reformation_day),
        ("all_saints",   cal.all_saints_day),
        ("thanksgiving", cal.thanksgiving),
    ]
    festivals = []
    for slot, d in festival_dates:
        sd = ONE_YEAR_SLOTS.get(slot)
        p  = ONE_YEAR_PROPERS.get(slot, {})
        if not sd or not (p.get("collect") or p.get("introit")):
            continue
        festivals.append({
            "date":            d,
            "slot":            slot,
            "name":            sd["name"],
            "color_class":     season_color_class(sd.get("color", "White")),
            "date_str":        d.strftime("%B %-d"),
            "collect":         p.get("collect"),
            "introit":         p.get("introit"),
            "gradual":         p.get("gradual"),
            "source":          p.get("source"),
            "readings_parsed": parse_readings(sd.get("readings")),
        })
    if festivals:
        festivals.sort(key=lambda e: (e["date"].month, e["date"].day))
        sections.append({"season": "Festivals", "events": festivals})
    return sections


def _occasions_section():
    """Occasions without a date of their own (LSB Propers of the Day,
    "Occasions"): readings and Hymn of the Day, the same in both lectionaries."""
    from liturgical_calendar.data.one_year import ONE_YEAR_SLOTS
    occasions = []
    for slot in OCCASION_SLOTS:
        sd = ONE_YEAR_SLOTS.get(slot)
        if not sd:
            continue
        occasions.append({
            "date":            None,
            "slot":            slot,
            "name":            sd["name"],
            "color_class":     season_color_class(sd.get("color", "White")),
            "date_str":        OCCASION_NOTES.get(slot, "No fixed date"),
            "collect":         None, "introit": None, "gradual": None, "source": None,
            "readings_parsed": parse_readings(sd.get("readings")),
            "hymn_of_the_day": hymn_of_the_day(slot, "one_year"),
        })
    return {"season": "Occasions", "events": occasions}


def _german_propers_sections(advent_year: int, lectionary: str):
    """Every placed day of a German order's church year (leading days, alternatives, other
    services and lesser feasts), in date order and grouped by season: readings, Wochenspruch,
    Wochenlied and the sermon text of the year's Predigtreihe."""
    cal = get_calendar(advent_year)
    events = _events_for_display(cal, lectionary, include_minor=True)
    for ev in events:
        ev["date_str"] = ev["date"].strftime("%a, %b %-d, %Y")
        ev["season"] = ev.get("season") or ""
    sections = _group_by_season(events)
    if lectionary == "wue":
        # Württemberg appoints the Konfirmation without a date: listed here only.
        from liturgical_calendar.german import undated_records
        undated = [dict(rec, date=None, date_str="No fixed date", form="undated",
                        color_class=season_color_class(rec.get("color") or ""),
                        readings_parsed=parse_german_readings(rec.get("readings")),
                        hymn=rec.get("wochenlied"))
                   for rec in undated_records(lectionary, advent_year)]
        if undated:
            sections.append({"season": "Without a date", "events": undated})
    return sections


@app.route("/propers")
def propers():
    """One-year propers reference page — all Sundays with introit + collect.
    For a German order (?lectionary=ogtl|selk): its year table instead."""
    try:
        advent_year = int(request.args.get("year", _current_advent_year()))
    except ValueError:
        advent_year = _current_advent_year()
    advent_year = max(MIN_YEAR, min(MAX_YEAR, advent_year))
    lectionary = request.args.get("lectionary", "one_year")
    if lectionary in GERMAN_LECTIONARIES:
        sections = _german_propers_sections(advent_year, lectionary)
        return render_template(
            "propers_german.html",
            advent_year=advent_year,
            sections=sections,
            n_days=sum(len(s["events"]) for s in sections),
            reihe=reihe_for(advent_year),
            min_year=MIN_YEAR,
            max_year=MAX_YEAR,
            series_choices=ALL_SERIES_CHOICES,
            lectionary=lectionary,
        )
    sections = _propers_sections(advent_year) + [_occasions_section()]

    return render_template(
        "propers.html",
        advent_year=advent_year,
        sections=sections,
        min_year=MIN_YEAR,
        max_year=MAX_YEAR,
        series_choices=ALL_SERIES_CHOICES,
        lectionary="one_year",
    )


@app.route("/propers/pdf")
def propers_pdf():
    """Printable PDF of the one-year propers (introit + collect per Sunday)."""
    try:
        advent_year = int(request.args.get("year", _current_advent_year()))
    except ValueError:
        advent_year = _current_advent_year()
    advent_year = max(MIN_YEAR, min(MAX_YEAR, advent_year))
    lectionary = request.args.get("lectionary", "one_year")
    if lectionary in GERMAN_LECTIONARIES:
        from pdf_gen import build_german_propers_pdf
        sections = _german_propers_sections(advent_year, lectionary)
        buf = build_german_propers_pdf(advent_year, lectionary, sections)
        filename = f"German_Propers_{advent_year}-{advent_year+1}_{lectionary}.pdf"
        return send_file(buf, mimetype="application/pdf",
                         as_attachment=True, download_name=filename)
    sections = _propers_sections(advent_year) + [_occasions_section()]

    from pdf_gen import build_propers_pdf
    violet = request.args.get("historic", "1") != "0"   # Advent color pref
    buf = build_propers_pdf(advent_year, sections, violet_advent=violet)
    filename = f"One_Year_Propers_{advent_year}-{advent_year+1}.pdf"
    return send_file(buf, mimetype="application/pdf",
                     as_attachment=True, download_name=filename)


def _daily_year_days(advent_year: int):
    """All daily-lectionary entries for one church year, grouped by month."""
    cal = get_calendar(advent_year)
    months = []
    current_label = None
    d = cal.advent_1
    while d < cal.next_advent_1:
        entry = daily_readings(d)
        if entry:
            label = d.strftime("%B %Y")
            if label != current_label:
                months.append({"month": label, "days": []})
                current_label = label
            months[-1]["days"].append({
                "date":          d,
                "date_str":      d.strftime("%a, %b %-d"),
                "day":           entry.get("day", ""),
                "ot":            entry["ot"],
                "nt":            entry["nt"],
                "ot_url":        bg_url(entry["ot"]),
                "nt_url":        bg_url(entry["nt"]),
                "commemoration": commemoration_for_date(d),
            })
        d += timedelta(1)
    return cal, months


@app.route("/about")
def about():
    """History, sources, and copyright/permissions statement."""
    return render_template("about.html")


# YouTube ID of the app's promo video (e.g. "dQw4w9WgXcQ"). Empty = no video
# block on /app. Set it after the video is released.
APP_PROMO_VIDEO_ID = ""


@app.route("/app")
def app_page():
    """The native app for iPhone, iPad, Mac, Apple Watch and Apple TV."""
    return render_template("app.html", promo_video_id=APP_PROMO_VIDEO_ID)


@app.route("/privacy")
def privacy_page():
    """Privacy policy for the native app (linked from the App Store)."""
    return render_template("privacy.html")


@app.route("/.well-known/apple-app-site-association")
def apple_app_site_association():
    """Universal links: lets the iPhone/iPad/Mac app open this site's day and calendar
    pages. Served as JSON with no redirect, as Apple requires."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "well-known",
                        "apple-app-site-association")
    with open(path, "rb") as fh:
        resp = app.response_class(fh.read(), mimetype="application/json")
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@app.route("/settings")
def settings():
    """Browser-stored preferences page (no server state)."""
    return render_template("settings.html",
                           min_year=MIN_YEAR, max_year=MAX_YEAR,
                           series_choices=ALL_SERIES_CHOICES)


@app.route("/daily")
def daily_page():
    """Full-year LSB Daily Lectionary chart."""
    try:
        advent_year = int(request.args.get("year", _current_advent_year()))
    except ValueError:
        advent_year = _current_advent_year()
    advent_year = max(MIN_YEAR, min(MAX_YEAR, advent_year))
    cal, months = _daily_year_days(advent_year)
    return render_template(
        "daily.html",
        advent_year=advent_year,
        cal=cal,
        months=months,
        show_commemorations=_show_commemorations(),
        min_year=MIN_YEAR,
        max_year=MAX_YEAR,
        series_choices=ALL_SERIES_CHOICES,
    )


@app.route("/daily/pdf")
def daily_pdf():
    """Printable PDF of the full-year daily lectionary."""
    try:
        advent_year = int(request.args.get("year", _current_advent_year()))
    except ValueError:
        advent_year = _current_advent_year()
    advent_year = max(MIN_YEAR, min(MAX_YEAR, advent_year))
    cal, months = _daily_year_days(advent_year)

    from pdf_gen import build_daily_pdf
    buf = build_daily_pdf(advent_year, months)
    filename = f"LSB_Daily_Lectionary_{advent_year}-{advent_year+1}.pdf"
    return send_file(buf, mimetype="application/pdf",
                     as_attachment=True, download_name=filename)


@app.route("/export/ical")
def export_ical():
    """Download a .ics file for one complete church year."""
    from liturgical_calendar.ical_export import build_ical_year
    try:
        advent_year = int(request.args.get("year", _current_advent_year()))
    except ValueError:
        advent_year = _current_advent_year()
    lectionary    = request.args.get("lectionary", "three_year")
    include_daily = request.args.get("daily", "0") == "1"
    include_civil = request.args.get("civil", "0") == "1"
    include_minor = request.args.get("minor", "1") == "1"   # German orders only

    ics_bytes = build_ical_year(advent_year, lectionary,
                                include_daily=include_daily,
                                include_civil=include_civil,
                                include_minor=include_minor)
    if lectionary in GERMAN_LECTIONARIES:
        filename = f"German_Lectionary_{advent_year}-{advent_year+1}_{lectionary}.ics"
    else:
        lect_tag  = "3yr" if lectionary == "three_year" else "1yr"
        filename  = f"LCMS_Lectionary_{advent_year}-{advent_year+1}_{lect_tag}.ics"
    return send_file(
        io.BytesIO(ics_bytes),
        mimetype="text/calendar",
        as_attachment=True,
        download_name=filename,
    )


@app.route("/export/ical/subscribe")
def export_ical_subscribe():
    """
    Live webcal:// subscription endpoint.
    Always returns the current + next church year so subscribers' calendars
    auto-update without re-importing.
    """
    from liturgical_calendar.ical_export import build_ical_subscription
    lectionary    = request.args.get("lectionary", "three_year")
    include_daily = request.args.get("daily", "0") == "1"
    include_civil = request.args.get("civil", "0") == "1"
    include_minor = request.args.get("minor", "1") == "1"   # German orders only
    ics_bytes  = build_ical_subscription(lectionary, include_daily=include_daily,
                                         include_civil=include_civil,
                                         include_minor=include_minor)
    response   = app.response_class(
        ics_bytes,
        mimetype="text/calendar",
    )
    # Tell calendar clients to refresh daily
    response.headers["Content-Disposition"] = "inline"
    response.headers["Cache-Control"] = "no-cache, max-age=86400"
    return response


# ---------------------------------------------------------------------------
# Almanac — calendar and lunar utilities
# ---------------------------------------------------------------------------

ALMANAC_MIN_YEAR = 30      # back to apostolic times (Julian calendar)
ALMANAC_MAX_YEAR = 2200

_MONTHS = ["", "January", "February", "March", "April", "May", "June",
           "July", "August", "September", "October", "November", "December"]


def _fmt_date(d, julian: bool, with_year: bool = False, with_weekday: bool = True):
    """Format a (proleptic-Gregorian) date in the era-appropriate calendar."""
    from liturgical_calendar.almanac.convert import gregorian_to_julian
    if julian:
        y, m, day = gregorian_to_julian(d)
    else:
        y, m, day = d.year, d.month, d.day
    wd = d.strftime("%a") + ", " if with_weekday else ""
    yr = f", {y}" if with_year else ""
    return f"{wd}{_MONTHS[m]} {day}{yr}"


@app.route("/almanac")
def almanac():
    """Hub page linking the calendar/lunar tools."""
    return render_template("almanac.html", year=date.today().year)


@app.route("/almanac/moon")
def almanac_moon():
    """Moon phases for a year: full/new lists, blue moons, and the
    ecclesiastical-vs-astronomical comparison behind the date of Easter.

    Works back to apostolic times: before the 1582 reform, dates are shown on
    the Julian calendar and the astronomical positions are approximate (the
    lunar series drifts ~a day across two millennia)."""
    from liturgical_calendar.almanac import moon, computus
    from liturgical_calendar.almanac.icons import phase_icon, moon_svg
    from markupsafe import Markup

    try:
        year = int(request.args.get("year", date.today().year))
    except ValueError:
        year = date.today().year
    year = max(ALMANAC_MIN_YEAR, min(ALMANAC_MAX_YEAR, year))
    julian = year < computus.GREGORIAN_START_YEAR

    events = []
    for p in moon.phases_in_range(date(year, 1, 1), date(year, 12, 31)):
        events.append({
            "phase":   p.phase,
            "icon":    Markup(phase_icon(p.phase, size=30)),
            "date":    _fmt_date(p.dt.date(), julian),
            "time":    p.dt.strftime("%H:%M") + " UT",
        })

    blue = []
    for b in moon.blue_moons(year):
        blue.append({
            "kind": b["kind"],
            "date": _fmt_date(b["date"], julian, with_weekday=False),
            "season": b.get("season", ""),
        })

    cmp = computus.easter_moon_comparison(year)
    comparison = {
        "golden_number":   cmp["golden_number"],
        "eccl_equinox":    _fmt_date(cmp["ecclesiastical_equinox"], julian, with_weekday=False),
        "eccl_full_moon":  _fmt_date(cmp["ecclesiastical_full_moon"], julian, with_weekday=False),
        "astro_full_moon": _fmt_date(cmp["astronomical_full_moon"], julian, with_weekday=False),
        "astro_time":      cmp["astronomical_full_moon_ut"].strftime("%H:%M UT"),
        "delta_days":      cmp["delta_days"],
        "easter":          _fmt_date(cmp["easter"], julian, with_year=True, with_weekday=False),
        "full_icon":       Markup(moon_svg(1.0, True, size=30, label="Full moon")),
    }

    return render_template(
        "almanac_moon.html",
        year=year,
        julian=julian,
        before_nicaea=cmp["before_nicaea"],
        events=events,
        full_count=sum(1 for e in events if e["phase"] == moon.FULL_MOON),
        new_count=sum(1 for e in events if e["phase"] == moon.NEW_MOON),
        blue_moons=blue,
        comparison=comparison,
        min_year=ALMANAC_MIN_YEAR,
        max_year=ALMANAC_MAX_YEAR,
        prev_year=max(ALMANAC_MIN_YEAR, year - 1),
        next_year=min(ALMANAC_MAX_YEAR, year + 1),
    )


@app.route("/almanac/easter")
def almanac_easter():
    """Date of Easter and the movable feasts over a year range.

    Three modes: 'compare' (Western vs Eastern, with the gap in days),
    'western', and 'eastern' (a full movable-feast table for one tradition).
    Pre-1583 rows are shown on the Julian calendar."""
    from datetime import timedelta
    from liturgical_calendar.almanac import computus

    mode = request.args.get("mode", "compare")
    if mode not in ("compare", "western", "eastern"):
        mode = "compare"

    def _int(name, default):
        try:
            return int(request.args.get(name, default))
        except ValueError:
            return default

    start = _int("start", date.today().year)
    end = _int("end", start + 24)
    start = max(ALMANAC_MIN_YEAR, min(ALMANAC_MAX_YEAR, start))
    end = max(ALMANAC_MIN_YEAR, min(ALMANAC_MAX_YEAR, end))
    if end < start:
        start, end = end, start
    if end - start > 199:                    # keep the table bounded
        end = start + 199

    # The movable feasts to show in single-tradition mode, in liturgical order.
    feast_cols = [
        ("Septuagesima", "septuagesima"), ("Ash Wednesday", "ash_wednesday"),
        ("Easter", "easter"), ("Ascension", "ascension"),
        ("Pentecost", "pentecost"), ("Trinity", "trinity"),
    ]

    rows = []
    coincidences = 0
    if mode == "compare":
        for y in range(start, end + 1):
            julian = y < computus.GREGORIAN_START_YEAR
            east = computus.orthodox_easter(y)
            west = east if julian else computus.gregorian_easter(y)
            gap = (east - west).days
            if gap == 0:
                coincidences += 1
            rows.append({
                "year": y,
                "western": _fmt_date(west, julian, with_weekday=False),
                "eastern": _fmt_date(east, julian, with_weekday=False),
                "gap": gap,
                "same": gap == 0,
            })
    else:
        for y in range(start, end + 1):
            julian = y < computus.GREGORIAN_START_YEAR
            if mode == "eastern" or julian:
                base = computus.orthodox_easter(y)
            else:
                base = computus.gregorian_easter(y)
            cells = [_fmt_date(base + timedelta(days=computus.MOVABLE_OFFSETS[key]),
                               julian, with_weekday=False)
                     for _, key in feast_cols]
            rows.append({"year": y, "cells": cells})

    return render_template(
        "almanac_easter.html",
        mode=mode,
        start=start,
        end=end,
        rows=rows,
        feast_headers=[label for label, _ in feast_cols],
        coincidences=coincidences,
        spans_julian=start < computus.GREGORIAN_START_YEAR,
        min_year=ALMANAC_MIN_YEAR,
        max_year=ALMANAC_MAX_YEAR,
    )


ALMANAC_PASSOVER_MIN = -1499      # 1500 BC — the calculator's floor
ALMANAC_PASSOVER_MAX = 2200


def _astro_year(num: int, era: str) -> int:
    """(number, 'BC'|'AD') -> astronomical year numbering (0 = 1 BC)."""
    return num if era == "AD" else 1 - num


def _year_label(astro: int) -> str:
    return f"AD {astro}" if astro > 0 else f"{1 - astro} BC"


@app.route("/almanac/passover")
def almanac_passover():
    """Astronomical Passover (the spring / Paschal full moon) reconstructed from
    the Exodus era to the present. The Hebrew calendar was observational, so this
    is an astronomical reconstruction, not a calendar record."""
    from liturgical_calendar.almanac import moon

    def _int(name, default):
        try:
            return int(request.args.get(name, default))
        except (ValueError, TypeError):
            return default

    s_era = request.args.get("s_era", "BC")
    e_era = request.args.get("e_era", "BC")
    s_era = s_era if s_era in ("BC", "AD") else "BC"
    e_era = e_era if e_era in ("BC", "AD") else "BC"
    s_num = _int("s_num", 1446)        # default: a classic early-Exodus date
    e_num = _int("e_num", 1400)

    start = _astro_year(s_num, s_era)
    end = _astro_year(e_num, e_era)
    start = max(ALMANAC_PASSOVER_MIN, min(ALMANAC_PASSOVER_MAX, start))
    end = max(ALMANAC_PASSOVER_MIN, min(ALMANAC_PASSOVER_MAX, end))
    if end < start:
        start, end = end, start
    if end - start > 199:
        end = start + 199

    rows = []
    for y in range(start, end + 1):
        m = moon.spring_full_moon(y)
        gy, gm, gd = m["gregorian"]
        jy, jm, jd = m["julian"]
        rows.append({
            "year": _year_label(y),
            "weekday": m["weekday"],
            "gregorian": f"{_MONTHS[gm]} {gd}",
            "julian": f"{_MONTHS[jm]} {jd}",
            "time": f"{m['hour']:02d}:{m['minute']:02d} UT",
        })

    return render_template(
        "almanac_passover.html",
        rows=rows,
        s_num=s_num, s_era=s_era, e_num=e_num, e_era=e_era,
        count=len(rows),
    )


@app.route("/almanac/easter-stats")
def almanac_easter_stats():
    """Statistics on the date of Easter over a year range: earliest, latest,
    the full distribution, and how often West and East coincide."""
    from liturgical_calendar.almanac import computus

    def _int(name, default):
        try:
            return int(request.args.get(name, default))
        except (ValueError, TypeError):
            return default

    tradition = request.args.get("tradition", "western")
    if tradition not in ("western", "eastern"):
        tradition = "western"
    # Gregorian computus only makes sense from 1583; default to a long window.
    start = max(1583, _int("start", 1583))
    end = _int("end", 2582)
    end = max(start, min(start + 1999, end))            # cap 2000 years

    fn = computus.orthodox_easter if tradition == "eastern" else computus.gregorian_easter
    counts = {}                                          # (month, day) -> count
    earliest = latest = None
    coincidences = 0
    for y in range(start, end + 1):
        e = fn(y)
        key = (e.month, e.day)
        counts[key] = counts.get(key, 0) + 1
        if earliest is None or (e.month, e.day) < earliest[0]:
            earliest = ((e.month, e.day), y)
        if latest is None or (e.month, e.day) > latest[0]:
            latest = ((e.month, e.day), y)
        if computus.gregorian_easter(y) == computus.orthodox_easter(y):
            coincidences += 1

    total = end - start + 1
    peak = max(counts.values())
    dist = []
    for key in sorted(counts):
        m, d = key
        dist.append({
            "label": f"{_MONTHS[m][:3]} {d}",
            "count": counts[key],
            "pct": round(100 * counts[key] / total, 1),
            "bar": round(100 * counts[key] / peak),       # bar width %
        })
    most_common = max(counts, key=counts.get)

    return render_template(
        "almanac_stats.html",
        tradition=tradition, start=start, end=end, total=total,
        earliest={"date": f"{_MONTHS[earliest[0][0]]} {earliest[0][1]}", "year": earliest[1]},
        latest={"date": f"{_MONTHS[latest[0][0]]} {latest[0][1]}", "year": latest[1]},
        most_common=f"{_MONTHS[most_common[0]]} {most_common[1]}",
        most_common_count=counts[most_common],
        coincidences=coincidences,
        dist=dist,
    )


@app.route("/almanac/convert")
def almanac_convert():
    """Convert a date between the Julian and Gregorian calendars, with the
    Julian Day number and weekday. Works for BC years (astronomical numbering)."""
    import math
    from liturgical_calendar.almanac import convert as cv

    result = error = None
    src = request.args.get("src", "gregorian")
    if src not in ("gregorian", "julian"):
        src = "gregorian"
    y = request.args.get("year")
    m = request.args.get("month")
    d = request.args.get("day")
    if y is not None and m is not None and d is not None:
        try:
            yi, mi, di = int(y), int(m), int(d)
            if not (1 <= mi <= 12 and 1 <= di <= 31):
                raise ValueError
            jd = (cv.julian_to_jd(yi, mi, di) if src == "julian"
                  else cv.gregorian_to_jd(yi, mi, di))
            gy, gm, gd = cv.jd_to_gregorian(jd)
            jy, jm, jd_ = cv.jd_to_julian(jd)
            wd = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday",
                  "Friday", "Saturday"][int(math.floor(jd + 1.5)) % 7]
            result = {
                "weekday": wd,
                "gregorian": f"{_MONTHS[gm]} {int(gd)}, {_year_label(gy)}",
                "julian": f"{_MONTHS[jm]} {int(jd_)}, {_year_label(jy)}",
                "jdn": int(jd + 0.5),
            }
        except (ValueError, TypeError):
            error = "Enter a valid date (month 1–12, day 1–31)."

    # Roman numeral converter (two-way, auto-detects direction).
    rn = request.args.get("rn", "").strip()
    rn_result = rn_error = None
    if rn:
        try:
            if rn.lstrip("-").isdigit():
                rn_result = {"arabic": int(rn),
                             "roman": cv.arabic_to_roman(int(rn))}
            else:
                n = cv.roman_to_arabic(rn)
                rn_result = {"arabic": n, "roman": cv.arabic_to_roman(n)}
        except ValueError:
            rn_error = ("Enter a number from 1 to 3999, or a Roman numeral "
                        "like MMXXVI.")

    return render_template("almanac_convert.html",
                           src=src, year=y or "", month=m or "", day=d or "",
                           result=result, error=error,
                           rn=rn, rn_result=rn_result, rn_error=rn_error)


@app.route("/almanac/help")
def almanac_help():
    """Help & guide: how the tools work and why Easter is hard to calculate."""
    return render_template("almanac_help.html")


@app.route("/almanac/feasts")
def almanac_feasts():
    """All movable feasts for a single year, Western and Eastern."""
    from datetime import timedelta
    from liturgical_calendar.almanac import computus

    try:
        year = int(request.args.get("year", date.today().year))
    except ValueError:
        year = date.today().year
    year = max(ALMANAC_MIN_YEAR, min(ALMANAC_MAX_YEAR, year))
    julian = year < computus.GREGORIAN_START_YEAR

    order = ["septuagesima", "sexagesima", "quinquagesima", "ash_wednesday",
             "lent_1", "palm_sunday", "maundy_thursday", "good_friday",
             "holy_saturday", "easter", "ascension", "pentecost", "trinity",
             "corpus_christi"]
    labels = {
        "septuagesima": "Septuagesima", "sexagesima": "Sexagesima",
        "quinquagesima": "Quinquagesima", "ash_wednesday": "Ash Wednesday",
        "lent_1": "First Sunday in Lent", "palm_sunday": "Palm Sunday",
        "maundy_thursday": "Maundy Thursday", "good_friday": "Good Friday",
        "holy_saturday": "Holy Saturday", "easter": "Easter Day",
        "ascension": "Ascension", "pentecost": "Pentecost",
        "trinity": "Holy Trinity", "corpus_christi": "Corpus Christi",
    }
    west_base = computus.orthodox_easter(year) if julian else computus.gregorian_easter(year)
    east_base = computus.orthodox_easter(year)
    rows = []
    for key in order:
        off = computus.MOVABLE_OFFSETS[key]
        rows.append({
            "name": labels[key],
            "western": _fmt_date(west_base + timedelta(days=off), julian, with_weekday=False),
            "eastern": _fmt_date(east_base + timedelta(days=off), julian, with_weekday=False),
        })

    return render_template("almanac_feasts.html", year=year, rows=rows,
                           julian=julian, same=(west_base == east_base),
                           prev_year=max(ALMANAC_MIN_YEAR, year - 1),
                           next_year=min(ALMANAC_MAX_YEAR, year + 1),
                           min_year=ALMANAC_MIN_YEAR, max_year=ALMANAC_MAX_YEAR)


# ---------------------------------------------------------------------------
# JSON API
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Almanac — Calendar Explorer revivals: Weekday Finder & Date Calculator
# ---------------------------------------------------------------------------

_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday",
             "Friday", "Saturday", "Sunday"]   # index = date.weekday()


@app.route("/almanac/weekday")
def almanac_weekday():
    """Day-of-week for any date, plus when a date next falls on a chosen weekday."""
    import calendar as _cal
    q_date = request.args.get("date", date.today().strftime("%Y-%m-%d"))
    target = request.args.get("weekday", "")
    result = None
    occurrences = None
    error = None
    try:
        d = datetime.strptime(q_date, "%Y-%m-%d").date()
        result = {
            "date": d,
            "date_str": d.strftime("%A, %B %-d, %Y"),
            "weekday": d.strftime("%A"),
            "day_of_year": d.timetuple().tm_yday,
            "iso_week": d.isocalendar()[1],
            "leap": _cal.isleap(d.year),
        }
        if target != "":
            tw = int(target)
            if 0 <= tw <= 6:
                found = []
                yy = d.year
                while len(found) < 10 and yy < d.year + 4000:
                    try:
                        cand = date(yy, d.month, d.day)
                    except ValueError:      # e.g. Feb 29 in a common year
                        yy += 1
                        continue
                    if cand >= d and cand.weekday() == tw:
                        found.append(cand)
                    yy += 1
                occurrences = {"weekday": _WEEKDAYS[tw], "dates": found}
    except (ValueError, TypeError):
        error = "Please enter a valid date."
    return render_template("almanac_weekday.html", q_date=q_date, target=target,
                           weekdays=list(enumerate(_WEEKDAYS)), result=result,
                           occurrences=occurrences, error=error)


@app.route("/almanac/datecalc")
def almanac_datecalc():
    """Days between two dates, or a date shifted by a number of days."""
    mode = request.args.get("mode", "between")
    if mode not in ("between", "offset"):
        mode = "between"
    ctx = {"mode": mode, "result": None, "error": None,
           "d1": request.args.get("d1", date.today().strftime("%Y-%m-%d")),
           "d2": request.args.get("d2", date.today().strftime("%Y-%m-%d")),
           "n": request.args.get("n", "100"),
           "direction": request.args.get("direction", "after")}
    try:
        if mode == "between":
            a = datetime.strptime(ctx["d1"], "%Y-%m-%d").date()
            b = datetime.strptime(ctx["d2"], "%Y-%m-%d").date()
            lo, hi = sorted((a, b))
            total = (hi - lo).days
            # business days (Mon–Fri) strictly between? count days lo<day<=hi
            biz = sum(1 for i in range(1, total + 1)
                      if (lo + timedelta(i)).weekday() < 5)
            ctx["result"] = {
                "kind": "between", "lo": lo, "hi": hi, "total": total,
                "weeks": total // 7, "rem": total % 7, "business": biz,
                "same": a == b,
            }
        else:
            a = datetime.strptime(ctx["d1"], "%Y-%m-%d").date()
            n = int(ctx["n"])
            delta = n if ctx["direction"] == "after" else -n
            res = a + timedelta(delta)
            ctx["result"] = {"kind": "offset", "base": a, "n": n,
                             "direction": ctx["direction"], "date": res,
                             "weekday": res.strftime("%A")}
    except (ValueError, TypeError, OverflowError):
        ctx["error"] = "Please check your dates and number of days."
    return render_template("almanac_datecalc.html", **ctx)


# ---------------------------------------------------------------------------
# Historic Lent — ferial (weekday) lectionary & Passion History
# ---------------------------------------------------------------------------

def _ferial_weeks(cal):
    """Build the Lenten ferial lectionary for one church year, grouped by week,
    with resolved dates and BibleGateway-linked readings."""
    from liturgical_calendar.data import lenten_ferial as LF
    weeks = []
    for wk in LF.LENTEN_WEEKS:
        days = []
        for day in wk["days"]:
            d = LF.resolve_date(day, cal)
            readings = [{
                "label":  r["label"],
                "ref":    r["ref"],
                "url":    bg_url(r["ref"]),
                "mark":   r["mark"],
                "origin": r["origin"],
                "origin_label": LF.ORIGIN_LABELS[r["origin"]],
            } for r in day["readings"]]
            days.append({
                "date":       d,
                "iso":        d.strftime("%Y-%m-%d"),
                "date_str":   d.strftime("%a, %b %-d"),
                "name":       day["name"],
                "is_sunday":  day.get("is_sunday", False),
                "note":       day.get("note"),
                "readings":   readings,
            })
        weeks.append({"key": wk["key"], "name": wk["name"], "days": days})
    return weeks


def _lent_civil_year(raw):
    """Clamp a requested civil year (the year Lent falls in) to a valid range."""
    try:
        year = int(raw)
    except (TypeError, ValueError):
        year = date.today().year
    # Lent's civil year = advent_year + 1; advent_year must be in [MIN_YEAR, MAX_YEAR]
    return max(MIN_YEAR + 1, min(MAX_YEAR, year))


@app.route("/lent")
def lent_hub():
    """Landing page for the historic-Lent tracks (Lutheran tradition)."""
    return render_template("lent.html", year=date.today().year)


@app.route("/lent/ferial")
def lent_ferial():
    """The historic Lenten weekday (ferial) lectionary as a reference table."""
    from liturgical_calendar.data import lenten_ferial as LF
    year = _lent_civil_year(request.args.get("year"))
    cal = get_calendar(year - 1)          # Lent falls in advent_year + 1
    weeks = _ferial_weeks(cal)
    return render_template(
        "lenten_ferial.html",
        year=year,
        weeks=weeks,
        ash_wednesday=cal.ash_wednesday,
        good_friday=cal.good_friday,
        mark_legend=LF.MARK_LEGEND,
        origin_labels=LF.ORIGIN_LABELS,
        holy_week_note=LF.HOLY_WEEK_NOTE,
        source_citation=LF.SOURCE_CITATION,
        prev_year=max(MIN_YEAR + 1, year - 1),
        next_year=min(MAX_YEAR, year + 1),
        min_year=MIN_YEAR + 1,
        max_year=MAX_YEAR,
    )


def _ferial_day_result(d):
    """Find the Lenten ferial day for a date and build a day-card result dict.
    Returns (result, week_name) or (None, None) if the date is not a ferial day."""
    from liturgical_calendar.data import lenten_ferial as LF
    ay = d.year if d >= advent1_for_year(d.year) else d.year - 1
    if not (MIN_YEAR <= ay <= MAX_YEAR):
        return None, None
    cal = get_calendar(ay)
    for week, day in LF.iter_days():
        if LF.resolve_date(day, cal) != d:
            continue
        readings_parsed = [{
            "label": r["label"], "ref": r["ref"], "url": bg_url(r["ref"]),
            "alts": [], "alt_urls": [],
            "mark": r["mark"], "origin": r["origin"],
            "origin_label": LF.ORIGIN_LABELS[r["origin"]],
        } for r in day["readings"]]
        result = {
            "date": d,
            "date_str": d.strftime("%A, %B %-d, %Y"),
            "slot": day["slot"],
            "name": day["name"],
            "season": "Lent",
            "color": "Purple",
            "color_class": season_color_class("Purple"),
            "church_year": f"{ay}–{ay + 1}",
            "series": "",
            "readings_parsed": readings_parsed,
            "note": day.get("note"),
            "is_sunday": day.get("is_sunday", False),
            "collect": None, "introit": None, "gradual": None,
            "hymn_of_the_day": None, "daily": None, "minor_feast": None,
            "source": LF.SOURCE_CITATION,
        }
        # Historic Western introit + collect for the weekday Masses
        # (Sundays draw theirs from one_year_propers; Good Friday has none).
        from liturgical_calendar.data import lenten_ferial_propers as LFP
        propers = None if day.get("is_sunday") else LFP.propers_for_slot(day["slot"])
        if propers:
            result["introit"] = propers["introit"]
            result["collect"] = propers["collect"]
            result["propers_note"] = propers.get("note")
            result["propers_label"] = LFP.PROVENANCE_LABEL
            result["propers_source"] = propers["source"]
            result["source"] = f"{LF.SOURCE_CITATION} {LFP.SOURCE_CITATION}"
        elif day["slot"] == "good_friday_fer":
            result["propers_note"] = LFP.GOOD_FRIDAY_NOTE
        return result, week["name"]
    return None, None


@app.route("/lent/ferial/<date_str>")
def lent_ferial_day(date_str):
    """A printable day card for a single Lenten ferial day."""
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        abort(404)
    result, week_name = _ferial_day_result(d)
    if result is None:
        abort(404)
    from liturgical_calendar.data import lenten_ferial as LF
    return render_template(
        "lent_ferial_day.html",
        result=result, week_name=week_name, date_str=date_str,
        origin_labels=LF.ORIGIN_LABELS,
        og_title=f"{result['name']} — {result['date_str']}",
        og_description=f"Historic Lenten weekday readings for {result['date_str']}.",
    )


@app.route("/lent/ferial/<date_str>/pdf")
def lent_ferial_day_pdf(date_str):
    """One-page printable card for a single Lenten ferial day."""
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        abort(404)
    result, _ = _ferial_day_result(d)
    if result is None:
        abort(404)
    from pdf_gen import build_day_card_pdf
    buf = build_day_card_pdf(result, "one_year", violet_advent=True)
    return send_file(buf, mimetype="application/pdf", as_attachment=True,
                     download_name=f"Lenten_Ferial_{date_str}.pdf")


@app.route("/lent/passion")
def lent_passion():
    """The CSB 1917 Passion History — seven Parts, with a schedule toggle.

    Under a German order (?lectionary=ogtl|selk) the Passion page is the 1888 Kirchen-Gesangbuch
    harmony instead; ?view=csb keeps the CSB page reachable there too, with a link back."""
    from liturgical_calendar.data import passion_history as PH
    lectionary = request.args.get("lectionary", "")
    german = lectionary if lectionary in GERMAN_PASSION_LECTIONARIES else ""
    if german and request.args.get("view") != "csb":
        return redirect(f"/lent/passionsharmonie?lectionary={german}")
    # Extra query string for the German view's own links; empty (no bytes) for the LSB series.
    lect_qs = f"&lectionary={german}&view=csb" if german else ""
    schedule = request.args.get("schedule", "wednesdays")
    if schedule not in PH.SCHEDULES:
        schedule = "wednesdays"
    year = _lent_civil_year(request.args.get("year"))
    cal = get_calendar(year - 1)
    rows = []
    for part, label, d in PH.resolve_schedule(schedule, cal):
        rows.append({
            "part":      part,
            "day_label": label,
            "date":      d,
            "date_str":  d.strftime("%a, %b %-d"),
            "readings":  [{"ref": r, "url": bg_url(r, PH.BIBLE_VERSION)} for r in part["refs"]],
        })
    return render_template(
        "passion_history.html",
        german=german,
        lect_qs=lect_qs,
        year=year,
        schedule=schedule,
        schedules=PH.SCHEDULES,
        rows=rows,
        rubrics=PH.CSB_RUBRICS,
        scan_url=PH.SCAN_URL,
        bible_version=PH.BIBLE_VERSION,
        source_citation=PH.SOURCE_CITATION,
        prev_year=max(MIN_YEAR + 1, year - 1),
        next_year=min(MAX_YEAR, year + 1),
        min_year=MIN_YEAR + 1,
        max_year=MAX_YEAR,
    )


GERMAN_PASSION_LECTIONARIES = ("ogtl", "selk", "wue")


def _passionsharmonie_data():
    """The 1888 Kirchen-Gesangbuch Passion harmony as one plain structure (page + API)."""
    from liturgical_calendar.data import passionsharmonie_1888 as PHG
    return {
        "title": PHG.TITLE,
        "title_fraktur": PHG.TITLE_FRAKTUR,
        "edition": PHG.EDITION,
        "citation": PHG.SOURCE_CITATION,
        "scan_url": PHG.SCAN_URL,
        "public_domain": True,
        "schedule": None,
        "schedule_note": "The source prints five Lectionen without assigning them to days.",
        "word_count": PHG.WORD_COUNT,
        "lectionen": [
            {"n": L["n"], "anchor": L["anchor"], "heading": L["heading"],
             "paragraphs": list(L["paragraphs"]),
             # the same text with the long s (ſ) of the 1888 print, for a Fraktur display
             "heading_fraktur": L["heading_fraktur"],
             "paragraphs_fraktur": list(L["paragraphs_fraktur"])}
            for L in PHG.LECTIONEN
        ],
    }


@app.route("/lent/passionsharmonie")
def lent_passionsharmonie():
    """The German Passion harmony of the Kirchen-Gesangbuch (St. Louis, 1888), five Lectionen."""
    lectionary = request.args.get("lectionary", "")
    german = lectionary if lectionary in GERMAN_PASSION_LECTIONARIES else ""
    return render_template("passionsharmonie.html", ph=_passionsharmonie_data(), german=german)


@app.route("/api/passionsharmonie")
def api_passionsharmonie():
    """The 1888 Passion harmony as JSON: title, edition, citation, five Lectionen with paragraphs."""
    return jsonify(_passionsharmonie_data())


@app.route("/lent/sources")
def lent_sources():
    """Documentation: where these readings come from — Roman vs. Lutheran."""
    from liturgical_calendar.data import lenten_ferial as LF
    return render_template(
        "lent_sources.html",
        mark_legend=LF.MARK_LEGEND,
        origin_labels=LF.ORIGIN_LABELS,
        holy_week_note=LF.HOLY_WEEK_NOTE,
    )


# ---------------------------------------------------------------------------
# Löhe's Martyrologium (Nürnberg, 1868): a reading for every day of the year
# ---------------------------------------------------------------------------

MT_MONTHS_EN = ["", "January", "February", "March", "April", "May", "June",
                "July", "August", "September", "October", "November", "December"]
MT_DAYS_IN_MONTH = [0, 31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]   # 29 Feb: a page, no entry


def _mt_label(m: int, d: int) -> str:
    """"25 December"."""
    return f"{d} {MT_MONTHS_EN[m]}"


def _mt_teaser(en: str, words: int = 30) -> str:
    """The first ~30 words of the English, plain text (for the month page)."""
    ws = MT.plain(en).replace(" / ", " ").split()
    return " ".join(ws) if len(ws) <= words else " ".join(ws[:words]) + " …"


def _mt_neighbour(md) -> dict:
    m, d = md
    e = MT.entry(m, d)
    return {"month": m, "day": d, "label": _mt_label(m, d), "url": f"/martyrologium/{m}/{d}",
            "title_en": e["title_en"] if e else "", "title_de": e["title_de"] if e else ""}


def _mt_entry_json(e: dict) -> dict:
    """One day as JSON: the stored entry plus plain-text forms, the scan link and neighbours."""
    out = dict(e)
    out["scan_url"] = MT.scan_url(e["scan"])
    out["de_plain"] = MT.plain(e["de"])
    out["en_plain"] = MT.plain(e["en"])
    out["url"] = f"/martyrologium/{e['month']}/{e['day']}"
    prev, nxt = MT.neighbours(e["month"], e["day"])
    out["prev"] = {"month": prev[0], "day": prev[1]}
    out["next"] = {"month": nxt[0], "day": nxt[1]}
    return out


# The book as PDF files in static/martyrologium/ (copied in by hand; a missing file is left out).
MT_PDFS = [
    ("loehe-martyrologium-1868-german-english.pdf", "German and English side by side, the German in Fraktur"),
    ("loehe-martyrologium-1868-german-fraktur.pdf", "German, in Fraktur"),
    ("loehe-martyrologium-1868-german.pdf", "German, in roman type"),
    ("loehe-martyrologium-1868-english.pdf", "English"),
]
MT_ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]


def _mt_pdfs() -> list:
    """The PDF downloads that exist, with their size in MB (read from the file at render time)."""
    out = []
    for fname, label in MT_PDFS:
        path = os.path.join(app.static_folder, "martyrologium", fname)
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        out.append({"url": f"/static/martyrologium/{fname}", "label": label, "file": fname,
                    "mb": f"{size / 1_000_000:.1f}"})
    return out


_MT_REF = re.compile(r"[IVX]+,\s*\d+")


def _mt_register_refs(r: dict) -> dict:
    """The date reference of one register entry as safe HTML: German (the printed reference, each
    part linked to its day; a reference the print lacks but the book supplies is shown in brackets)
    and English ("16 April", linked); plus the day the book has the name on where the print differs."""
    days = MT.register_dates(r)
    link = lambda m, d, text, title: Markup('<a href="/martyrologium/{}/{}" title="{}">{}</a>').format(
        m, d, title, text)
    printed = r.get("ref_de") or ""
    if not days:
        de = Markup("{}").format(printed)
    elif not printed:
        de = Markup('<span title="No date is printed here; see the note">[{}]</span>').format(
            Markup("; ").join(link(m, d, f"{MT_ROMAN[m]}, {d}", _mt_label(m, d)) for m, d in days))
    elif len(days) == 1:
        de = link(days[0][0], days[0][1], printed, _mt_label(*days[0]))
    else:
        parts = list(_MT_REF.finditer(printed))
        if len(parts) == len(days):
            de, pos = Markup(""), 0
            for (m, d), mo in zip(days, parts):
                de += Markup("{}").format(printed[pos:mo.start()]) + link(m, d, mo.group(0), _mt_label(m, d))
                pos = mo.end()
            de += Markup("{}").format(printed[pos:])
        else:
            de = Markup("{} ").format(printed) + Markup("; ").join(
                link(m, d, f"{MT_ROMAN[m]}, {d}", _mt_label(m, d)) for m, d in days)
    en = Markup("; ").join(link(m, d, _mt_label(m, d), f"{MT_ROMAN[m]}, {d}") for m, d in days)
    bd = r.get("book_date")
    book = ({"url": f"/martyrologium/{bd[0]}/{bd[1]}", "label": _mt_label(*bd)} if bd else None)
    return {"ref_de_html": de, "ref_en_html": en, "book": book}


def _mt_register_json(r: dict) -> dict:
    """One register entry as JSON: the stored line plus plain text, the scan link and day links."""
    out = dict(r)
    out["scan_url"] = MT.scan_url(r["scan"])
    out["de_plain"] = MT.plain(r["de"])
    out["en_plain"] = MT.plain(r["en"])
    out["urls"] = [f"/martyrologium/{m}/{d}" for m, d in MT.register_dates(r)]
    return out


@app.route("/martyrologium")
def martyrologium_hub():
    """Löhe's Martyrologium: what the book is, today's reading, the twelve months, the extra pages."""
    today = date.today()
    e = MT.for_date(today)
    return render_template("martyrologium_hub.html", meta=MT.meta(), months=MT.months(),
                           months_en=MT_MONTHS_EN, today_entry=e, today_label=_mt_label(today.month, today.day),
                           today_url=f"/martyrologium/{today.month}/{today.day}", pdfs=_mt_pdfs())


@app.route("/martyrologium/today")
def martyrologium_today():
    """Redirect to today's day page (29 February lands on the page that says the book has none)."""
    today = date.today()
    return redirect(f"/martyrologium/{today.month}/{today.day}")


@app.route("/martyrologium/vorwort")
def martyrologium_preface():
    """Löhe's preface, headed by the title page and the Hebrews 12 page of the 1868 book."""
    return render_template("martyrologium_preface.html", meta=MT.meta(), front=MT.front(),
                           preface=MT.preface(), scan_url=MT.scan_url)


@app.route("/martyrologium/namen")
def martyrologium_names():
    """Löhe's list of the calendar names, one line per day, each linking to its day page."""
    lines = MT.names()
    return render_template("martyrologium_names.html", meta=MT.meta(), lines=lines,
                           heading_de=lines[0].get("title_de", ""), heading_en=lines[0].get("title_en", ""),
                           months_en=MT_MONTHS_EN, scan_url=MT.scan_url,
                           has_f=any(L.get("de_f") for L in lines))


@app.route("/martyrologium/register")
def martyrologium_register():
    """Löhe's alphabetical index of the calendar names: letter by letter, each entry linking to its day."""
    rows = MT.register()
    head = next((r for r in rows if r.get("kind") == "heading"), {})
    letters = []                     # [{"letter": "A", "page": 235, "scan": 239, "entries": […]}]
    for r in rows:
        if r.get("kind") == "heading":
            continue
        if not letters or letters[-1]["letter"] != r["letter"]:
            letters.append({"letter": r["letter"], "page": r["page"], "scan": r["scan"], "entries": []})
        letters[-1]["entries"].append(dict(r, **_mt_register_refs(r)))
    pages = [r["page"] for r in rows]
    return render_template("martyrologium_register.html", meta=MT.meta(), letters=letters,
                           heading_de=head.get("de", "").rstrip("."), heading_en=head.get("en", "").rstrip("."),
                           first_page=min(pages), last_page=max(pages),
                           first_scan=min(r["scan"] for r in rows), scan_url=MT.scan_url,
                           has_f=any(r.get("de_f") for r in rows))


@app.route("/martyrologium/zeittafel")
def martyrologium_table():
    """Löhe's chronological table; the two-column Occident/Orient stretch is grouped side by side."""
    blocks = []                      # {"kind": "line", "row": …} or {"kind": "cols", "left": […], "right": […]}
    for row in MT.table():
        col = row.get("col")
        if col:
            if not blocks or blocks[-1]["kind"] != "cols":
                blocks.append({"kind": "cols", "left": [], "right": []})
            blocks[-1][col].append(row)
        else:
            blocks.append({"kind": "line", "row": row})
    return render_template("martyrologium_table.html", meta=MT.meta(), blocks=blocks, scan_url=MT.scan_url,
                           has_f=any(r.get("de_f") for r in MT.table()))


@app.route("/martyrologium/<int:month>")
def martyrologium_month(month):
    """One month: Löhe's heading, then every day (number, title, a short English teaser)."""
    M = MT.month(month)
    if M is None:
        abort(404)
    days = [{"day": e["day"], "title_en": e["title_en"], "title_de": e["title_de"],
             "teaser": _mt_teaser(e["en"]), "url": f"/martyrologium/{month}/{e['day']}"}
            for e in M["entries"]]
    prev_m, next_m = (month - 2) % 12 + 1, month % 12 + 1
    return render_template("martyrologium_month.html", meta=MT.meta(), M=M, days=days,
                           month_en=MT_MONTHS_EN[month], has_leap=(month == 2),
                           prev_m={"n": prev_m, "name": MT_MONTHS_EN[prev_m]},
                           next_m={"n": next_m, "name": MT_MONTHS_EN[next_m]})


@app.route("/martyrologium/<int:month>/<int:day>")
def martyrologium_day(month, day):
    """One day: date and title, previous/next, Löhe's text with the English, the notes, the scan.
    29 February: a short page (the 1868 book has no entry). Invalid dates: 404."""
    if not (1 <= month <= 12 and 1 <= day <= MT_DAYS_IN_MONTH[month]):
        abort(404)
    prev, nxt = MT.neighbours(month, day)
    e = MT.entry(month, day)
    return render_template("martyrologium_day.html", meta=MT.meta(), e=e, month=month, day=day,
                           label=_mt_label(month, day), month_en=MT_MONTHS_EN[month],
                           prev=_mt_neighbour(prev), next=_mt_neighbour(nxt),
                           scan_url=MT.scan_url(e["scan"]) if e else None)


@app.route("/api/martyrologium")
def api_martyrologium():
    """Löhe's Martyrologium as JSON: meta, the month headings and the title of every day."""
    return jsonify({
        "meta": MT.meta(),
        "months": [{"month": M["month"], "heading_de": M["heading_de"], "heading_en": M["heading_en"],
                    "days": [{"day": e["day"], "title_de": e["title_de"], "title_en": e["title_en"]}
                             for e in M["entries"]]}
                   for M in MT.months()],
        "register": {"entries": sum(1 for r in MT.register() if r.get("kind") != "heading"),
                     "url": "/api/martyrologium/register"},
    })


@app.route("/api/martyrologium/register")
def api_martyrologium_register():
    """Löhe's alphabetical index as JSON: heading, then every entry with its day link(s) and scan."""
    rows = MT.register()
    head = next((r for r in rows if r.get("kind") == "heading"), {})
    return jsonify({"heading_de": head.get("de", ""), "heading_en": head.get("en", ""),
                    "entries": [_mt_register_json(r) for r in rows if r.get("kind") != "heading"]})


@app.route("/api/martyrologium/<int:month>")
def api_martyrologium_month(month):
    """One month as JSON: heading and every day in full."""
    M = MT.month(month)
    if M is None:
        return jsonify({"error": "Month must be 1–12."}), 404
    return jsonify({"month": month, "heading_de": M["heading_de"], "heading_en": M["heading_en"],
                    "entries": [_mt_entry_json(e) for e in M["entries"]]})


@app.route("/api/martyrologium/<int:month>/<int:day>")
def api_martyrologium_day(month, day):
    """One day as JSON: titles, de, de_f, en, notes, page, scan_url, de_plain, en_plain."""
    e = MT.entry(month, day)
    if e is None:
        if (month, day) == (2, 29):
            return jsonify({"error": "The 1868 Martyrologium has no entry for 29 February."}), 404
        return jsonify({"error": "No such date."}), 404
    return jsonify(_mt_entry_json(e))


@app.route("/psalms")
def psalms_page():
    """The Psalter over the days of the month (The Lutheran Hymnal, 1941, p. 166)."""
    return render_template("psalms.html", rows=DP.table(), short_rows=DP.short_month_rows(), source=DP.SOURCE)


@app.route("/api/psalms/<date_str>")
def api_psalms_day(date_str):
    """The morning and evening psalms for one date as JSON."""
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"error": "Invalid date format. Use YYYY-MM-DD."}), 400
    spans = DP.spans_for_date(d)
    row = {DP.FEBRUARY_28: "psalms-short-feb28",
           DP.THIRTIETH_OF_SHORT_MONTH: "psalms-short-30"}.get(spans, f"psalms-day-{d.day}")
    return jsonify(dict(DP.for_date(d), date=d.isoformat(), source=DP.SOURCE, row=row))


def _event_to_json(ev: dict) -> dict:
    """Serialize an event dict for the JSON API."""
    out = dict(ev)
    out["date"] = ev["date"].isoformat()
    return out


@app.route("/api/calendar/<int:year>")
def api_calendar(year):
    """Full church year as JSON. ?lectionary=three_year|one_year &minor=0|1"""
    if not (MIN_YEAR <= year <= MAX_YEAR):
        return jsonify({"error": f"Year must be between {MIN_YEAR} and {MAX_YEAR}."}), 400
    lectionary    = request.args.get("lectionary", "three_year")
    include_minor = request.args.get("minor", "1") == "1"
    cal = get_calendar(year)
    events = cal.all_events(include_minor=include_minor, lectionary=lectionary)
    return jsonify({
        "church_year": f"{year}-{year+1}",
        "series":      cal.series,
        "lectionary":  lectionary,
        "events":      [_event_to_json(ev) for ev in events],
    })


@app.route("/api/day/<date_str>")
def api_day(date_str):
    """Liturgical info for a single date as JSON. ?lectionary=three_year|one_year"""
    lectionary = request.args.get("lectionary", "three_year")
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"error": "Invalid date format. Use YYYY-MM-DD."}), 400
    result, error = _lookup_result(d, lectionary)
    if result is None:
        return jsonify({"error": error}), 404
    out = dict(result)
    out["date"] = d.isoformat()
    if out.get("governing_date"):
        out["governing_date"] = out["governing_date"].isoformat()
    return jsonify(out)


if __name__ == "__main__":
    # Local / Mac-app launch. The Docker container uses Gunicorn (see Dockerfile);
    # locally we prefer waitress (production-grade, pure Python, launchd-friendly)
    # and fall back to the Flask dev server if it isn't installed.
    try:
        from waitress import serve
        print("Serving on http://127.0.0.1:5765 (waitress)")
        serve(app, host="127.0.0.1", port=5765, threads=8)
    except ImportError:
        app.run(debug=False, port=5765)
