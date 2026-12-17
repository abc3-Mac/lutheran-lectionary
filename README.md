# Lutheran Lectionary — LCMS Liturgical Calendar

A Flask web app providing a complete liturgical calendar for **LCMS Lutherans** following the **Lutheran Service Book (LSB)**.

## Features

- **Timezone-aware**: "Today" is determined from the user's browser, so the correct date is shown regardless of where the server is hosted. Falls back to server UTC if JavaScript is unavailable.
- **Two lectionary series**: Three-Year (A/B/C) and One-Year Historic — with full One-Year support: Gesima Sundays (Septuagesima, Sexagesima, Quinquagesima), correct Transfiguration placement (Sunday before Septuagesima), and "N Sunday after Trinity" naming throughout the season after Pentecost
- **Remembered preference** — lectionary choice is saved in `localStorage` so every page (including the Today card) reflects your last selection; no server session or login required
- **Full-year calendar view** with liturgical color coding
- **The Liturgical Year wheel** (`/wheel`) — the whole church year as a circular chart: one wedge per Sunday and festival, filled with its liturgical color and grouped into labeled seasons (Advent through the Season after Pentecost/Trinity), with a haloed Agnus Dei at the center. Renders for either lectionary and any year. **Dates on the wheel** come in four styles, chosen on the wheel page or under **Settings → Wheel Dates** (`?dates=` on `/wheel`, `/wheel.png`, `/wheel.svg`): **season date ranges** under each season name (e.g. *Lent · 18 Feb – 28 Mar*, the default), **season start ticks** outside the rim, **every day's date** on each wedge, or **no dates**. Reach it from the **"The Liturgical Year Wheel"** card on the home page (choose the church year and lectionary on the way in) or from **Wheel** in the nav; then download it as a print-quality **PNG** (`/wheel.png`, rendered server-side with `resvg` so it downloads on every browser and device) or a scalable **SVG** (`/wheel.svg`). A `gen_wheel.py` CLI produces PNG/PDF/SVG posters offline
- **Date lookup** — find the liturgical day for any date (1583–2299); weekdays show their governing Sunday's name ("Week of Second Sunday after Trinity") with the appointed readings
- **Minor feast detection** — weekday lookups also surface any sanctoral observance for that date (e.g. "Also today: St. Barnabas, Apostle")
- **File naming utility** — generates `yyyy-mm-dd Sunday Name` labels for sermon/recording files
- **One-Year propers** — every Sunday **and feast day** in the One-Year series displays its full introit (Latin name, Psalm reference, and antiphon text), Collect of the Day, Gradual, and appointed readings — all from the *Common Service Book of the Lutheran Church* (1917), public domain — inline in the calendar via click-to-expand, and on a dedicated printable `/propers` page. Saints' days carry their proper or common collects (Apostles'/Evangelists' commons) where the 1917 book provides them
- **iCal export** — download a `.ics` file for any church year, or subscribe via `webcal://` for a live feed that auto-updates in Apple Calendar, Google Calendar, or Outlook. Event descriptions include the appointed readings, introit and collect (One-Year), and the day's daily lectionary; add `&daily=1` (or tick the checkbox) for a transparent all-day event with the two daily readings on every day of the year, or `&civil=1` to overlay U.S. civil holidays
- **PDF export** — landscape calendar matching LCMS Church Year Calendar format, printable PDFs of the One-Year propers (`/propers/pdf`) and the daily lectionary (`/daily/pdf`), plus a one-page **"Propers for the Day" sheet** for any single date (`/day/<date>/pdf`, with a ⬇ PDF button on every lookup) — bulletin-friendly, with readings, introit, collect, gradual, Hymn of the Day, and the daily lectionary. The sheet comes in two styles: a season-colored **card** layout (default) that mirrors the website, and a minimal, toner-light **plain** print version (⬇ Plain PDF / `?style=document`). One-Year PDFs honor the Advent color preference (violet/blue)
- **About page** — the project's history (from the 1997 *Calendar Explorer* shareware to today) plus a plain-language **sources & permissions** statement, linked as **About** in the nav
- **Scripture popups** — click any reading to see ESV text via the ESV API, shown with the required "(ESV)" copyright attribution. Discontiguous references (e.g. `Matthew 10:5a, 21-33`) render every appointed verse range, and half-verse suffixes (`5a`, `9b`) are normalized to the whole verse so KJV/ASV lookups resolve too
- **Minor feasts toggle** — show principal feasts only, or include the saints' days (St. Stephen, St. John, …) in the calendar list, its PDF and the search, in both LSB series; the LSB iCal export always includes them
- **Civil calendar awareness** — U.S. civil holidays and observances (Mother's Day, Memorial Day, Independence Day, Father's Day, Thanksgiving…) are shown alongside the liturgical day on the Today card and in every date lookup, so they're visible when planning. A holiday that falls on a weekday is also flagged on its **nearest Sunday** (shown lighter, with the actual date — e.g. a Saturday Independence Day surfaces on the Sunday after), since that's the day people gather. Moveable dates are derived programmatically, not hand-typed. They are clearly marked as informational only — never church propers — and can be hidden in Settings or added to the iCal feed with `&civil=1` (the iCal feed lists each holiday on its real date only)
- **Daily lectionary** — the LSB Daily Lectionary's two readings per day (Old + New Testament) appear on the home page Today card, in every date lookup, and in the JSON API; fixed civil dates for the Christmas/Church cycles, movable Ash Wednesday→Trinity readings for the Easter cycle, exactly as appointed. A full-year chart at `/daily` can be browsed, printed, or downloaded as PDF
- **Psalms for the day** — the whole Psalter once a month, morning and evening, as arranged in *The Lutheran Hymnal* (1941), p. 166: the month at `/psalms`, an optional line on the home page and in the date lookup (off by default, turned on in Settings), and JSON at `/api/psalms/<date>`
- **Settings page** — one place (⚙ in the nav) for all preferences: lectionary series, Advent color (contemporary blue vs. historic violet for the One-Year series), light/dark/system theme, **reading font (sans-serif or serif)**, minor feasts default, civil-calendar overlay, and scripture translation for popups and links. Everything is stored in the browser — no account, no server state
- **Hymn of the Day** — the appointed LSB hymn (number and title) for every Sunday and feast in both series, including the per-year A/B/C variations of the Three-Year plan and the distinct One-Year (de tempore) assignments; shown on the Today card, in date lookups, in the calendar's expandable propers row, and in the JSON API. Only hymn numbers and titles are listed (factual data) — hymn texts are never reproduced
- **Almanac** — a suite of calendar and lunar tools (under **Almanac** in the nav), reviving the computational side of the 1997 *Calendar Explorer*: **Moon Phases** (every phase for a year with full/new moon dates, blue moons, and an ecclesiastical-vs-astronomical comparison), **Date of Easter** (Western vs Eastern side by side, with the years they coincide), **Movable Feasts**, **Passover & the Paschal Moon** (the spring full moon reconstructed from 1500 BC to the present), **Easter Statistics**, a **Calendar Converter** (Julian ↔ Gregorian + Julian day number, plus a two-way Roman numeral converter), and a **Help & Guide** page. Computed in pure Python (Meeus); Moon phases match the U.S. Naval Observatory to ~2 minutes, and the 4 BC full moon matches NASA's eclipse catalog to ~8 minutes. Works back to apostolic times (Julian calendar pre-1582); the date of Easter is exact integer arithmetic
- **Historic Lent** — the two ancient ways of keeping the weekdays of Lent (under **Lent** in the nav): the **Historic Lenten Weekday Lectionary** (`/lent/ferial`), the Western rite's proper Mass for *every* day of Lent — Ash Wednesday through Good Friday — for any year, each reading tagged for its Roman or Lutheran provenance (sourced from The Lutheran Missal); every day opens a printable **day card** (`/lent/ferial/<date>`) with a one-page **PDF** (`/lent/ferial/<date>/pdf`). And **The Passion History** (`/lent/passion`), the CSB 1917 harmony of the four Evangelists in seven Parts, readable on a toggle between the Wednesdays of Lent and Holy Week (per the CSB's own rubrics), with KJV links and the historic kneeling rubric. A **sources page** (`/lent/sources`) documents the full Roman-vs-Lutheran history and rubrics with citations. Built on a tradition-scoped data model for future RCL / Roman tracks
- **Search** — find Sundays and feasts by name, Latin introit title, or Scripture reference ("Cantate", "Trinity", "Luke 15")
- **Permalinks** — every date has a shareable URL (`/day/2026-06-07`) with Open Graph tags for clean unfurls on social media; a "Copy permalink" button appears on lookup results
- **Dark mode** — 🌙 toggle in the header, remembered across visits
- **JSON API** — `/api/calendar/<year>` and `/api/day/<date>` for parish websites and bulletin tools (see below)
- Readings sourced from the official **LSB Propers of the Day** (CPH, 2007)

## Live Demo

You can see it running at **[lectionary.collver.biz](https://lectionary.collver.biz)**

## Screenshots

![Live site](screenshots/live-site.png)

## Quick Start (Mac/Linux)

```bash
git clone https://github.com/abc3-Mac/lutheran-lectionary
cd lutheran-lectionary
pip install -r requirements.txt
python app.py
# Open http://localhost:5765
```

## Docker / Home Server

### Quick start

```bash
docker run -d --restart unless-stopped -p 5765:5765 \
  ghcr.io/abc3-mac/lutheran-lectionary:latest
```

The image is multi-arch (`linux/amd64` + `linux/arm64`) — Intel/AMD servers and
Apple Silicon or Raspberry Pi hosts each pull their native build automatically.

Then open `http://localhost:5765` (or replace `localhost` with your server's IP).

### Portainer stack

In Portainer go to **Stacks → Add stack**, paste the contents of
[`docker-compose.yml`](docker-compose.yml), and click **Deploy the stack**.

The included `docker-compose.yml` exposes port `5765` and is ready to use as-is.

### Updating

Pull the newest image and recreate the container:

```bash
docker pull ghcr.io/abc3-mac/lutheran-lectionary:latest
docker rm -f lutheran-lectionary
docker run -d --restart unless-stopped -p 5765:5765 \
  --name lutheran-lectionary \
  ghcr.io/abc3-mac/lutheran-lectionary:latest
```

With a Portainer/Compose stack, instead just **Pull and redeploy** the stack (or
`docker compose pull && docker compose up -d`).

The running version is shown in the site footer (and at `/api/version`). When a
newer GitHub release exists, the site shows an unobtrusive "Update available"
banner linking back here — it never updates anything on its own.

#### Automatic updates with Watchtower (opt-in)

If you'd rather not pull by hand, [Watchtower](https://containrrr.dev/watchtower/)
can watch the image and recreate the container when a new `:latest` is published.
**This is entirely optional — leave it out and updates stay fully manual.**

Add it alongside the app (e.g. in your Compose stack):

```yaml
  watchtower:
    image: containrrr/watchtower
    restart: unless-stopped
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
    command: --cleanup --interval 86400   # check once a day; remove old images
```

Watchtower updates **every** container on the host by default. To limit it to
just this app, label the lectionary container and run Watchtower with
`--label-enable`:

```yaml
  lutheran-lectionary:
    image: ghcr.io/abc3-mac/lutheran-lectionary:latest
    labels:
      - com.centurylinklabs.watchtower.enable=true
```

> Auto-updating means new releases roll out without review. Pin a specific tag
> (instead of `:latest`) if you prefer to vet each release before it deploys.

### Putting it behind Nginx (with HTTPS)

The container serves plain HTTP on port 5765. Nginx handles TLS termination.

**1. Get a certificate with Certbot:**

```bash
certbot certonly --nginx -d lectionary.example.com
```

**2. Nginx site config** (`/etc/nginx/sites-available/lutheran-lectionary`):

```nginx
server {
    listen 80;
    server_name lectionary.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    http2 on;
    server_name lectionary.example.com;

    ssl_certificate     /etc/letsencrypt/live/lectionary.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/lectionary.example.com/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;
    ssl_prefer_server_ciphers on;

    location / {
        proxy_pass         http://127.0.0.1:5765;
        proxy_set_header   Host $host;
        proxy_set_header   X-Real-IP $remote_addr;
        proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;
    }
}
```

**3. Enable and reload:**

```bash
ln -s /etc/nginx/sites-available/lutheran-lectionary /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
```

### Putting it behind Nginx Proxy Manager or Traefik

The container serves plain HTTP on port 5765 — point your proxy at
`http://<host-ip>:5765` or, if on a shared Docker network, at the container name.
Enable SSL/TLS termination at the proxy layer.

### Build from source

```bash
git clone https://github.com/abc3-Mac/lutheran-lectionary
cd lutheran-lectionary
docker build -t lutheran-lectionary .
docker run -d --restart unless-stopped -p 5765:5765 lutheran-lectionary
```

## Copyright & Licensing Policy

This project publishes **only two kinds of content**: facts, and public-domain texts. Nothing under active copyright is reproduced, and no license fees are owed by anyone running or using it.

**Facts (not copyrightable).** Scripture citations, lectionary tables, feast dates, liturgical colors, Latin introit names, and hymn numbers/titles are factual reference data. Copyright protects creative *expression*, not facts — listing "Gospel: Luke 16:19–31" or "LSB 656" infringes nothing, even though the books they point to are copyrighted publications.

**Public-domain texts.** The only liturgical *texts* reproduced are from sources whose copyrights have expired:

- Collects, introits, and graduals from the *Common Service Book of the Lutheran Church* (1917) — the same historic wording later carried into *The Lutheran Hymnal* (TLH, 1941)
- The KJV and ASV Bible translations (see below)

**What is never reproduced:** LSB/CPH collect and introit texts (referenced to the *LSB Altar Book* instead), LSB hymn texts and translations, and ESV text in any stored form.

### Bible Translations

| Translation | Status | Why it's offered |
|---|---|---|
| **ESV** — English Standard Version (default) | © Crossway; used via the official [ESV API](https://api.esv.org) | Crossway grants free API access for non-commercial use. Passages are fetched live, displayed transiently in the popup with the required "(ESV)" copyright attribution, and never stored or republished by this app — exactly the use the API license is designed for. |
| **KJV** — King James Version (1611/1769) | Public domain (US) | Predates copyright law's term limits entirely. |
| **ASV** — American Standard Version (1901) | Public domain | Published 1901; its copyright has long since expired. |

The guiding requirement is **zero license fees**. Translations requiring paid licensing (NIV, NKJV, NASB, etc.) are deliberately excluded. Public-domain texts are served by [bible-api.com](https://bible-api.com); other public-domain options there (WEB, Darby, Young's Literal) could be added on request.

**Reference handling.** Lectionary citations carry forms the Bible APIs don't fully understand. The popup (`static/main.js`) normalizes a reference before fetching: half-verse suffixes such as `5a`/`9b` are stripped to the whole verse (no API serves sub-verse precision, and `bible-api.com` 404s on them), and discontiguous ranges like `Matthew 10:5a, 21-33` — which the ESV API returns as one passage block per contiguous range — are all rendered, not just the first. Pinned by `tests/test_scripture_ref.py`.

## JSON API

Two read-only endpoints for integrating the calendar into parish websites, bulletin generators, or other tools:

```
GET /api/calendar/<year>?lectionary=three_year|one_year|ogtl|selk|wue&minor=0|1
GET /api/day/<YYYY-MM-DD>?lectionary=three_year|one_year|ogtl|selk|wue
```

Examples:

```bash
# Full 2025–2026 church year, one-year series
curl https://lectionary.collver.biz/api/calendar/2025?lectionary=one_year

# A single date
curl https://lectionary.collver.biz/api/day/2026-06-07?lectionary=one_year
```

`<year>` is the church year's starting (Advent) year. Responses include the day's name, season, liturgical color, readings, and — for the One-Year series — introit and collect.

## Development

```bash
pip install -r requirements.txt pytest
python -m pytest tests/    # regression suite: computus, Advent, Trinity numbering, link cleaning, routes
python app.py              # serves on http://127.0.0.1:5765 via waitress
```

Tests run automatically in CI on every push; the Docker image is only built and published if they pass.

## Lectionary Data

All readings are extracted from the **LSB Propers of the Day** (Concordia Publishing House, 2007):

- **Three-Year Series**: 77 Sunday/feast slots × 3 series (A/B/C) = 231 reading sets
- **One-Year Series**: 119 slots including Sundays after Trinity, pre-Lent Sundays, and the full sanctoral calendar

Psalm references include antiphon notations. "Or" alternatives are preserved exactly as printed in the LSB.

### German orders (`ogtl`, `selk`, `wue`)

Two further lectionary values, selectable wherever the LSB series are (calendar, lookup, day pages, settings, JSON API):

- **`ogtl`** — the *Ordnung gottesdienstlicher Texte und Lieder* (EKD/VELKD/UEK, in force since the 1st Sunday in Advent 2018)
- **`selk`** — the same order as received by the SELK, with the exceptions of SELK synod paper 203 (2018)
- **`wue`** — the same order as enacted in Württemberg (Amtsblatt 68, 2019, Nr. 20): the seventh sermon series "Württembergische Reihe (W)", a theme title for each day, Württemberg's colours, hymn and psalm numbers, and its rules for Erntedankfest, Kirchweihfest and Reformationsfest

Day names and Bible references are German ("2. Sonntag im Advent", "Jes 63,15–64,3"); the interface stays English. German references are mapped to English book names for the scripture popup and BibleGateway links (`liturgical_calendar/german_refs.py`). Results add `wochenspruch`, `wochenpsalm`, `wochenlied` (omitted for `selk`), `hallelujavers`, `reihe`, `predigttext` and `predigtreihen`, and for `selk` the `selk_rulings` and `selk_note`. The table `liturgical_calendar/data/ogtl.py` is generated by `tools/gen_ogtl.py` from `sources/german/` (paper 203 and reference fields of kirchenjahr-evangelisch.de — references, hymn numbers and titles only). The calendar rules are tested against the site's dated pages (`sources/german/kirchenjahr-dates.json`, `tests/test_ogtl.py`); see `docs/german/REPORT.md`.

## Series Cycle

| Church Year | Series |
|-------------|--------|
| 2025–2026   | A      |
| 2026–2027   | B      |
| 2027–2028   | C      |

## Roadmap

- **Docker container** — home server deployment with a single `docker run` command
- **Semantic version numbers** — cut `v1.x` git tags + GitHub Releases so the footer/`/api/version` shows a real version instead of a commit SHA, and the in-app "Update available" banner has releases to compare against (build-time version injection and the banner are already wired up)
- **Roman Catholic** — Roman Rite lectionary (Ordinary Form, 3-year cycle)
- **Anglican / Episcopal** — Revised Common Lectionary as used in the Episcopal Church and Anglican Communion
- **Eastern Orthodox** — Byzantine lectionary (Epistle and Gospel pericopes)
- **Lutheran One-Year expanded** ✅ — collects, introit antiphons, and graduals (Common Service Book, 1917) for all 76 One-Year Sundays and feast days, plus sanctoral collects for the saints' days the 1917 book covers; inline in calendar and on a printable `/propers` page (with appointed readings). Advent defaults to historic violet for the One-Year series
- **Single-day Propers PDF** ✅ — one-page printable "Propers for the Day" sheet at `/day/<date>/pdf`, linked from every lookup card; available in a website-matching **card** style (default) or a minimal **plain** print style
- **Server-side ESV proxy** — move ESV fetches behind a Flask route so the API key lives in an env var instead of client-side JS, with passage caching (immutable text → cache indefinitely); hides/rotates the key, protects the shared quota, and centralizes the attribution requirement
- **iCal / webcal export** ✅ — live subscription feed for Apple Calendar, Google Calendar, Outlook
- **Almanac** ✅ — Moon phases, the date of Easter (West/East), movable feasts, the Passover/Paschal moon back to the Exodus era, Easter statistics, and a Julian/Gregorian converter; validated against USNO and NASA data
- **Civil / secular holiday awareness** ✅ — U.S. civil holidays shown alongside the liturgical day (Today card, date lookup), including a weekday holiday's **nearest Sunday** (e.g. a Saturday Independence Day on the Sunday after); togglable in Settings and addable to the iCal feed with `&civil=1`; informational only, kept distinct from church propers. Other countries to follow
- **Trinity Sunday ordinal fix** ✅ — corrected off-by-one in Trinity season numbering; "First Sunday after Trinity" now correctly assigned to the Sunday immediately following Trinity Sunday
- **Mobile-responsive calendar** ✅ — portrait view shows Date + Festival/Sunday only (no truncation); rotate to landscape to see all readings (First Reading, Psalm, Epistle, Gospel); works on Safari, Chrome, and Brave on iOS
- **Bible Gateway link sanitization** ✅ — scripture links now strip liturgical annotations (antiphons, procession notes) and convert optional parenthesized verse ranges to comma-separated ranges so every reading loads correctly on Bible Gateway (~30% of links were previously broken) — thanks to [@TomaceGordon](https://github.com/TomaceGordon) for the contribution!

### Almanac — *Calendar Explorer* revivals (ranked easiest → hardest)

Computational features from Albert's own 1997 *Calendar Explorer 1.86* (shareware; help file recovered June 2026) that the Almanac doesn't yet have. Ordered by implementation difficulty:

1. **Weekday Finder** ✅ — day-of-week for any date (with day-of-year, ISO week, leap-year), plus "when does this date next fall on a chosen weekday" (birthday-on-a-Sunday finder). At `/almanac/weekday`.
2. **Date Calculator** ✅ — days between two dates (weeks + remainder, and a Mon–Fri weekday count) and a date ± N days. At `/almanac/datecalc`.
3. **Islamic (Hijri) civil calendar converter** — Gregorian → Hijri civil date via the deterministic tabular ("civil") algorithm; bolts onto the existing Julian/Gregorian Calendar Converter. Arithmetic-only; validate against a reference table.
4. **Indian (Śaka) civil calendar converter** — Gregorian → Indian national civil date; deterministic arithmetic (per the *Explanatory Supplement to the Astronomical Almanac*, already in CE's bibliography). Slightly fiddlier leap rule than Hijri.
5. **"Calendar Properties" day report** — one panel showing a single date's Gregorian, Julian Day Number, Julian-calendar, Hijri, and Śaka values together. Mostly composition once #3/#4 land (JDN + Julian already exist).
6. **"Year in Brief" 12-month grid** — all twelve mini-months of a year on one page, optionally shaded by liturgical season; reuses the existing season-coloring engine but needs a new print/PDF layout.
7. **Patristic Easter reader** — static reference pages of the primary sources on the Quartodeciman/Nicene Easter controversy (Hippolytus, Eusebius' *Life of Constantine*, the Nicene Synodal Letter, Hefele, Canons of Antioch). No computation — text already recovered from the CE help file — but real transcription/citation-verification effort (per the never-hand-type-liturgical-data rule).
8. **Roman Catholic fixed feasts (199)** — the non-movable General Roman Calendar sanctoral. Data-sourcing and cross-verification heavy, must come from a published authority (not hand-typed), and raises a scope question for a Lutheran project. CE paired this with its movable Three-Year report. *Hardest.*

## Analytics (Umami)

The app has a built-in hook for [Umami](https://umami.is) analytics. No tracking code is stored in the repository — you supply it via environment variables at deploy time.

Add these to your Portainer stack or `docker-compose.yml`:

```yaml
environment:
  FLASK_ENV: production
  UMAMI_SCRIPT_URL: https://analytics.example.com/script.js
  UMAMI_WEBSITE_ID: your-website-id-here
```

If either variable is absent the script tag is simply not rendered, so the app works fine without it.

## License

Released under the [MIT License](LICENSE). You may use, change and redistribute the code, including in commercial work, provided the copyright notice and the license text are kept with it.

The license covers this software. Scripture text fetched from the ESV API remains subject to Crossway's terms, which allow non-commercial use only; anyone running their own instance needs their own ESV API key.

---

Albert Bernard Collver III, Ph.D.
