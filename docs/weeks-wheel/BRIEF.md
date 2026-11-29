# "Weeks" wheel — Job 1: the reference drawing (website, Python)

Owner: Albert. Builder: Antigravity (you). Reviewer: Claude.
Worktree `~/Developer/lectionary-web-weeks`, branch `claude/weeks-wheel` (off `main`).

## What Albert asked for
A second wheel style, alongside the existing one (`liturgical_calendar/wheel.py`, `/wheel`), laid out
like the printed church-year wall calendars: **every spoke is one week, every cell is one day.**
Two photos of such a poster are in `docs/weeks-wheel/reference/` — use them ONLY to understand the
layout. **Do not copy its artwork or look**: no Luther-rose painting, no corner illustrations, none of
its typography or decorative borders. Ours uses this site's own palette, fonts and the existing centre
emblem (Agnus Dei, see `default_emblem_data_uri()`), so it sits naturally next to the existing wheel.

This Python version is the REFERENCE. Later jobs port it byte-for-byte to Swift (`LectionaryKit`, which
now also runs on Android) and add the app UI, exactly as was done for the existing wheel. So the SVG
must be deterministic: same number formatting helper (`_fmt`), stable ordering, no timestamps/randomness.

## Layout
- One church year: Advent 1 (a Sunday) through the Saturday before the next Advent 1 = 52 or 53 weeks.
  One spoke per week, clockwise, in date order. Start angle: Advent 1 at the left (9 o'clock) so Lent
  falls near the top, Pentecost season round the bottom (as in the reference). Leave a small gap or a
  clear marker at the year boundary.
- Seven concentric rings: **Sunday outermost**, then Monday … **Saturday innermost**. The Sunday cell is
  deeper (roughly 2× a weekday ring) because it carries the Sunday's name.
- Every cell: filled with that DAY's liturgical colour from the engine (the season colour on ordinary
  days; the feast's colour on a feast), with the day-of-month number, and the observance name when the
  engine has one for that date (Sundays, feasts, festivals; minor ones only when `include_minor`).
  Text colour chosen for contrast (`_text_on`). Long names wrap to 2–3 short lines or shrink; never
  overflow the cell. The 1st of each month also shows the month ("MARCH 1").
- Inside the Saturday ring: a month ring (JANUARY … DECEMBER) whose arcs line up with the dates.
- Outside the Sunday ring: a season band (Advent, Christmas, Epiphany, Lent, Holy Week, Easter,
  Season after Pentecost / Trinity for one-year — reuse `_SEASON_BAND` / `_SEASON_LABEL`), and outside
  that the three "times" (The Time of Christmas / The Time of Easter / The Time of the Church) if it fits
  cleanly.
- Text must be readable without turning your head past 90°: flip text on the lower half (the poster does
  not; ours should).
- Centre: emblem + title + year subtitle, as the existing wheel does.
- Both `three_year` and `one_year` lectionaries (one-year has Gesima Sundays and Trinity numbering).
- Each day cell is addressable for later tap/click: wrap in `<a href="/day/<iso-date>">` (check the real
  day route in `app.py`) with a `<title>` like "Sunday 29 November 2026 — First Sunday in Advent"
  and a `data-date` attribute. Keep an option to omit links (the app and PNG/PDF don't want them).
- Must hold up at poster size (vector) and still read at ~1400 px wide: pick sizes so Sunday names are
  legible at 1400 px and weekday numbers at ~1000 px.

## Data
Use only what the engine already provides (`LiturgicalCalendar.all_events(...)` and the per-day lookup
the Day page uses for colour/season). The reference poster also prints commemorations (e.g. Johann
Sebastian Bach, Monica); the engine has no such dataset — do NOT invent or add one. Note in the report
which cells the poster fills that ours leaves as plain dates, so Albert can decide later.

## Deliverables
1. `liturgical_calendar/wheel_weeks.py` with `build_weeks_wheel_svg(...)` (share helpers with `wheel.py`;
   don't change the existing wheel's output by a single byte — `tests/test_wheel.py` must still pass).
2. Routes: `/wheel?style=weeks` (toggle on `templates/wheel.html` between "Seasons" and "Weeks"),
   `/wheel.svg?style=weeks`, `/wheel.png?style=weeks` — default style unchanged.
3. `tests/test_wheel_weeks.py`: 52 vs 53-week years; every date of the church year appears exactly once;
   first cell is Advent 1 and it is a Sunday; day colours match the engine; one-year vs three-year names;
   bounds years (1583/84 and 2299/2300 as the existing wheel handles them); deterministic output.
4. Samples for review in `docs/weeks-wheel/samples/`: SVG + PNG (2400 px) for 2026–27 three-year,
   2026–27 one-year, and one 53-week year.
5. `docs/weeks-wheel/JOB-1-REPORT.md`: design decisions, real test numbers (whole suite), open questions.

## Rules
- Work only in this worktree. No new dependencies. Don't commit, push or deploy (Claude does after review).
- Don't touch the existing wheel's behaviour, the data files, or unrelated templates.
- Look at your own PNG output before finishing: no overlapping or clipped text, no upside-down labels.
