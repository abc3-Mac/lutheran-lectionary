# "Weeks" Wheel — Job 1 Report

## Summary of Deliverables

| Deliverable | File(s) | Status |
|---|---|---|
| Reference SVG renderer | `liturgical_calendar/wheel_weeks.py` (`build_weeks_wheel_svg`) | Done |
| Web routes & toggle | `app.py` (`/wheel`, `/wheel.svg`, `/wheel.png` with `?style=weeks`), `templates/wheel.html` ("Seasons" / "Weeks" toggle) | Done |
| Unit & route tests | `tests/test_wheel_weeks.py` (24 test cases) | Done |
| Sample renders (SVG + 2400 px PNG) | `docs/weeks-wheel/samples/weeks-2026-27-three-year.{svg,png}`, `weeks-2026-27-one-year.{svg,png}`, `weeks-2027-28-53weeks-three-year.{svg,png}` | Done |
| Existing wheel untouched | `liturgical_calendar/wheel.py` unmodified (0 bytes changed); all 50 tests in `tests/test_wheel.py` pass | Verified |

No new dependencies were added. No data files or unrelated templates were modified. All changes remain uncommitted in this worktree.

---

## Design Decisions

### 1. Canvas, Radii, and Ring Proportions
- **Coordinate system:** `1600 × 1740` SVG units (aspect ratio `1 : 1.0875`, matching the existing wheel's `1000 × 1100` poster proportions), centred at `(800, 912)`.
- **Concentric rings (outer → inner):**
  - **Three Times band** (`r = 728..762`, 34 px): `THE TIME OF CHRISTMAS` (Advent, Christmas, Epiphany), `THE TIME OF EASTER` (Pre-Lent, Lent, Holy Week, Easter, Pentecost), `THE TIME OF THE CHURCH` (Season after Pentecost / Season after Trinity).
  - **Season band** (`r = 687..725`, 38 px): reuses `_SEASON_BAND` and `_SEASON_LABEL` from `wheel.py`, stepping font size cleanly down for 1-week bands so both `HOLY WEEK` and `PENTECOST` render crisply without clipping.
  - **Sunday ring** (`r = 590..682`, **92 px**): exactly `2×` the weekday ring depth (`~74 × 92` px per cell), carrying the day number (or `MONTH 1` on the 1st) above the wrapped Sunday name.
  - **Monday – Saturday rings** (`r = 314..590`, **46 px** each): even the innermost Saturday cell is `~40 × 46` px, keeping weekday numbers (`15 pt` bold in SVG units → `~13 px` at 1400 px wide, `~9.4 px` at 1000 px wide) crisp and legible.
  - **Month ring** (`r = 274..310`, 36 px): `DECEMBER` … `NOVEMBER` aligned to the Saturday cells touching the ring, with alternating warm parchment fills (`#e8dec8` / `#dfd3b8`). In 53-week years where the final Saturday falls on Dec 1 or Dec 2 (e.g. 2027–28), the 1-week trailing segment is labelled `DEC`.
  - **Centre medallion** (`r = 268`): cream ground, gold border, bundled Agnus Dei emblem (`default_emblem_data_uri()`), and upright top-arched motto (*"Behold, the Lamb of God, who takes away the sin of the world"*).

### 2. Year Boundary & Orientation
- **Start angle & gap:** A `5.0°` gap centred at 9 o'clock (`270°`); Advent 1 begins at `272.5°` and runs clockwise through the final Saturday at `267.5°`, placing Lent near 12 o'clock and Season after Pentecost / Trinity across the lower half.
- **Ring key in the gap:** Horizontal `SUN` `MON` `TUE` `WED` `THU` `FRI` `SAT` labels sit in the 9 o'clock corridor with a gold clockwise pointer in the season-band gap, making both the year boundary and ring order self-explanatory without adding legend clutter.
- **No text rotated past 90°:** Every cell spoke at midpoint angle `mid_norm` uses `rot = mid_norm - 180°` on the lower half (`90° < mid_norm < 270°`) and `rot = mid_norm` (normalized to `[-90°, 90°]`) on the upper half, so all cell text stays within `[-90°, +90°]`. Curved `<textPath>` arcs (Three Times, Seasons, Months) sweep clockwise on the upper half and counter-clockwise on the lower half.

### 3. Cell Typography, Borders, and Interactivity
- **Deterministic wrapping:** `_est_text_width` + `_wrap_words` + `_fit_wrapped_text` uses fixed per-character em widths (no platform font metrics, no randomness) and measures against the narrowest chord inside each cell's trapezoidal text box, so no line ever crosses a spoke border.
- **1st of each month:** Displays `MARCH 1`, `APRIL 1`, `AUGUST 1`, etc. on one bold line when it fits at `≥ 9 pt`, and stacks the full uppercase month name above a bold `1` (`SEPTEMBER` / `1`, `DECEMBER` / `1`) on narrower inner rings.
- **Cell & month borders:** Light (`White`) cells use a warm gold-taupe border (`#b8a88a`) so adjacent white Easter/Christmas cells stay crisp; dark liturgical fills use cream (`#f6f1e7`, 85% opacity). A heavier stepped ink line (`#3a3128`) traces exact month boundaries across all seven rings.
- **Addressable cells:** When `include_links=True` (default for `/wheel` and `/wheel.svg`), each day is wrapped in `<a href="/day/YYYY-MM-DD" data-date="YYYY-MM-DD" class="day-cell">` (appending `?lectionary=one_year` for one-year) with `<title>Sunday 29 November 2026 — First Sunday in Advent</title>`. Passing `include_links=False` (used by `/wheel.png` and available for native apps / PDF via `?links=0`) emits `<g data-date="...">` with no `<a>` tags.
- **Swift-port determinism:** Shares `_fmt`, `_polar`, `_annular_sector`, `_arc_between`, `_luminance`, `_text_on`, `COLOR_HEX`, `_SEASON_BAND`, `_SEASON_LABEL` from `wheel.py`; uses fixed English weekday/month tuples (locale-independent); no timestamps or randomness.

---

## Data Coverage vs. the Reference Poster

Our renderer uses **only** what `LiturgicalCalendar` already provides (`all_events(...)` and `lookup(...)`).

### What our wheel fills (2026–27 three-year)
- **Default (`include_minor=False`):** all 52 Sundays + 12 named weekday feasts/festivals (Christmas Eve, Christmas Day, Circumcision and Name of Jesus, Epiphany, Ash Wednesday, Maundy Thursday, Good Friday, Ascension, Nativity of St. John the Baptist, Holy Cross Day, St. Michael and All Angels, All Saints' Day — plus Annunciation when it does not coincide with Maundy Thursday, and Reformation Day when Oct 31 is a weekday).
- **With `include_minor=True`:** all 52 Sundays + 44 named weekday feasts/observances (adding Holy Innocents, New Year's Eve, Holy Week Mon–Wed, Holy Saturday, Easter Mon–Wed, Pentecost Eve/Mon/Tue, Thanksgiving, and the 26 minor sanctoral feasts in `liturgical_calendar/data/sanctoral.py`, such as St. Andrew, St. Stephen, St. John, Confession of St. Peter, Conversion of St. Paul, Presentation, St. Matthias, St. Joseph, St. Mark, Philip & James, Visitation, St. Barnabas, Peter & Paul, Mary Magdalene, St. James, St. Bartholomew, St. Matthew, St. Luke, St. James of Jerusalem, and St. Simon & St. Jude).

### What the printed CPH reference poster fills that ours leaves as plain dates
The CPH poster prints **LSB Commemorations** (~80+ biblical figures, Church Fathers, martyrs, reformers, and hymnwriters from *Lutheran Service Book*, pp. xi–xiii) on ordinary weekdays that our engine does not store. Examples visible on the reference photos that remain plain dates on our wheel:
- **Biblical figures:** Adam & Eve (Dec 19), David (Dec 29), Sarah (Jan 20), Jacob (Feb 5), Philemon & Onesimus (Feb 15), Aquila, Priscilla & Apollos (Feb 13), Job (May 9), Esther (May 24), Jeremiah (Jun 26), Isaiah (Jul 6), Ruth (Jul 16), Elijah (Jul 20), Ezekiel (Jul 21), Mary, Martha & Lazarus (Jul 29), Joseph of Arimathea (Jul 31), Joanna, Mary & Salome (Aug 3), Isaac (Aug 16), Samuel (Aug 20), Joshua (Sep 1), Hannah (Sep 2), Moses (Sep 4), Zacharias & Elizabeth (Sep 5).
- **Church Fathers & early martyrs:** Basil/Gregory/Gregory (Jan 10), John Chrysostom (Jan 27), Polycarp (Feb 23), Perpetua & Felicitas (Mar 7), Patrick (Mar 17), Anselm (Apr 21), Athanasius (May 2), Cyril & Methodius (May 11), Justin (Jun 1), Irenaeus (Jun 28), Lawrence (Aug 10), Bernard of Clairvaux (Aug 19), Monica (Aug 27), Augustine of Hippo (Aug 28), Gregory the Great (Sep 3), Cyprian of Carthage (Sep 16), Ignatius of Antioch (Oct 17).
- **Lutheran reformers, hymnwriters & figures:** Philipp Melanchthon (Feb 16), Martin Luther (Feb 18), Lucas Cranach & Albrecht Dürer (Apr 6), Johann Walther (Apr 24), C. F. W. Walther (May 7), Philipp Nicolai / Johann Heermann / Paul Gerhardt (Oct 26), Johann Sebastian Bach (Jul 28), Robert Barnes (Jul 30), Johann Gerhard (Aug 17), Martin Chemnitz (Nov 9), Nikolai Frederik Severin Grundtvig (Sep 2 / Nov).
- **Sunday annotations:** The poster also prints `[Proper N]` under each Pentecost Sunday and the displaced commemoration/minor feast on Sundays (e.g. *St. James the Elder* on Jul 25, *St. Mary* on Aug 15, *Martyrdom of St. John the Baptist* on Aug 29).

---

## Visual Verification (2400 px & 1400 px PNGs)

All three required samples were rasterized with `resvg` at 2400 px wide (plus a 1400 px check and zoomed quadrant crops, including an `include_minor=True` stress check) and inspected by eye. First-pass inspection caught and led to five fixes before finalizing:
1. **Upside-down centre motto:** Copying `wheel.py`'s top-starting full-circle `motto_path` placed the text upside-down at 6 o'clock; changed to a bottom-starting clockwise circle so the motto arches upright across 12 o'clock.
2. **Weekday colour bleed from `holy_innocents` & `st_michael`:** `LiturgicalCalendar.lookup()` did not skip `holy_innocents` (Dec 28) or `st_michael` (observed Sunday) when resolving subsequent weekdays, causing Dec 29–30 to paint red and St. Michael's Mon–Sat to paint white. Guarded in `wheel_weeks.py` so ordinary weekdays keep their seasonal ground colour (Christmas White / Ordinary Time Green).
3. **Blank 1-week season bands:** `HOLY WEEK` and `PENTECOST` had dropped out because the initial minimum font size was 11.5 pt; stepped down to `10.2 pt / 9.0 pt` so both labels render crisply inside their 1-week arcs.
4. **Long 1st-of-month names on inner rings:** Raised the single-line threshold from `7.5 pt` to `9.0 pt` so long names (`DECEMBER 1`, `SEPTEMBER 1`, `OCTOBER 1`) stack cleanly with a bold `13 pt` `1` below.
5. **53-week trailing month sliver:** Added 3-letter `DEC` label for the 1-week trailing December arc in 53-week years (2027–28).

Re-inspection of all three final 2400 px PNGs and the 1400 px render confirmed zero overlapping text, zero clipped labels, and zero upside-down text.

---

## Test Results

Command: `python3 -m pytest -q`

- **Whole test suite:** **413 passed** in 1.78s (0 failed, 0 skipped)
  - Existing suite (including all 50 tests in `tests/test_wheel.py`): **389 passed**
  - New `tests/test_wheel_weeks.py`: **24 passed**
    - 52-week (364 cells) vs. 53-week (371 cells) years
    - Every date of the church year appears exactly once in chronological order, starting on Sunday `advent_1` (checked on 2026, 2027, 1583, 2299)
    - 1st-of-month labels (`MARCH 1`, `APRIL 1`, `AUGUST 1`, `SEPTEMBER 1`, `JANUARY 1`)
    - Engine colour parity across seasonal grounds, principal feasts, and `include_minor` on/off
    - One-year vs. three-year bands and Sunday names (`PRE-LENT`, `Septuagesima`/`Sexagesima`/`Quinquagesima`, `SEASON AFTER TRINITY`, `First Sunday after Trinity` vs. `SEASON AFTER PENTECOST`, `Second Sunday after Pentecost`)
    - Clickable `/day/<iso-date>` links, `<title>` format, `data-date`, and `include_links=False`
    - All 364 cell rotation angles strictly within `[-90°, +90°]`
    - Byte-identical deterministic output across repeated calls
    - Bounds & representative years (`1583`, `1700`, `1999`, `2026`, `2027`, `2299`) × both lectionaries × both `include_minor` values produce valid XML
    - Web routes `/wheel?style=weeks`, `/wheel.svg?style=weeks`, `/wheel.png?style=weeks`, toolbar toggle, unknown-style fallback, and unchanged default `/wheel`

---

## Open Questions for Albert & Claude

1. **`calculator.py` weekday lookup quirks (left untouched per Job 1 rules):**
   - `LiturgicalCalendar.lookup()` lets `holy_innocents` (Dec 28) govern Dec 29–30 (returning Red instead of Christmas White) and lets `st_michael` (observed Sunday) govern Mon–Sat of that week (returning White instead of Green), unlike `reformation` and `all_saints` which `calculator.py` explicitly skips on lines 615–618. `wheel_weeks.py` currently corrects both locally; fixing them in `calculator.py` would also fix `/day/<date>` and simplify the Swift port.
   - For the upper bound year `2299–2300`, `next_advent_1` is `2300-12-02`, so Nov 27–Dec 1, 2300 fall past `lookup()`'s `MAX_ADVENT_YEAR + 1, 11, 26` guard and return `None`. `wheel_weeks.py` falls back to the governing Sunday (`2300-11-25`) so 2299–2300 renders all 364 days cleanly.
2. **LSB Commemorations dataset:** Should a future job add the ~80 LSB commemorations (Bach, Luther, Monica, Augustine, etc.) as an optional layer (or toggle) on the Weeks wheel, or keep it strictly to Sundays and sanctoral feasts?
3. **Pentecost week weekdays (Mon–Sat after Pentecost):** `cal.lookup()` returns Red for the entire Week of Pentecost (matching LSB rubric for the Octave/Week of Pentecost), whereas the CPH poster turns Mon–Sat green. We followed the engine (Red) — confirm if that is preferred.
4. **Day of Thanksgiving under `include_minor`:** In `three_year.py`, `thanksgiving` is marked `minor: True`, so it appears on the Weeks wheel only when `Minor feasts` is checked. Should Thanksgiving remain tied to `include_minor` for engine consistency, or always show?
5. **Sunday festival displacement:** When Reformation Day (Oct 31), All Saints (observed), or St. Michael (observed) falls on a Sunday, `cal.lookup()` returns the festival name and colour (Red / White / White), which we render on the Sunday cell so clicking the cell matches `/day/<date>`. If Albert prefers showing the ordinal Sunday name alongside or instead of the observed festival on observed Sundays (e.g. `All Saints' Day` appearing on both Mon Nov 1 and Sun Nov 7 in 2027), we can adjust before the Swift port.


---

## Commemorations (Follow-Up)

### 1. Data Module (Single Source of Truth)
- Added `liturgical_calendar/data/commemorations.py`, which loads `liturgical_calendar/data/commemorations.json` verbatim at import time (all 81 entries from *Lutheran Service Book* (2006), pp. xii–xiii — no entries edited, added, or altered).
- Exports `SOURCE`, `COMMEMORATIONS` (81-item tuple), `COMMEMORATIONS_BY_DATE` (keyed by `(month, day)`), `commemoration_for(month, day)`, `commemoration_for_date(d)`, and `format_commemoration(comm)` (formats `"<name>, <title>"`, omitting the comma when `title` is empty).

### 2. Weeks Wheel Option (`commemorations: bool = False`)
- Added `commemorations: bool = False` to `build_weeks_wheel_svg(...)` in `liturgical_calendar/wheel_weeks.py`.
- **When off (default):** output is **byte-for-byte identical** to Job 1's SVG output (verified against Job 1 baselines for 2026–27 three-year, 2026–27 one-year, and 2027–28 53-week).
- **When on:**
  - Any cell with no feast/festival displays the commemoration's `name` (never `title`) under the date number in a lighter italic style (`font-style="italic"`, `opacity="0.88"`, max `7.4 pt` vs. `8.5 pt` for feasts).
  - **Feast-wins rule:** Sundays and feasts/festivals always keep the cell text (e.g. `2026-11-29` keeps *First Sunday in Advent* rather than *Noah*; `2027-02-10` keeps *Ash Wednesday* rather than *Silas*).
  - **Colour invariance:** commemorations never alter any cell's liturgical fill colour.
  - **Tooltips & overflow protection:** `_fit_commemoration_text(...)` wraps words, shrinks smoothly down to `4.2 pt` (up to 4 lines), and abbreviates the final line with a trailing ellipsis (`…`) as a last resort so long names never overflow. The full `"name, title"` (or `"name"` when `title` is empty) always goes into the cell's `<title>`.
- **Routes & UI:** `/wheel`, `/wheel.svg`, and `/wheel.png` accept `&commemorations=1` for `style=weeks` only (default off). `templates/wheel.html` adds a **Commemorations** checkbox next to **Minor feasts** only in Weeks mode and carries `&commemorations=1` onto the PNG/SVG download links; the Seasons wheel is unchanged.

### 3. Settings Preference & Dated Pages
- Added **Commemorations** ("Show commemorations" / "Hide commemorations (default)") to `templates/settings.html`, stored in `localStorage` under `lcms_commemorations` (default `'0'`) and synced to a `lcms_commemorations` cookie (plus sync guard in `static/main.js`) so server-rendered pages reflect the preference without injecting markup when off.
- **When off (default):** every existing page (`/`, `/day/...`, `/lookup`, `/calendar`, `/daily`, `/search`, `/wheel` default Seasons) is **100% byte-for-byte identical** to its pre-commemorations output (verified against captured baselines).
- **When on:**
  - **Day page (`/day/...`), Date Lookup (`/lookup`), and Today (`/`):** shows `"Commemoration: <name>, <title>"` (omitting the comma when `title` is empty) directly under the day heading as a secondary italic line, including on Sundays and feast days, without changing the day's observance, colour, propers, or daily readings.
  - **Calendar (`/calendar`):** existing rows on commemoration dates carry a secondary `Commemoration: <name>` tag; commemoration dates without a row of their own receive a clearly secondary italic row (`row-commemoration`) with date, linked name/title, and `"Commemoration"` badge in the season's colour (no readings or propers).
  - **Daily Lectionary (`/daily`):** weekdays carrying a commemoration display its name in a secondary italic `.daily-comm` line inside the date cell.
  - **Search (`/search`):** finds commemorations by name or title (results badged `"Commemoration"` and linked to `/day/<iso-date>`) **only when the preference is on** — gating Search on the preference keeps `/search` byte-identical when off (minor feasts remain always searchable as before).

### 4. Engine Field & `goldens/` Impact for the Swift Port (`LectionaryKit`)
- `LiturgicalCalendar.lookup(d, lectionary)` in `liturgical_calendar/calculator.py` now **always** includes `"commemoration": {"name": ..., "title": ...}` or `None` on every returned day dict regardless of display preferences. `/api/day/<date_str>` and `/api/today` expose this field automatically.
- `liturgical_calendar/ical_export.py`, `LiturgicalCalendar.all_events(...)`, and `/api/calendar/<year>` were **not** changed.
- **Golden files note:** This web repository does not contain a `goldens/` directory (the cross-platform parity goldens live in the companion Swift `LectionaryKit` repository). Once the new `commemoration` field is mirrored in `LectionaryKit` and goldens are regenerated there:
  - **Will change:** any per-day `lookup` / `/api/day/<date>` / `/api/today` golden JSON snapshots (every day gains `"commemoration": { "name": ..., "title": ... }` on the 81 fixed dates or `"commemoration": null` on all other dates), plus any new Weeks-wheel golden SVGs generated with `commemorations=True`.
  - **Will NOT change:** `all_events` / `/api/calendar/<year>` goldens, `ical_export` `.ics` goldens, Seasons-wheel SVG goldens, and Weeks-wheel SVG goldens with `commemorations=False`.

### 5. Sample Renders (Visually Verified)
- `docs/weeks-wheel/samples/weeks-2026-27-three-year-commemorations.{svg,png}` (2400 px PNG)
- `docs/weeks-wheel/samples/weeks-2026-27-one-year-commemorations.{svg,png}` (2400 px PNG)
- Inspected full 2400 px renders plus zoomed crops of August (`28 Jul` *Johann Sebastian Bach*, `27 Aug` *Monica*, `28 Aug` *Augustine of Hippo*, `1 Sep` *Joshua*), May/June (`21 May` *Emperor Constantine…* cleanly ellipsized on line 4 with zero overflow, `1 Jun` *Justin*, `25 Jun` *Presentation of the Augsburg Confession*), Oct/Nov (`26 Oct` *Philipp Nicolai, Johann Heermann, and Paul Gerhardt* fitting completely in 3 lines; `29 Nov` *First Sunday in Advent* winning over *Noah*), and Jan/Feb (plus a 2027–28 check where `10 Jan` falls on Monday: *Basil the Great of Caesarea, Gregory of Nazianzus, and Gregory of Nyssa* fits completely in 4 lines with zero clipping).

### 6. Test Results
Command: `python3 -m pytest -q`

- **Whole test suite:** **427 passed** in 2.13s (0 failed, 0 skipped)
  - Original suite: **389 passed**
  - `tests/test_wheel_weeks.py`: **24 passed**
  - `tests/test_commemorations.py`: **14 passed** (81-entry verbatim load, `(month, day)` and `date` lookups, `format_commemoration` comma handling, engine `lookup` / `/api/day` / `/api/today` field presence, Weeks wheel off byte-identity, Weeks wheel on cells + feast-wins + colour invariance + long names, wheel routes & checkbox, Settings preference, and on/off tests for Day/Lookup, Today, Calendar, Daily Lectionary, and Search)
