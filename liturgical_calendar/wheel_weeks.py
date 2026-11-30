"""
wheel_weeks.py — Render the church year as a 52/53-week concentric calendar wheel (SVG).

Each radial spoke is one liturgical week (Advent 1 through the Saturday before
the next Advent 1), advancing clockwise from 9 o'clock so Lent falls near the
top and the Season after Pentecost / Trinity spans the lower half.

Seven concentric day rings run from **Sunday outermost** (2x weekday depth to
carry the Sunday's name) down to **Saturday innermost**, framed by:

    * an inner month ring (JANUARY ... DECEMBER) aligned to the dates;
    * a centre medallion with the Agnus Dei emblem and motto;
    * an outer season band (Advent, Christmas, Epiphany, [Pre-Lent], Lent,
      Holy Week, Easter, Pentecost, Season after Pentecost / Trinity);
    * an outermost "Three Times" band (The Time of Christmas, The Time of
      Easter, The Time of the Church).

Output is a single deterministic, self-contained SVG string sharing palette,
fonts, and geometry helpers with ``liturgical_calendar.wheel``.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from html import escape

from liturgical_calendar.calculator import (
    WEEKDAY_OBSERVANCE_SLOTS,
    _sanctoral_feast_for_date,
)
from liturgical_calendar.data.commemorations import (
    commemoration_for_date,
    format_commemoration,
)
from liturgical_calendar.wheel import (
    COLOR_HEX,
    CREAM,
    GOLD,
    INK,
    _SEASON_BAND,
    _SEASON_LABEL,
    _agnus_dei_placeholder,
    _annular_sector,
    _arc_between,
    _fmt,
    _luminance,
    _polar,
    _text_on,
    default_emblem_data_uri,
    lectionary_footer,
)

# Fixed English names so SVG output never depends on server locale.
_WEEKDAY_NAMES = (
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
)
_MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
_RING_ABBR = ("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT")

_FONT_SERIF = "Georgia, 'Liberation Serif', 'Times New Roman', 'DejaVu Serif', serif"

# The three overarching "Times" of the Lutheran church year.
_SEASON_TO_TIME = {
    "Advent":        "The Time of Christmas",
    "Christmas":     "The Time of Christmas",
    "Epiphany":      "The Time of Christmas",
    "Pre-Lent":      "The Time of Easter",
    "Gesima":        "The Time of Easter",
    "Lent":          "The Time of Easter",
    "Holy Week":     "The Time of Easter",
    "Easter":        "The Time of Easter",
    "Pentecost":     "The Time of Easter",
    "Ordinary Time": "The Time of the Church",
    "Trinity":       "The Time of the Church",
    "End of the Church Year": "The Time of the Church",   # German orders
}

_TIME_BAND = {
    "The Time of Christmas": "#eae0cc",
    "The Time of Easter":    "#efe6d2",
    "The Time of the Church": "#e6dcc6",
}

# Direct engine slots that are flagged minor in all_events().
_MINOR_DIRECT_SLOTS = WEEKDAY_OBSERVANCE_SLOTS | {
    "holy_innocents",
    "new_years_eve",
    "thanksgiving",
}

# Slots where a fixed festival overrides a Sunday in date_to_slot() even though
# the Sunday is primary when minor feasts are excluded.
_SUNDAY_MINOR_OVERRIDES = frozenset({"holy_innocents", "new_years_eve"})

# Slots whose single-day festival colour should not bleed onto subsequent
# ordinary weekdays when calculator.lookup() walks back to the prior slot.
_NON_GOVERNING_SLOTS = frozenset({"holy_innocents", "st_michael"})

# Subtle alternating tones for the inner month ring (matches site warm palette).
_MONTH_FILL_A = "#e8dec8"
_MONTH_FILL_B = "#dfd3b8"
_MONTH_ABBR_UPPER = (
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
)


# ---------------------------------------------------------------------------
# Text measurement and deterministic word-wrapping
# ---------------------------------------------------------------------------
def _char_width_em(ch: str) -> float:
    if ch in "ilIjtfr1|.,':;!()[]":
        return 0.34
    if ch in " -\u2013":
        return 0.30
    if ch in "mwMW":
        return 0.88
    if ch.isupper():
        return 0.68
    if ch.isdigit():
        return 0.58
    return 0.52


def _est_text_width(text: str, font_size: float, bold: bool = False) -> float:
    """Conservative width estimate in SVG units across serif renderers."""
    em = sum(_char_width_em(c) for c in text)
    weight = 1.06 if bold else 1.0
    return em * font_size * weight * 1.06


def _split_long_word(word: str, max_w: float, fs: float, bold: bool = False) -> list[str]:
    """Break an over-wide word at hyphens if possible, else leave intact."""
    if _est_text_width(word, fs, bold) <= max_w or "-" not in word:
        return [word]
    parts = word.split("-")
    out = [p + "-" for p in parts[:-1]] + [parts[-1]]
    return [p for p in out if p]


def _wrap_words(
    text: str, max_w: float, fs: float, max_lines: int, bold: bool = False
) -> list[str] | None:
    """
    Wrap ``text`` into at most ``max_lines`` lines fitting within ``max_w``.

    Returns the list of lines, or None if it cannot fit at ``fs``.
    """
    raw_words = text.split()
    if not raw_words:
        return []
    words: list[str] = []
    for w in raw_words:
        words.extend(_split_long_word(w, max_w, fs, bold))

    # Reject if any indivisible token exceeds max_w.
    for w in words:
        if _est_text_width(w, fs, bold) > max_w:
            return None

    # Greedy pack to check minimum line count.
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = cur + " " + w
        if _est_text_width(cand, fs, bold) <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    if len(lines) > max_lines:
        return None

    # Re-balance lines when 2..max_lines are used so line lengths stay even
    # (avoids one cramped line followed by a tiny orphan word).
    n_lines = len(lines)
    if n_lines > 1 and len(words) > n_lines:
        target = sum(_est_text_width(w, fs, bold) for w in words) / n_lines
        balanced: list[str] = []
        idx = 0
        for line_no in range(n_lines):
            rem_lines = n_lines - line_no - 1
            cur = words[idx]
            idx += 1
            while idx < len(words) - rem_lines:
                cand = cur + " " + words[idx]
                cw = _est_text_width(cand, fs, bold)
                if cw > max_w:
                    break
                # Stop early if adding this word pushes us further from target
                # AND the remaining words still fit in remaining lines.
                if (
                    rem_lines > 0
                    and _est_text_width(cur, fs, bold) >= target * 0.78
                    and cw > target * 1.18
                ):
                    break
                cur = cand
                idx += 1
            balanced.append(cur)
        # Only adopt balanced split if all words fit cleanly within max_w.
        if (
            idx == len(words)
            and all(_est_text_width(ln, fs, bold) <= max_w for ln in balanced)
        ):
            lines = balanced

    return lines


def _fit_wrapped_text(
    text: str,
    r_mid: float,
    step_deg: float,
    y_top: float,
    y_bot: float,
    flipped: bool,
    *,
    max_fs: float,
    min_fs: float,
    max_lines: int,
    pad_x: float = 4.5,
    bold: bool = False,
) -> tuple[list[str], float, float]:
    """
    Choose the largest font size in ``[min_fs, max_fs]`` (0.5 pt steps) that
    fits ``text`` inside the trapezoidal text region ``[y_top, y_bot]``.

    Returns ``(lines, font_size, line_height)``.
    """
    avail_h = max(1.0, y_bot - y_top)
    half_rad = math.radians(step_deg / 2.0)

    def _chord_at(y: float) -> float:
        # Upper half: local -y points outward (larger r); lower half: +y points outward.
        r = (r_mid + y) if flipped else (r_mid - y)
        return max(8.0, 2.0 * r * math.sin(half_rad) - 2.0 * pad_x)

    # Narrowest width inside the text box guarantees no line ever touches a spoke.
    min_w = min(_chord_at(y_top), _chord_at(y_bot))

    steps = int(round((max_fs - min_fs) * 2))
    for k in range(steps + 1):
        fs = max_fs - 0.5 * k
        line_h = fs * 1.16
        lines = _wrap_words(text, min_w, fs, max_lines, bold=bold)
        if lines is not None and len(lines) * line_h <= avail_h:
            return lines, fs, line_h

    # Fallback at min_fs: allow slightly smaller size if a 50-char minor feast
    # lands on the innermost Saturday ring.
    fs = min_fs
    while fs >= 3.8:
        line_h = fs * 1.14
        lines = _wrap_words(text, min_w, fs, max_lines + 1, bold=bold)
        if lines is not None and len(lines) * line_h <= avail_h:
            return lines, fs, line_h
        fs -= 0.4

    # Absolute last-resort single-token shrink.
    return [text], 4.0, 4.6


def _truncate_with_ellipsis(text: str, max_w: float, fs: float) -> str:
    """Shorten ``text`` with a trailing ellipsis so it fits within ``max_w``."""
    ell = "\u2026"
    if _est_text_width(text, fs) <= max_w:
        return text
    words = text.split()
    while len(words) > 1:
        words.pop()
        cand = " ".join(words).rstrip(" ,;:") + ell
        if _est_text_width(cand, fs) <= max_w:
            return cand
    s = text
    while len(s) > 1:
        s = s[:-1].rstrip(" ,;:")
        cand = s + ell
        if _est_text_width(cand, fs) <= max_w:
            return cand
    return ell


def _fit_commemoration_text(
    text: str,
    r_mid: float,
    step_deg: float,
    y_top: float,
    y_bot: float,
    flipped: bool,
    *,
    max_fs: float = 7.4,
    min_fs: float = 4.6,
    max_lines: int = 3,
    pad_x: float = 2.4,
) -> tuple[list[str], float, float]:
    """
    Fit a commemoration name inside a cell: wrap first, then shrink, then
    abbreviate with a trailing ellipsis as a last resort so it never overflows.
    """
    avail_h = max(1.0, y_bot - y_top)
    half_rad = math.radians(step_deg / 2.0)

    def _chord_at(y: float) -> float:
        r = (r_mid + y) if flipped else (r_mid - y)
        return max(8.0, 2.0 * r * math.sin(half_rad) - 2.0 * pad_x)

    min_w = min(_chord_at(y_top), _chord_at(y_bot))

    # Pass 1: standard wrap in [min_fs, max_fs] up to max_lines.
    steps = int(round((max_fs - min_fs) * 2))
    for k in range(steps + 1):
        fs = max_fs - 0.5 * k
        line_h = fs * 1.15
        lines = _wrap_words(text, min_w, fs, max_lines)
        if lines is not None and len(lines) * line_h <= avail_h:
            return lines, fs, line_h

    # Pass 2: allow shrinking down to 4.2 pt and one extra line if it fits cleanly.
    for fs in (4.5, 4.3, 4.2):
        line_h = fs * 1.13
        lines = _wrap_words(text, min_w, fs, max_lines + 1)
        if lines is not None and len(lines) * line_h <= avail_h:
            return lines, fs, line_h

    # Pass 3 (last resort): wrap at 4.4 pt and abbreviate final line with ellipsis.
    fs = 4.4
    line_h = fs * 1.13
    n_allowed = max(1, min(max_lines + 1, int(avail_h // line_h)))
    raw_words = text.split()
    words: list[str] = []
    for w in raw_words:
        words.extend(_split_long_word(w, min_w, fs))

    lines = []
    idx = 0
    for line_no in range(n_allowed):
        if idx >= len(words):
            break
        if line_no == n_allowed - 1:
            rest = " ".join(words[idx:])
            lines.append(_truncate_with_ellipsis(rest, min_w, fs))
            idx = len(words)
            break
        cur = words[idx]
        if _est_text_width(cur, fs) > min_w:
            lines.append(_truncate_with_ellipsis(" ".join(words[idx:]), min_w, fs))
            idx = len(words)
            break
        idx += 1
        while idx < len(words):
            cand = cur + " " + words[idx]
            if _est_text_width(cand, fs) <= min_w:
                cur = cand
                idx += 1
            else:
                break
        lines.append(cur)

    return lines, fs, line_h


# ---------------------------------------------------------------------------
# Engine data resolution
# ---------------------------------------------------------------------------
def _safe_lookup(cal, d: date, lectionary: str) -> dict:
    """
    Wrap ``cal.lookup(d, lectionary)`` with a clean fallback for the trailing
    Nov 27–Dec 1 days of boundary year 2299–2300 (where ``lookup``'s civil-date
    guard stops at Nov 26, 2300).
    """
    info = cal.lookup(d, lectionary=lectionary)
    if info is not None:
        return info
    # Fall back to the Sunday starting d's week (guaranteed inside the year).
    sun = d - timedelta(days=d.isoweekday() % 7)
    sun_info = cal.lookup(sun, lectionary=lectionary) or {
        "slot": "last_sunday",
        "name": "Last Sunday of the Church Year",
        "season": "Trinity" if lectionary == "one_year" else "Ordinary Time",
        "color": "White",
    }
    return {
        "date": d,
        "slot": sun_info["slot"],
        "church_year": f"{cal.advent_year}\u2013{cal.advent_year + 1}",
        "series": cal.series,
        "is_weekday": d != sun,
        "governing_date": sun if d != sun else None,
        "minor_feast": _sanctoral_feast_for_date(d.month, d.day, lectionary),
        "commemoration": commemoration_for_date(d),
        "name": sun_info["name"],
        "season": sun_info["season"],
        "color": sun_info["color"],
    }


def _governing_season_color(cal, d: date, lectionary: str, sunday_events: dict[date, dict]) -> str:
    """Season color of the governing Sunday/season for an ordinary weekday ``d``."""
    sun = d - timedelta(days=d.isoweekday() % 7)
    # Walk back from d-1 to sun skipping minor and non-governing single-day
    # festival slots (e.g. Holy Innocents, St. Michael) to recover the true
    # seasonal colour.
    skip = _MINOR_DIRECT_SLOTS | _NON_GOVERNING_SLOTS
    cur = d - timedelta(days=1)
    while cur >= cal.advent_1 and cur >= sun:
        ci = _safe_lookup(cal, cur, lectionary)
        if ci.get("slot") not in skip:
            return ci.get("color") or "Green"
        cur -= timedelta(days=1)
    sev = sunday_events.get(sun)
    if sev and sev.get("color"):
        return sev["color"]
    si = _safe_lookup(cal, sun, lectionary)
    return si.get("color") or "Green"


def _resolve_day(
    cal,
    d: date,
    lectionary: str,
    include_minor: bool,
    sunday_events: dict[date, dict],
) -> dict:
    """
    Resolve one calendar day's liturgical colour, season, and observance name
    strictly from the engine (``cal.lookup`` + ``cal.all_events``).
    """
    info = _safe_lookup(cal, d, lectionary)
    slot = info.get("slot")
    is_sunday = d.isoweekday() == 7
    is_weekday = info.get("is_weekday", False)
    base_color = info.get("color") or "Green"
    season = info.get("season") or ("Trinity" if lectionary == "one_year" else "Ordinary Time")
    mf = info.get("minor_feast")

    if is_sunday:
        # Never let a minor fixed-date slot (Holy Innocents / New Year's Eve)
        # displace a Sunday's name/color when minor feasts are off.
        if slot in _SUNDAY_MINOR_OVERRIDES and not include_minor:
            sev = sunday_events.get(d)
            if sev:
                return {
                    "date": d,
                    "color": sev.get("color") or "White",
                    "season": sev.get("season") or season,
                    "name": sev["name"],
                    "is_sunday": True,
                }
        return {
            "date": d,
            "color": base_color,
            "season": season,
            "name": info["name"],
            "is_sunday": True,
        }

    # Weekday with a direct engine slot (feasts, Ash Wed, Holy Week, Ascension, etc.)
    if not is_weekday:
        if slot in _MINOR_DIRECT_SLOTS:
            if include_minor:
                return {
                    "date": d,
                    "color": base_color,
                    "season": season,
                    "name": info["name"],
                    "is_sunday": False,
                }
            # Minor weekday slot hidden: keep seasonal color, omit label.
            col = (
                base_color
                if slot in WEEKDAY_OBSERVANCE_SLOTS and slot != "pentecost_eve"
                else _governing_season_color(cal, d, lectionary, sunday_events)
            )
            return {
                "date": d,
                "color": col,
                "season": season,
                "name": None,
                "is_sunday": False,
            }
        # Major weekday feast (Christmas Eve/Day, Circumcision, Epiphany,
        # Ash Wednesday, Maundy Thursday, Good Friday, Ascension,
        # Reformation Day, All Saints' Day).
        return {
            "date": d,
            "color": base_color,
            "season": season,
            "name": info["name"],
            "is_sunday": False,
        }

    # Ordinary weekday — avoid color bleed from single-day feasts (Holy Innocents
    # onto Dec 29-30; St. Michael Sunday onto Mon-Sat of that week).
    if slot in _NON_GOVERNING_SLOTS:
        base_color = _governing_season_color(cal, d, lectionary, sunday_events)
        sun = d - timedelta(days=d.isoweekday() % 7)
        sev = sunday_events.get(sun)
        if sev and sev.get("season"):
            season = sev["season"]

    # Check for a sanctoral feast on this date.
    if mf and (not mf.get("minor", False) or include_minor):
        return {
            "date": d,
            "color": mf.get("color") or base_color,
            "season": season,
            "name": mf["name"],
            "is_sunday": False,
        }

    return {
        "date": d,
        "color": base_color,
        "season": season,
        "name": None,
        "is_sunday": False,
    }


def _day_title(
    d: date,
    observance: str | None,
    season: str,
    commemoration: dict | None = None,
) -> str:
    """Human-readable tooltip like 'Sunday 29 November 2026 — First Sunday in Advent'."""
    wd = _WEEKDAY_NAMES[d.weekday()]
    mon = _MONTH_NAMES[d.month - 1]
    suffix = observance if observance else _SEASON_LABEL.get(season, season)
    base = f"{wd} {d.day} {mon} {d.year} \u2014 {suffix}"
    if commemoration:
        return f"{base} \u00b7 Commemoration: {format_commemoration(commemoration)}"
    return base


# ---------------------------------------------------------------------------
# Main renderer
# ---------------------------------------------------------------------------
def build_weeks_wheel_svg(
    cal,
    events: list[dict] | None = None,
    lectionary: str = "three_year",
    *,
    title: str = "The Liturgical Year",
    include_minor: bool = False,
    commemorations: bool = False,
    emblem_href: str | None = None,
    include_links: bool = True,
    season_bands: dict | None = None,
) -> str:
    """
    Build the 52/53-week concentric calendar wheel as a self-contained SVG string.

    Parameters
    ----------
    cal : LiturgicalCalendar
        The church year to draw (Advent 1 through Saturday before next Advent 1).
    events : list[dict], optional
        Output of ``cal.all_events(...)``. Computed automatically if omitted.
    lectionary : str
        ``'three_year'`` (default) or ``'one_year'``.
    title : str
        Heading above the wheel.
    include_minor : bool
        When True, show minor feasts and weekday observances from the engine.
    commemorations : bool
        When True, show LSB commemorations (names only, lighter italic style) on
        cells that carry no feast or festival, and include the full
        ``name, title`` in the cell's ``<title>`` tooltip. Never alters a cell's
        liturgical colour or displaces a Sunday/feast.
    emblem_href : str, optional
        URL or ``data:`` URI for the centre Agnus Dei emblem. Pass ``""`` to
        render the vector cross-and-banner placeholder instead.
    include_links : bool
        When True (default), wrap each day cell in ``<a href="/day/YYYY-MM-DD">``
        for interactive web use; set False for PNG/PDF and native apps.
    season_bands : dict, optional
        Season → colour of the outer season band; defaults to the LSB palette.
    """
    if events is None:
        events = cal.all_events(include_minor=include_minor, lectionary=lectionary)

    # Canonical Sunday events (for outer season band & minor-override guard).
    # Build from all_events(include_minor=False) so season runs are always clean
    # even if the caller passed minor events.
    base_events = cal.all_events(include_minor=False, lectionary=lectionary)
    sunday_events: dict[date, dict] = {}
    for ev in base_events:
        if ev.get("is_sunday"):
            d = ev["date"]
            # If Dec 24 is Sunday, advent_4 precedes christmas_eve; keep first.
            if d not in sunday_events:
                sunday_events[d] = ev

    total_days = (cal.next_advent_1 - cal.advent_1).days
    n_weeks = total_days // 7
    if n_weeks not in (52, 53) or total_days % 7 != 0:
        raise ValueError(f"unexpected church year length: {total_days} days")

    # ---- canvas & ring geometry ----------------------------------------
    W = 1600.0
    H = 1740.0
    cx = W / 2.0
    cy = 912.0

    # Concentric radii (outside -> inside):
    R_times_out  = 762.0
    R_times_in   = 728.0   # 34 px
    R_season_out = 725.0
    R_season_in  = 687.0   # 38 px
    R_sun_out    = 682.0
    R_sun_in     = 590.0   # 92 px (exactly 2x weekday depth)
    WD_DEPTH     = 46.0    # 6 weekday rings: 590 -> 314
    R_sat_in     = R_sun_in - 6.0 * WD_DEPTH  # 314.0
    R_month_out  = 310.0
    R_month_in   = 274.0   # 36 px
    R_center     = 268.0
    R_motto      = 242.0

    # Ring radial bounds indexed 0=Sunday .. 6=Saturday
    ring_bounds: list[tuple[float, float]] = [(R_sun_in, R_sun_out)]
    for row in range(1, 7):
        r_out = R_sun_in - (row - 1) * WD_DEPTH
        r_in = r_out - WD_DEPTH
        ring_bounds.append((r_in, r_out))

    # Year-boundary gap at 9 o'clock (270°): Advent 1 begins just clockwise of
    # 9 o'clock so Lent falls near 12 o'clock and Pentecost season spans the bottom.
    GAP_DEG = 5.0
    start_deg = 270.0 + GAP_DEG / 2.0
    step_deg = (360.0 - GAP_DEG) / n_weeks

    # Pre-resolve every day in the church year in (week, day_of_week) grid order.
    weeks: list[list[dict]] = []
    week_seasons: list[str] = []
    sat_months: list[int] = []
    for w in range(n_weeks):
        sun = cal.advent_1 + timedelta(days=7 * w)
        wk = [
            _resolve_day(cal, sun + timedelta(days=dow), lectionary, include_minor, sunday_events)
            for dow in range(7)
        ]
        weeks.append(wk)
        sev = sunday_events.get(sun)
        week_seasons.append(sev["season"] if sev else wk[0]["season"])
        sat_months.append(wk[6]["date"].month)

    parts: list[str] = []
    defs: list[str] = []

    # ---- background ----------------------------------------------------
    parts.append(f'<rect x="0" y="0" width="{_fmt(W)}" height="{_fmt(H)}" fill="{CREAM}"/>')

    # ---- outermost "Three Times" band ----------------------------------
    time_runs: list[tuple[str, int, int]] = []
    seg_start = 0
    for w in range(1, n_weeks + 1):
        cur_time = _SEASON_TO_TIME.get(week_seasons[seg_start], "The Time of the Church")
        nxt_time = (
            _SEASON_TO_TIME.get(week_seasons[w], "The Time of the Church")
            if w < n_weeks
            else None
        )
        if w == n_weeks or nxt_time != cur_time:
            time_runs.append((cur_time, seg_start, w))
            seg_start = w

    r_time_mid = (R_times_in + R_times_out) / 2.0
    for idx, (t_name, w0, w1) in enumerate(time_runs):
        a0 = start_deg + w0 * step_deg
        a1 = start_deg + w1 * step_deg
        fill = _TIME_BAND.get(t_name, "#eae0cc")
        parts.append(
            f'<path d="{_annular_sector(cx, cy, R_times_in, R_times_out, a0, a1)}" '
            f'fill="{fill}" stroke="{GOLD}" stroke-width="1.2"/>'
        )
        mid_norm = ((a0 + a1) / 2.0) % 360.0
        bottom = 90.0 < mid_norm < 270.0
        r_arc = r_time_mid + 5.0 if bottom else r_time_mid - 4.5
        arc = (
            _arc_between(cx, cy, r_arc, a1 - 1.5, a0 + 1.5, clockwise=False)
            if bottom
            else _arc_between(cx, cy, r_arc, a0 + 1.5, a1 - 1.5, clockwise=True)
        )
        pid = f"timearc{idx}"
        defs.append(f'<path id="{pid}" d="{arc}" fill="none"/>')
        parts.append(
            f'<text font-family="{_FONT_SERIF}" font-size="16" letter-spacing="3.2" '
            f'font-weight="600" fill="{INK}">'
            f'<textPath href="#{pid}" xlink:href="#{pid}" startOffset="50%" '
            f'text-anchor="middle">{escape(t_name.upper())}</textPath></text>'
        )

    # ---- outer season band ---------------------------------------------
    r_sea_mid = (R_season_in + R_season_out) / 2.0
    seg_start = 0
    for w in range(1, n_weeks + 1):
        if w == n_weeks or week_seasons[w] != week_seasons[seg_start]:
            season = week_seasons[seg_start]
            a0 = start_deg + seg_start * step_deg
            a1 = start_deg + w * step_deg
            band_fill = (season_bands or _SEASON_BAND).get(season, "#6b6b6b")
            parts.append(
                f'<path d="{_annular_sector(cx, cy, R_season_in, R_season_out, a0, a1)}" '
                f'fill="{band_fill}" stroke="{CREAM}" stroke-width="1.4"/>'
            )
            label_text = _SEASON_LABEL.get(season, season).upper()
            arc_len = r_sea_mid * math.radians(a1 - a0)
            # Fit label cleanly across multi-week and 1-week bands (Holy Week, Pentecost).
            fs_sea = 15.0
            ls_sea = 2.0
            for cand_fs, cand_ls in ((15.0, 2.0), (12.5, 1.0), (10.2, 0.35), (9.0, 0.2)):
                est_w = (
                    _est_text_width(label_text, cand_fs, bold=True)
                    + cand_ls * max(0, len(label_text) - 1)
                )
                fs_sea, ls_sea = cand_fs, cand_ls
                if est_w <= arc_len * 0.92:
                    break
            if est_w <= arc_len * 0.94:
                mid_norm = ((a0 + a1) / 2.0) % 360.0
                bottom = 90.0 < mid_norm < 270.0
                r_arc = r_sea_mid + (fs_sea * 0.34) if bottom else r_sea_mid - (fs_sea * 0.32)
                pad_deg = min(1.5, (a1 - a0) * 0.06)
                arc = (
                    _arc_between(cx, cy, r_arc, a1 - pad_deg, a0 + pad_deg, clockwise=False)
                    if bottom
                    else _arc_between(cx, cy, r_arc, a0 + pad_deg, a1 - pad_deg, clockwise=True)
                )
                pid = f"wkseasonarc{seg_start}"
                defs.append(f'<path id="{pid}" d="{arc}" fill="none"/>')
                band_txt = _text_on(band_fill)
                parts.append(
                    f'<text font-family="{_FONT_SERIF}" font-size="{_fmt(fs_sea)}" '
                    f'letter-spacing="{_fmt(ls_sea)}" font-weight="600" fill="{band_txt}">'
                    f'<textPath href="#{pid}" xlink:href="#{pid}" startOffset="50%" '
                    f'text-anchor="middle">{escape(label_text)}</textPath></text>'
                )
            seg_start = w

    # ---- 7 concentric day rings (Sunday outermost .. Saturday innermost) ---
    lect_qs = f"?lectionary={lectionary}" if lectionary != "three_year" else ""

    for w in range(n_weeks):
        a0 = start_deg + w * step_deg
        a1 = a0 + step_deg
        mid = (a0 + a1) / 2.0
        mid_norm = mid % 360.0
        # Keep all text readable without turning the head past 90°:
        # upper half (mid_norm <= 90 or >= 270): rot in [-90, +90]
        # lower half (90 < mid_norm < 270): flip 180° so rot in (-90, +90)
        flipped = 90.0 < mid_norm < 270.0
        rot = (mid_norm - 180.0) if flipped else (mid_norm if mid_norm <= 90.0 else mid_norm - 360.0)

        for dow in range(7):
            day = weeks[w][dow]
            d: date = day["date"]
            iso = d.isoformat()
            r_in, r_out = ring_bounds[dow]
            r_mid = (r_in + r_out) / 2.0
            r_h = r_out - r_in

            fill = COLOR_HEX.get(day["color"], COLOR_HEX["Green"])
            txt_fill = _text_on(fill)
            is_light = _luminance(fill) > 0.6
            stroke_col = "#b8a88a" if is_light else CREAM
            stroke_op = "" if is_light else ' stroke-opacity="0.85"'

            comm = commemoration_for_date(d) if commemorations else None
            title_str = escape(_day_title(d, day["name"], day["season"], comm))
            cell_parts: list[str] = []
            cell_parts.append(f"<title>{title_str}</title>")
            cell_parts.append(
                f'<path d="{_annular_sector(cx, cy, r_in, r_out, a0, a1)}" '
                f'fill="{fill}" stroke="{stroke_col}" stroke-width="0.95"{stroke_op}/>'
            )

            # Local coordinate origin at cell centre, rotated tangentially.
            mx, my = _polar(cx, cy, r_mid, mid)
            g_open = f'<g transform="translate({_fmt(mx)},{_fmt(my)}) rotate({_fmt(rot)})">'
            cell_parts.append(g_open)

            cell_parts.extend(
                _render_cell_labels(
                    d=d,
                    observance=day["name"],
                    commemoration_name=(comm["name"] if (comm and not day["name"]) else None),
                    is_sunday=(dow == 0),
                    r_mid=r_mid,
                    r_h=r_h,
                    step_deg=step_deg,
                    flipped=flipped,
                    txt_fill=txt_fill,
                )
            )
            cell_parts.append("</g>")

            inner_svg = "".join(cell_parts)
            if include_links:
                href = f"/day/{iso}{lect_qs}"
                parts.append(
                    f'<a href="{href}" xlink:href="{href}" data-date="{iso}" class="day-cell">'
                    f"{inner_svg}</a>"
                )
            else:
                parts.append(f'<g data-date="{iso}" class="day-cell">{inner_svg}</g>')

    # ---- crisp stepped month-boundary lines across the 7 day rings -----
    month_line_paths: list[str] = []
    for w in range(n_weeks):
        a0 = start_deg + w * step_deg
        a1 = a0 + step_deg
        for dow in range(7):
            d_cur = weeks[w][dow]["date"]
            r_in, r_out = ring_bounds[dow]
            # Boundary between dow and dow+1 inside the same week spoke
            if dow < 6 and weeks[w][dow + 1]["date"].month != d_cur.month:
                month_line_paths.append(_arc_between(cx, cy, r_in, a0, a1, clockwise=True))
            # Boundary between week w and week w+1 on the same day-of-week ring
            if w < n_weeks - 1 and weeks[w + 1][dow]["date"].month != d_cur.month:
                x0, y0 = _polar(cx, cy, r_in, a1)
                x1, y1 = _polar(cx, cy, r_out, a1)
                month_line_paths.append(f"M{_fmt(x0)},{_fmt(y0)} L{_fmt(x1)},{_fmt(y1)}")
    if month_line_paths:
        parts.append(
            f'<path d="{" ".join(month_line_paths)}" fill="none" '
            f'stroke="{INK}" stroke-width="2.1" stroke-opacity="0.72" '
            f'stroke-linecap="round" pointer-events="none"/>'
        )

    # ---- inner month ring (JANUARY ... DECEMBER) -----------------------
    r_mon_mid = (R_month_in + R_month_out) / 2.0
    seg_start = 0
    mon_idx = 0
    for w in range(1, n_weeks + 1):
        if w == n_weeks or sat_months[w] != sat_months[seg_start]:
            m_num = sat_months[seg_start]
            a0 = start_deg + seg_start * step_deg
            a1 = start_deg + w * step_deg
            m_fill = _MONTH_FILL_A if mon_idx % 2 == 0 else _MONTH_FILL_B
            parts.append(
                f'<path d="{_annular_sector(cx, cy, R_month_in, R_month_out, a0, a1)}" '
                f'fill="{m_fill}" stroke="{GOLD}" stroke-width="1.0"/>'
            )
            m_name = _MONTH_NAMES[m_num - 1].upper()
            arc_len = r_mon_mid * math.radians(a1 - a0)
            fs_m = 13.5
            ls_m = 1.6
            est_w = _est_text_width(m_name, fs_m, bold=True) + ls_m * max(0, len(m_name) - 1)
            if est_w > arc_len * 0.90:
                fs_m = 11.0
                ls_m = 0.8
                est_w = _est_text_width(m_name, fs_m, bold=True) + ls_m * max(0, len(m_name) - 1)
            if est_w > arc_len * 0.92:
                # 1-week trailing sliver (e.g. Dec 1-2 in a 53-week year): use 3-letter abbr.
                m_name = _MONTH_ABBR_UPPER[m_num - 1]
                fs_m = 9.5
                ls_m = 0.4
                est_w = _est_text_width(m_name, fs_m, bold=True) + ls_m * max(0, len(m_name) - 1)
            if est_w <= arc_len * 0.94:
                mid_norm = ((a0 + a1) / 2.0) % 360.0
                bottom = 90.0 < mid_norm < 270.0
                r_arc = r_mon_mid + (fs_m * 0.35) if bottom else r_mon_mid - (fs_m * 0.32)
                pad_deg = min(1.5, (a1 - a0) * 0.08)
                arc = (
                    _arc_between(cx, cy, r_arc, a1 - pad_deg, a0 + pad_deg, clockwise=False)
                    if bottom
                    else _arc_between(cx, cy, r_arc, a0 + pad_deg, a1 - pad_deg, clockwise=True)
                )
                pid = f"monarc{mon_idx}"
                defs.append(f'<path id="{pid}" d="{arc}" fill="none"/>')
                parts.append(
                    f'<text font-family="{_FONT_SERIF}" font-size="{_fmt(fs_m)}" '
                    f'letter-spacing="{_fmt(ls_m)}" font-weight="600" fill="{INK}">'
                    f'<textPath href="#{pid}" xlink:href="#{pid}" startOffset="50%" '
                    f'text-anchor="middle">{m_name}</textPath></text>'
                )
            seg_start = w
            mon_idx += 1

    # ---- day-of-week labels + boundary marker in the 9 o'clock gap -----
    for dow, abbr in enumerate(_RING_ABBR):
        r_in, r_out = ring_bounds[dow]
        r_mid = (r_in + r_out) / 2.0
        lx, ly = _polar(cx, cy, r_mid, 270.0)
        parts.append(
            f'<text x="{_fmt(lx)}" y="{_fmt(ly)}" text-anchor="middle" '
            f'dominant-baseline="central" font-family="{_FONT_SERIF}" '
            f'font-size="10.5" font-weight="700" letter-spacing="0.6" '
            f'fill="{GOLD}">{abbr}</text>'
        )
    # Small clockwise arrow in the 9 o'clock season-band gap showing Advent 1 start.
    ax, ay = _polar(cx, cy, r_sea_mid, 270.0)
    parts.append(
        f'<polygon points="{_fmt(ax)},{_fmt(ay - 8)} {_fmt(ax - 5.5)},{_fmt(ay + 5)} '
        f'{_fmt(ax + 5.5)},{_fmt(ay + 5)}" fill="{GOLD}"/>'
    )

    # ---- thin gold framing rings (broken at the 9 o'clock boundary gap) ---
    a_first = start_deg
    a_last = start_deg + n_weeks * step_deg
    for r in (R_month_out + 2.0, R_sun_out + 2.5, R_times_out + 2.0):
        arc = _arc_between(cx, cy, r, a_first, a_last, clockwise=True)
        parts.append(
            f'<path d="{arc}" fill="none" stroke="{GOLD}" stroke-width="1.3" opacity="0.85"/>'
        )

    # ---- central emblem + motto (upright across the top arch) ----------
    parts.append(
        f'<circle cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="{_fmt(R_center)}" '
        f'fill="{CREAM}" stroke="{GOLD}" stroke-width="2.2"/>'
    )
    # Start at 6 o'clock and sweep clockwise so startOffset="50%" sits upright
    # across the top (12 o'clock) reading left-to-right.
    motto_path = (
        f"M {_fmt(cx)},{_fmt(cy + R_motto)} "
        f"A {_fmt(R_motto)},{_fmt(R_motto)} 0 1 1 {_fmt(cx + 0.01)},{_fmt(cy + R_motto)}"
    )
    defs.append(f'<path id="mottoarc" d="{motto_path}" fill="none"/>')
    parts.append(
        f'<text font-family="{_FONT_SERIF}" font-style="italic" '
        f'font-size="18" letter-spacing="1.4" fill="{INK}">'
        '<textPath href="#mottoarc" xlink:href="#mottoarc" startOffset="50%" text-anchor="middle">'
        'Behold, the Lamb of God, who takes away the sin of the world'
        '</textPath></text>'
    )
    if emblem_href is None:
        emblem_href = default_emblem_data_uri()
    if emblem_href:
        r_img = R_motto - 28.0
        href = escape(emblem_href)
        parts.append(
            f'<image href="{href}" xlink:href="{href}" '
            f'x="{_fmt(cx - r_img)}" y="{_fmt(cy - r_img + 10.0)}" '
            f'width="{_fmt(2 * r_img)}" height="{_fmt(2 * r_img)}" '
            f'preserveAspectRatio="xMidYMid meet"/>'
        )
    else:
        parts.append(_agnus_dei_placeholder(cx, cy))

    # ---- title, year subtitle, and lectionary footer -------------------
    yr = getattr(cal, "advent_year", None)
    if yr is not None:
        subtitle = f"{yr}\u2013{yr + 1} Calendar of the Christian Year"
    else:
        subtitle = "Calendar of the Christian Year"
    lect_lbl = lectionary_footer(cal, lectionary)
    week_note = f"{lect_lbl} \u00b7 {n_weeks} Weeks"

    parts.append(
        f'<text x="{_fmt(cx)}" y="76" text-anchor="middle" '
        f'font-family="{_FONT_SERIF}" font-size="56" '
        f'fill="{GOLD}" letter-spacing="1.2">{escape(title)}</text>'
    )
    parts.append(
        f'<text x="{_fmt(cx)}" y="114" text-anchor="middle" '
        f'font-family="{_FONT_SERIF}" font-style="italic" '
        f'font-size="22" fill="{INK}">{escape(subtitle)}</text>'
    )
    parts.append(
        f'<text x="{_fmt(cx)}" y="{_fmt(H - 26)}" text-anchor="middle" '
        f'font-family="{_FONT_SERIF}" font-size="15" '
        f'fill="{INK}" opacity="0.82">{escape(week_note)}</text>'
    )

    svg_defs = "<defs>" + "".join(defs) + "</defs>"
    body = "".join(parts)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'viewBox="0 0 {_fmt(W)} {_fmt(H)}" '
        f'width="{_fmt(W)}" height="{_fmt(H)}" role="img" '
        f'aria-label="{escape(title)}, {escape(subtitle)}">'
        f"{svg_defs}{body}</svg>"
    )


# ---------------------------------------------------------------------------
# Per-cell typography helper
# ---------------------------------------------------------------------------
def _render_cell_labels(
    *,
    d: date,
    observance: str | None,
    commemoration_name: str | None = None,
    is_sunday: bool,
    r_mid: float,
    r_h: float,
    step_deg: float,
    flipped: bool,
    txt_fill: str,
) -> list[str]:
    """
    Render the day number (or 'MONTH 1' on the 1st) and optional observance
    name inside a cell's local tangential coordinate frame.
    """
    out: list[str] = []
    half_h = r_h / 2.0
    half_rad = math.radians(step_deg / 2.0)

    def _chord_at(y: float, pad: float = 4.0) -> float:
        r = (r_mid + y) if flipped else (r_mid - y)
        return max(8.0, 2.0 * r * math.sin(half_rad) - 2.0 * pad)

    is_first = d.day == 1
    month_upper = _MONTH_NAMES[d.month - 1].upper()
    date_label = f"{month_upper} 1" if is_first else str(d.day)

    if is_sunday:
        # Header (day number or 'MONTH 1') near top of local cell, observance
        # name wrapped cleanly in the generous space below.
        hdr_y = -half_h + 13.0
        if is_first:
            hdr_w = _chord_at(hdr_y, pad=4.5)
            hdr_fs = 10.5
            while hdr_fs > 6.5 and _est_text_width(date_label, hdr_fs, bold=True) > hdr_w:
                hdr_fs -= 0.5
        else:
            hdr_fs = 14.5
        out.append(
            f'<text x="0" y="{_fmt(hdr_y)}" text-anchor="middle" '
            f'dominant-baseline="central" font-family="{_FONT_SERIF}" '
            f'font-size="{_fmt(hdr_fs)}" font-weight="700" fill="{txt_fill}">'
            f"{escape(date_label)}</text>"
        )
        if observance:
            y_top = -half_h + 23.0
            y_bot = half_h - 5.0
            lines, fs, lh = _fit_wrapped_text(
                observance,
                r_mid,
                step_deg,
                y_top,
                y_bot,
                flipped,
                max_fs=11.0,
                min_fs=6.5,
                max_lines=4,
                pad_x=4.5,
            )
            block_h = len(lines) * lh
            y0 = (y_top + y_bot) / 2.0 - block_h / 2.0 + lh / 2.0
            for idx, ln in enumerate(lines):
                yy = y0 + idx * lh
                out.append(
                    f'<text x="0" y="{_fmt(yy)}" text-anchor="middle" '
                    f'dominant-baseline="central" font-family="{_FONT_SERIF}" '
                    f'font-size="{_fmt(fs)}" fill="{txt_fill}">{escape(ln)}</text>'
                )
        return out

    # ---- weekday cell (Monday .. Saturday) -----------------------------
    if not observance and not commemoration_name:
        # Plain weekday: bold centered day number (or 'MONTH 1' on the 1st).
        if not is_first:
            out.append(
                f'<text x="0" y="0" text-anchor="middle" dominant-baseline="central" '
                f'font-family="{_FONT_SERIF}" font-size="15" font-weight="700" '
                f'fill="{txt_fill}">{d.day}</text>'
            )
            return out

        # 1st of the month on a plain weekday: single line 'MARCH 1' if it fits
        # at >= 9.0 pt, otherwise stack 'SEPTEMBER' above '1'.
        mid_w = _chord_at(0.0, pad=3.5)
        fs_one = 10.5
        while fs_one >= 9.0 and _est_text_width(date_label, fs_one, bold=True) > mid_w:
            fs_one -= 0.5
        if _est_text_width(date_label, fs_one, bold=True) <= mid_w:
            out.append(
                f'<text x="0" y="0" text-anchor="middle" dominant-baseline="central" '
                f'font-family="{_FONT_SERIF}" font-size="{_fmt(fs_one)}" '
                f'font-weight="700" fill="{txt_fill}">{escape(date_label)}</text>'
            )
        else:
            top_w = _chord_at(-6.5, pad=2.8)
            fs_m = 9.0
            while fs_m > 4.5 and _est_text_width(month_upper, fs_m, bold=True) > top_w:
                fs_m -= 0.5
            out.append(
                f'<text x="0" y="-6.5" text-anchor="middle" dominant-baseline="central" '
                f'font-family="{_FONT_SERIF}" font-size="{_fmt(fs_m)}" '
                f'font-weight="700" fill="{txt_fill}">{month_upper}</text>'
            )
            out.append(
                f'<text x="0" y="7.5" text-anchor="middle" dominant-baseline="central" '
                f'font-family="{_FONT_SERIF}" font-size="13" '
                f'font-weight="700" fill="{txt_fill}">1</text>'
            )
        return out

    # Weekday WITH a feast/festival observance name (or a commemoration when no
    # feast/festival is present): compact bold date header at top, name below.
    hdr_y = -half_h + 7.0
    if is_first:
        hdr_w = _chord_at(hdr_y, pad=2.5)
        hdr_fs = 8.5
        while hdr_fs > 4.5 and _est_text_width(date_label, hdr_fs, bold=True) > hdr_w:
            hdr_fs -= 0.5
    else:
        hdr_fs = 10.5
    out.append(
        f'<text x="0" y="{_fmt(hdr_y)}" text-anchor="middle" '
        f'dominant-baseline="central" font-family="{_FONT_SERIF}" '
        f'font-size="{_fmt(hdr_fs)}" font-weight="700" fill="{txt_fill}">'
        f"{escape(date_label)}</text>"
    )
    if observance:
        y_top = -half_h + 13.0
        y_bot = half_h - 2.0
        lines, fs, lh = _fit_wrapped_text(
            observance,
            r_mid,
            step_deg,
            y_top,
            y_bot,
            flipped,
            max_fs=8.5,
            min_fs=4.8,
            max_lines=3,
            pad_x=2.2,
        )
        block_h = len(lines) * lh
        y0 = (y_top + y_bot) / 2.0 - block_h / 2.0 + lh / 2.0
        for idx, ln in enumerate(lines):
            yy = y0 + idx * lh
            out.append(
                f'<text x="0" y="{_fmt(yy)}" text-anchor="middle" '
                f'dominant-baseline="central" font-family="{_FONT_SERIF}" '
                f'font-size="{_fmt(fs)}" fill="{txt_fill}">{escape(ln)}</text>'
            )
    elif commemoration_name:
        y_top = -half_h + 13.5
        y_bot = half_h - 2.0
        lines, fs, lh = _fit_commemoration_text(
            commemoration_name,
            r_mid,
            step_deg,
            y_top,
            y_bot,
            flipped,
            max_fs=7.4,
            min_fs=4.6,
            max_lines=3,
            pad_x=2.4,
        )
        block_h = len(lines) * lh
        y0 = (y_top + y_bot) / 2.0 - block_h / 2.0 + lh / 2.0
        for idx, ln in enumerate(lines):
            yy = y0 + idx * lh
            out.append(
                f'<text x="0" y="{_fmt(yy)}" text-anchor="middle" '
                f'dominant-baseline="central" font-family="{_FONT_SERIF}" '
                f'font-style="italic" font-size="{_fmt(fs)}" '
                f'fill="{txt_fill}" opacity="0.88">{escape(ln)}</text>'
            )
    return out
