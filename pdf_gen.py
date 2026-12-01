"""
PDF generation for the Liturgical Calendar using ReportLab.
Produces a landscape, tabular output matching the LCMS Church Year Calendar PDF.

Color palette matches the official LCMS PDF exactly:
  Advent      #0070C0  royal blue
  Lent        #7030A0  purple
  Holy Week   #C00000  crimson
  Ash Wed     #000000  black
  Pentecost   #FF0000  red
  Ordinary    #00B050  green
  White seas  no row color (white rows, bold label)
"""

import io
from datetime import date

from reportlab.lib          import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles   import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units    import inch
import re

from reportlab.platypus     import (
    SimpleDocTemplate, Table, TableStyle, Spacer
)
from reportlab.platypus     import Paragraph as _RLParagraph
from reportlab.lib.enums    import TA_CENTER, TA_LEFT

from liturgical_calendar.calculator import LiturgicalCalendar

# A bare "&" that does not begin an entity ("Through our Lord, &c.") is read by
# ReportLab's markup parser as a broken entity and printed as "&c.;".
_BARE_AMP = re.compile(r"&(?!(?:[A-Za-z][A-Za-z0-9]*|#[0-9]+|#x[0-9A-Fa-f]+);)")


def Paragraph(text, *args, **kwargs):
    if isinstance(text, str):
        text = _BARE_AMP.sub("&amp;", text)
    return _RLParagraph(text, *args, **kwargs)

# ---------------------------------------------------------------------------
# Exact LCMS PDF colors
# ---------------------------------------------------------------------------
C_ADVENT   = colors.HexColor("#0070C0")   # Royal blue
C_LENT     = colors.HexColor("#7030A0")   # Purple
C_HOLYWK   = colors.HexColor("#C00000")   # Crimson / Scarlet
C_ASHWED   = colors.HexColor("#1A1A1A")   # Near-black (Ash Wednesday)
C_PENT     = colors.HexColor("#FF0000")   # Bright red (Pentecost, Reformation)
C_GREEN    = colors.HexColor("#00B050")   # Dark green (Ordinary Time)
C_WHITE_LBL= colors.HexColor("#555555")   # Dark gray label for white seasons
C_GOLD     = colors.HexColor("#C9A84C")   # Gold accent for white-season label bg

SEASON_COLORS = {
    "Advent":       (C_ADVENT,    colors.white),
    "Lent":         (C_LENT,      colors.white),
    "Pre-Lent":     (C_LENT,      colors.white),
    "Holy Week":    (C_HOLYWK,    colors.white),
    "Pentecost":    (C_PENT,      colors.white),
    "Ordinary Time":(C_GREEN,     colors.white),
    # White-season labels: dark gray text on very light background
    "Christmas":    (colors.HexColor("#F0F0F0"), colors.HexColor("#222")),
    "Epiphany":     (colors.HexColor("#F0F0F0"), colors.HexColor("#222")),
    "Easter":       (colors.HexColor("#F0F0F0"), colors.HexColor("#222")),
    "Ash Wednesday":(C_ASHWED,    colors.white),
}
# Ash Wednesday slot gets black treatment via color field, not season name
COLOR_OVERRIDES = {
    "Black":   (colors.HexColor("#1A1A1A"), colors.white),
    "Blue":    (C_ADVENT,  colors.white),
    "Purple":  (C_LENT,    colors.white),
    "Scarlet": (C_HOLYWK,  colors.white),
    "Red":     (C_PENT,    colors.white),
    "Green":   (C_GREEN,   colors.white),
}

HEADER_BG = colors.HexColor("#1F3864")   # Dark navy — matches PDF header
ROW_WHITE = colors.white
ROW_ALT   = colors.HexColor("#F5F5F5")

PAGE_W, PAGE_H = landscape(letter)
MARGIN = 0.45 * inch


# ---------------------------------------------------------------------------
# Paragraph styles
# ---------------------------------------------------------------------------
def _style(name="Normal", **kw):
    styles = getSampleStyleSheet()
    base   = styles.get(name, styles["Normal"])
    return ParagraphStyle(name + "_lc", parent=base, **kw)

TITLE_STYLE  = _style("Title",  fontSize=13, textColor=colors.HexColor("#1F3864"),
                      spaceAfter=2, alignment=TA_CENTER, fontName="Helvetica-Bold")
SUB_STYLE    = _style("Normal", fontSize=9,  textColor=colors.HexColor("#0070C0"),
                      spaceAfter=1, alignment=TA_CENTER, fontName="Helvetica-Bold")
DATE_STYLE   = _style("Normal", fontSize=6,  textColor=colors.HexColor("#888888"),
                      spaceAfter=4, alignment=TA_CENTER)
HEAD_STYLE   = _style("Normal", fontSize=7,  textColor=colors.white,
                      fontName="Helvetica-Bold", alignment=TA_CENTER)
CELL_STYLE   = _style("Normal", fontSize=6.5, leading=8, fontName="Helvetica")
CELL_BOLD    = _style("Normal", fontSize=6.5, leading=8, fontName="Helvetica-Bold")
SEASON_STYLE = _style("Normal", fontSize=7,  textColor=colors.white,
                      fontName="Helvetica-Bold", alignment=TA_CENTER, leading=9)


def _cell(text, bold=False):
    s = CELL_BOLD if bold else CELL_STYLE
    return Paragraph(str(text) if text else "", s)

def _season_cell(text, txt_color=colors.white):
    st = ParagraphStyle("sc", parent=SEASON_STYLE, textColor=txt_color)
    return Paragraph(str(text) if text else "", st)


def _ref_text(readings_parsed, label):
    for r in readings_parsed:
        if r["label"] == label:
            text = r["ref"]
            alts = r.get("alts", [])
            if alts:
                text += " / " + " / ".join(alts)
            return text
    return ""


def build_pdf(cal: LiturgicalCalendar, events: list, lectionary: str) -> io.BytesIO:
    buf = io.BytesIO()

    series_label = (
        f"Three-Year Series {cal.series}" if lectionary == "three_year"
        else _GERMAN_PDF_LABELS[lectionary] + f" · Predigtreihe {_reihe(cal.advent_year)}"
        if lectionary in _GERMAN_PDF_LABELS
        else "One-Year (Historic) Series"
    )

    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(letter),
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=MARGIN,  bottomMargin=MARGIN,
    )

    story = []

    # ---- Title block (matches PDF: bold blue title, bold blue series, orange date range) ----
    story.append(Paragraph(
        f"{cal.advent_year}–{cal.civil_year} Church Year Calendar", TITLE_STYLE
    ))
    story.append(Paragraph(series_label, SUB_STYLE))
    story.append(Paragraph(
        f"{cal.advent_1.strftime('%b. %-d, %Y')} — {cal.last_sunday.strftime('%b. %-d, %Y')}",
        _style("Normal", fontSize=8, textColor=colors.HexColor("#C55A00"),
               alignment=TA_CENTER, fontName="Helvetica-Bold", spaceAfter=6),
    ))

    # ---- Column widths — landscape letter usable ≈ 10" ----
    col_widths = [
        0.70 * inch,  # Season
        0.65 * inch,  # Date
        1.40 * inch,  # Festival / Sunday Name
        1.55 * inch,  # First Reading
        1.05 * inch,  # Psalm
        1.55 * inch,  # Epistle
        2.10 * inch,  # Gospel
    ]

    headers = ["Season", "Date", "Festival / Sunday",
               "First\nReading", "Psalm", "Epistle", "Gospel"]
    german = lectionary in _GERMAN_PDF_LABELS
    if german:
        # One more column for the proper of the week: Wochenspruch, sermon text, Wochenlied.
        col_widths = [0.78 * inch, 0.55 * inch, 1.35 * inch, 1.25 * inch, 0.95 * inch,
                      1.25 * inch, 1.30 * inch, 2.57 * inch]
        headers = headers + ["Proper of the Week"]
    header_row = [Paragraph(h, HEAD_STYLE) for h in headers]

    all_rows   = [header_row]
    row_styles = []
    row_idx    = 1

    current_season = None

    for ev in events:
        season  = ev.get("season", "")
        color   = ev.get("color", "")
        d       = ev["date"]
        name    = ev.get("name", "")
        is_feast= ev.get("is_feast", ev.get("feast", False))
        rp      = ev.get("readings_parsed", [])

        # Season label — only on first row of each season
        if season != current_season:
            season_label   = season.upper()
            current_season = season
        else:
            season_label = ""

        # Pick label cell color: color field takes priority (handles Ash Wed, Good Fri)
        if german and color not in COLOR_OVERRIDES:
            lbl_bg, lbl_fg = SEASON_COLORS["Christmas"]       # the white seasons' label
        elif color in COLOR_OVERRIDES:
            lbl_bg, lbl_fg = COLOR_OVERRIDES[color]
        else:
            lbl_bg, lbl_fg = SEASON_COLORS.get(season, (C_GREEN, colors.white))

        # Date display
        date_str = d.strftime("%b. %-d")
        if d.year != cal.advent_year and d.year != cal.civil_year:
            date_str += f"\n{d.year}"
        elif d.year == cal.civil_year and d.month <= 2:
            date_str = d.strftime("%b. %-d\n") + str(d.year)

        if german:
            form = ev.get("form")
            name = _x(name)
            if form == "alternative":
                name = f"<i>or:</i> {name}"
            elif form == "service":
                name = f"<i>also:</i> {name}"
        row = [
            _season_cell(season_label, lbl_fg),
            _cell(date_str),
            _cell(name, bold=is_feast),
            _cell(_ref_text(rp, "First Reading")),
            _cell(_ref_text(rp, "Psalm")),
            _cell(_ref_text(rp, "Epistle")),
            _cell(_ref_text(rp, "Gospel")),
        ]
        if german:
            row.append(_cell(_german_week_cell(ev)))
        all_rows.append(row)

        # Season label cell background
        row_styles.append(("BACKGROUND", (0, row_idx), (0, row_idx), lbl_bg))
        row_styles.append(("TEXTCOLOR",  (0, row_idx), (0, row_idx), lbl_fg))
        row_styles.append(("FONTNAME",   (0, row_idx), (0, row_idx), "Helvetica-Bold"))

        # Data rows: white background, feasts get a subtle cream tint
        if is_feast:
            row_styles.append(("BACKGROUND", (1, row_idx), (-1, row_idx),
                                colors.HexColor("#FFFBF0")))
        elif row_idx % 2 == 0:
            row_styles.append(("BACKGROUND", (1, row_idx), (-1, row_idx), ROW_ALT))
        else:
            row_styles.append(("BACKGROUND", (1, row_idx), (-1, row_idx), ROW_WHITE))

        row_idx += 1

    base_style = [
        # Header row
        ("BACKGROUND",   (0, 0), (-1, 0),  HEADER_BG),
        ("TEXTCOLOR",    (0, 0), (-1, 0),  colors.white),
        ("FONTNAME",     (0, 0), (-1, 0),  "Helvetica-Bold"),
        ("FONTSIZE",     (0, 0), (-1, 0),  7),
        ("ALIGN",        (0, 0), (-1, 0),  "CENTER"),
        ("VALIGN",       (0, 0), (-1, 0),  "MIDDLE"),
        # Data rows
        ("VALIGN",       (0, 1), (-1, -1), "TOP"),
        ("FONTSIZE",     (0, 1), (-1, -1), 6.5),
        ("LEADING",      (0, 1), (-1, -1), 8),
        ("ALIGN",        (0, 1), (0, -1),  "CENTER"),   # season col centered
        ("ALIGN",        (1, 1), (1, -1),  "CENTER"),   # date col centered
        # Grid
        ("GRID",         (0, 0), (-1, -1), 0.3, colors.HexColor("#CCCCCC")),
        ("LINEBELOW",    (0, 0), (-1, 0),  1.0, colors.white),
        # Padding
        ("LEFTPADDING",  (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING",   (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 2),
    ] + row_styles

    table = Table(all_rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle(base_style))

    story.append(table)
    doc.build(story)
    buf.seek(0)
    return buf


def _german_week_cell(ev: dict) -> str:
    bits = []
    if ev.get("wochenspruch"):
        bits.append(f"<b>Wochenspruch</b> {_x(ev['wochenspruch'])}")
    if ev.get("predigttext"):
        bits.append(f"<b>Predigtreihe {_x(ev.get('reihe'))}</b> {_x(ev['predigttext'])}")
    if ev.get("wue_reihe"):
        bits.append(f"<b>W</b> {_x(ev['wue_reihe'])}")
    if ev.get("wochenlied"):
        bits.append(_x(ev["wochenlied"][0]))
    for r in ev.get("selk_rulings") or []:
        if r["replacement"]:
            bits.append(f"<i>SELK {_GERMAN_RULING_LABELS.get(r['reading'], r['reading'])}: {_x(r['text'])}</i>")
    return "<br/>".join(bits)


# ---------------------------------------------------------------------------
# Daily Lectionary PDF — portrait table, one section per month
# ---------------------------------------------------------------------------

def build_daily_pdf(advent_year: int, months: list) -> io.BytesIO:
    """Build a portrait PDF of the full-year LSB Daily Lectionary.

    `months` is the structure produced by app._daily_year_days():
    [{"month": "December 2025", "days": [{"date_str", "ot", "nt"}, ...]}, ...]
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter,
        leftMargin=0.6 * inch, rightMargin=0.6 * inch,
        topMargin=0.5 * inch, bottomMargin=0.5 * inch,
        title=f"LSB Daily Lectionary {advent_year}–{advent_year + 1}",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DailyTitle", parent=styles["Title"], fontSize=15, spaceAfter=2)
    sub_style = ParagraphStyle(
        "DailySub", parent=styles["Normal"], fontSize=9,
        textColor=colors.HexColor("#555555"), alignment=TA_CENTER, spaceAfter=10)
    month_style = ParagraphStyle(
        "DailyMonth", parent=styles["Heading2"], fontSize=11,
        textColor=colors.HexColor("#1A3A5C"), spaceBefore=10, spaceAfter=3)

    story = [
        Paragraph(f"LSB Daily Lectionary — {advent_year}–{advent_year + 1} Church Year", title_style),
        Paragraph("Two readings for every day — for personal or family devotion", sub_style),
    ]

    col_widths = [1.5 * inch, 2.9 * inch, 2.9 * inch]
    header_bg = colors.HexColor("#1A3A5C")

    for m in months:
        rows = [["Date", "Old Testament", "New Testament"]]
        for d in m["days"]:
            rows.append([d["date_str"], d["ot"], d["nt"]])
        table = Table(rows, colWidths=col_widths, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND",   (0, 0), (-1, 0), header_bg),
            ("TEXTCOLOR",    (0, 0), (-1, 0), colors.white),
            ("FONTNAME",     (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",     (0, 0), (-1, 0), 8),
            ("FONTNAME",     (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE",     (0, 1), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.HexColor("#F5F4F0")]),
            ("GRID",         (0, 0), (-1, -1), 0.3, colors.HexColor("#CCCCCC")),
            ("LEFTPADDING",  (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING",   (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING",(0, 0), (-1, -1), 2),
        ]))
        story.append(Paragraph(m["month"], month_style))
        story.append(table)

    doc.build(story)
    buf.seek(0)
    return buf


# ---------------------------------------------------------------------------
# One-Year Propers PDF — introit + collect per Sunday, grouped by season
# ---------------------------------------------------------------------------

SEASON_HEX = {
    "season-blue": "#0070C0", "season-white": "#D4AA40", "season-green": "#00B050",
    "season-purple": "#7030A0", "season-scarlet": "#C00000", "season-red": "#FF0000",
    "season-black": "#000000",
}


def _season_hex(color_class: str, violet_advent: bool = False) -> str:
    """Season color hex. When violet_advent is set (the One-Year/historic Advent
    preference), the blue Advent color renders as violet instead."""
    if violet_advent and color_class == "season-blue":
        return SEASON_HEX["season-purple"]
    return SEASON_HEX.get(color_class, "#1A3A5C")


def build_propers_pdf(advent_year: int, sections: list, violet_advent: bool = True) -> io.BytesIO:
    """Portrait PDF of the one-year propers.

    `sections` is the structure from app._propers_sections():
    [{"season": "Advent", "events": [{date_str, name, color_class, introit, collect}, ...]}, ...]
    """
    from reportlab.platypus import KeepTogether

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter,
        leftMargin=0.7 * inch, rightMargin=0.7 * inch,
        topMargin=0.55 * inch, bottomMargin=0.55 * inch,
        title=f"One-Year Propers {advent_year}–{advent_year + 1}",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "PropTitle", parent=styles["Title"], fontSize=15, spaceAfter=2)
    sub_style = ParagraphStyle(
        "PropSub", parent=styles["Normal"], fontSize=9,
        textColor=colors.HexColor("#555555"), alignment=TA_CENTER, spaceAfter=12)
    date_style = ParagraphStyle(
        "PropDate", parent=styles["Normal"], fontSize=8,
        textColor=colors.HexColor("#777777"), spaceBefore=8)
    name_style = ParagraphStyle(
        "PropName", parent=styles["Normal"], fontSize=11,
        fontName="Helvetica-Bold", spaceAfter=2)
    introit_style = ParagraphStyle(
        "PropIntroit", parent=styles["Normal"], fontSize=9, spaceAfter=2)
    collect_style = ParagraphStyle(
        "PropCollect", parent=styles["Normal"], fontSize=9, leading=12,
        fontName="Helvetica-Oblique", leftIndent=10, spaceAfter=4)
    source_style = ParagraphStyle(
        "PropSource", parent=styles["Normal"], fontSize=7.5,
        textColor=colors.HexColor("#888888"), spaceBefore=16)

    story = [
        Paragraph(f"One-Year (Historic) Propers — {advent_year}–{advent_year + 1} Church Year", title_style),
        Paragraph("Introit, Collect, Gradual, and Readings for every Sunday and feast day", sub_style),
    ]

    for sec in sections:
        hexcol = _season_hex(sec["events"][0].get("color_class", ""), violet_advent=violet_advent)
        season_style = ParagraphStyle(
            f"Season{sec['season']}", parent=styles["Heading2"], fontSize=12,
            textColor=colors.HexColor(hexcol), spaceBefore=14, spaceAfter=2)
        story.append(Paragraph(sec["season"].upper(), season_style))
        for ev in sec["events"]:
            block = [
                Paragraph(ev["date_str"], date_style),
                Paragraph(ev["name"], name_style),
            ]
            intro = ev.get("introit")
            if intro:
                block.append(Paragraph(
                    f"<b>Introit:</b> <i>{intro['name']}</i> — {intro['ref']}", introit_style))
                if intro.get("text"):
                    block.append(Paragraph(intro["text"], collect_style))
            if ev.get("collect"):
                block.append(Paragraph(f"<b>Collect:</b> {ev['collect']}", collect_style))
            if ev.get("gradual"):
                block.append(Paragraph(f"<b>Gradual:</b> {ev['gradual']}", collect_style))
            rp = ev.get("readings_parsed")
            if rp:
                parts = []
                for r in rp:
                    refs = " or ".join([r["ref"]] + list(r.get("alts") or []))
                    parts.append(f"{r['label']}: {refs}")
                block.append(Paragraph("<b>Readings:</b> " + " &nbsp;·&nbsp; ".join(parts),
                                       introit_style))
            story.append(KeepTogether(block))

    story.append(Paragraph(
        "Introits, Collects, and Graduals from the Common Service Book of the Lutheran Church (1917), "
        "public domain — the same historic wording later carried into The Lutheran Hymnal (TLH, 1941). "
        "For LSB collect and introit texts, see the LSB Altar Book.", source_style))

    doc.build(story)
    buf.seek(0)
    return buf


def build_german_propers_pdf(advent_year: int, lectionary: str, sections: list) -> io.BytesIO:
    """Landscape year table of a German order: every placed day with its readings,
    Wochenspruch, Wochenlied and the sermon text of the year's Predigtreihe.

    `sections` is the structure from app._german_propers_sections()."""
    from liturgical_calendar.german import reihe_for
    buf = io.BytesIO()
    label = _GERMAN_PDF_LABELS[lectionary]
    reihe = reihe_for(advent_year)
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(letter),
        leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN, bottomMargin=MARGIN,
        title=f"{label} — Propers {advent_year}–{advent_year + 1}",
    )
    story = [
        Paragraph(f"{label} — {advent_year}–{advent_year + 1} Church Year", TITLE_STYLE),
        Paragraph(f"Readings, Wochenspruch, Wochenlied and sermon text for every day · "
                  f"Predigtreihe {reihe}", SUB_STYLE),
        Spacer(1, 4),
    ]
    headers = ["Date", "Day", "First Reading", "Psalm", "Epistle", "Gospel", "Wochenspruch",
               "Wochenlied", f"Sermon text (Predigtreihe {reihe})"]
    col_widths = [0.62 * inch, 1.55 * inch, 1.10 * inch, 0.95 * inch, 1.10 * inch, 1.10 * inch,
                  0.80 * inch, 1.70 * inch, 1.18 * inch]
    wue = lectionary == "wue"
    if wue:   # Württemberg: a W column; the other columns give up the room
        from liturgical_calendar.german import WUE_W_LABEL
        headers.append(WUE_W_LABEL)
        col_widths = [0.58 * inch, 1.40 * inch, 1.00 * inch, 0.85 * inch, 1.00 * inch, 1.00 * inch,
                      0.75 * inch, 1.55 * inch, 1.00 * inch, 1.07 * inch]
    rows = [[Paragraph(h, HEAD_STYLE) for h in headers]]
    styles = []
    for sec in sections:
        r = len(rows)
        rows.append([_cell(f"<b>{_x(sec['season'] or '').upper()}</b>")] + [""] * (len(headers) - 1))
        styles += [("SPAN", (0, r), (-1, r)), ("BACKGROUND", (0, r), (-1, r), colors.HexColor("#EFEEE9"))]
        for ev in sec["events"]:
            rp = ev.get("readings_parsed") or []
            name = _x(ev["name"])
            form = ev.get("form")
            if form == "alternative":
                name = f"<i>or:</i> {name}"
            elif form == "service":
                name = f"<i>also:</i> {name}"
            elif form == "lesser":
                name = f"<i>{name}</i>"
            notes = [f"<i>SELK {_GERMAN_RULING_LABELS.get(x['reading'], x['reading'])}: "
                     f"{_x(x['text'])}</i>" for x in ev.get("selk_rulings") or [] if x["replacement"]]
            if notes:
                name += "<br/>" + "<br/>".join(notes)
            rows.append([
                _cell(ev["date"].strftime("%a %b %-d") if ev.get("date") else _x(ev.get("date_str"))),
                _cell(name, bold=form == "main"),
                _cell(_x(_ref_text(rp, "First Reading"))),
                _cell(_x(_ref_text(rp, "Psalm"))),
                _cell(_x(_ref_text(rp, "Epistle"))),
                _cell(_x(_ref_text(rp, "Gospel"))),
                _cell(_x(ev.get("wochenspruch"))),
                _cell("<br/>".join(_x(h) for h in ev.get("wochenlied") or [])),
                _cell(_x(ev.get("predigttext"))),
            ] + ([_cell(_x(ev.get("wue_reihe")))] if wue else []))
            color = ev.get("color") or ""
            bg = COLOR_OVERRIDES.get(color, SEASON_COLORS["Christmas"])[0]
            styles.append(("LINEBEFORE", (0, len(rows) - 1), (0, len(rows) - 1), 3, bg))
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CCCCCC")),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ] + styles))
    story.append(table)
    story.append(Paragraph(
        "Ordnung gottesdienstlicher Texte und Lieder (EKD/VELKD/UEK, 2018)"
        + (" with the exceptions of SELK synod paper 203 (2018); Wochenlied omitted (SELK hymnal "
           "numbers differ)" if lectionary == "selk" else "")
        + "; references via kirchenjahr-evangelisch.de"
        + (f"; {_wue_source()} (W text, theme titles, colours, hymns)" if wue else "")
        + ". References and hymn numbers only.",
        _style("Normal", fontSize=7, textColor=colors.HexColor("#888888"), spaceBefore=8)))
    doc.build(story)
    buf.seek(0)
    return buf


# ---------------------------------------------------------------------------
# Single-day "Propers for the Day" sheet — bulletin-friendly one-pager
# ---------------------------------------------------------------------------

def _reihe(advent_year: int) -> str:
    from liturgical_calendar.german import reihe_for
    return reihe_for(advent_year)


_GERMAN_PDF_LABELS = {"ogtl": "German Order (OGTL, EKD 2018)", "selk": "German Order — SELK",
                      "wue": "German Order — Württemberg"}


def _wue_source() -> str:
    from liturgical_calendar.german import WUE_SOURCE
    return WUE_SOURCE
_GERMAN_RULING_LABELS = {"ot": "First Reading", "ep": "Epistle", "go": "Gospel"}


def _x(text) -> str:
    """Escape German data for ReportLab's paragraph markup."""
    from xml.sax.saxutils import escape
    return escape(str(text or ""))


def _german_readings_parsed(readings) -> list:
    from liturgical_calendar.german import parse_german_readings
    return parse_german_readings(readings)


def _german_blocks(result: dict) -> list:
    """The German parts of a day sheet as (heading, kind, payload) blocks, rendered by both
    sheet styles: kind "pairs" = [(label, value)], "lines" = [markup]. Interface wording
    (headings, labels) is English; names, references, hymn titles, Wochenspruch and
    Predigtreihe are German data."""
    blocks = []
    pairs = []
    if result.get("wochenspruch"):
        pairs.append(("Wochenspruch", _x(result["wochenspruch"])))
    if result.get("hallelujavers"):
        pairs.append(("Hallelujavers", _x(result["hallelujavers"])))
    if result.get("predigttext"):
        pairs.append((f"Sermon text (Predigtreihe {_x(result.get('reihe'))})", _x(result["predigttext"])))
    if result.get("wue_reihe"):
        from liturgical_calendar.german import WUE_W_LABEL
        pairs.append((WUE_W_LABEL, _x(result["wue_reihe"])))
    lines = []
    if result.get("wochenlied"):
        lines.append("<b>Wochenlied:</b> " + " <i>or</i> ".join(_x(h) for h in result["wochenlied"]))
    if result.get("wue_wochenpsalm"):
        lines.append("<b>Wochenpsalm:</b> " + " <i>or</i> ".join(_x(h) for h in result["wue_wochenpsalm"]))
    if result.get("predigtreihen"):
        lines.append("<b>Predigtreihen:</b> " + " &nbsp;·&nbsp; ".join(
            (f"<b>{_x(r)}: {_x(ref)}</b>" if r == result.get("reihe") else f"{_x(r)}: {_x(ref)}")
            for r, ref in result["predigtreihen"].items()))
    if pairs or lines:
        blocks.append(("Proper of the Week", "pairs+lines", (pairs, lines)))

    selk = []
    if result.get("selk_note"):
        selk.append(f"<b>SELK:</b> {_x(result['selk_note']['text'])}")
    for r in result.get("selk_rulings") or []:
        lbl = _GERMAN_RULING_LABELS.get(r["reading"], r["reading"])
        txt = (f"{_x(r['text'])} in place of {_x(r['ogtl'])}" if r["replacement"] else _x(r["text"]))
        selk.append(f"<b>SELK {lbl}:</b> {txt}")
    if selk:
        blocks.append(("SELK Rulings", "lines", selk))
    if result.get("wue_notes") and not result.get("is_weekday"):
        blocks.append(("Württemberg Rubrics", "lines", [_x(n) for n in result["wue_notes"]]))

    def reading_pairs(readings):
        return [(r["label"], " <i>or</i> ".join(_x(x) for x in [r["ref"]] + list(r.get("alts") or [])))
                for r in _german_readings_parsed(readings)]

    for alt in result.get("alternatives") or []:
        extra = []
        if alt.get("wochenlied"):
            extra.append("<b>Wochenlied:</b> " + " <i>or</i> ".join(_x(h) for h in alt["wochenlied"]))
        if alt.get("selk_note"):
            extra.append(f"<b>SELK:</b> {_x(alt['selk_note']['text'])}")
        blocks.append((f"Also Appointed: {_x(alt['name'])}", "pairs+lines",
                       (reading_pairs(alt.get("readings")), extra)))
    for svc in result.get("other_services") or []:
        svc_pairs = [(r["label"], " <i>or</i> ".join(_x(x) for x in [r["ref"]] + list(r.get("alts") or [])))
                     for r in svc.get("readings_parsed") or []]
        if svc.get("wue_reihe"):
            from liturgical_calendar.german import WUE_W_LABEL
            svc_pairs.append((WUE_W_LABEL, _x(svc["wue_reihe"])))
        title = f" — {_x(svc['title'])}" if svc.get("title") else ""
        blocks.append((f"Also Appointed: {_x(svc['name'])}{title}", "pairs+lines", (svc_pairs, [])))
    mf = result.get("minor_feast")
    if mf:
        names = ", ".join(_x(n) for n in [mf.get("name")] + list(mf.get("also") or []))
        blocks.append((f"Also Today: {names}", "pairs+lines",
                       ([(r["label"], " <i>or</i> ".join(_x(x) for x in [r["ref"]] + list(r.get("alts") or [])))
                         for r in mf.get("readings_parsed") or []], [])))
    if result.get("single_source"):
        blocks.append((None, "lines", ["<i>Single source: SELK synod paper 203 only (not cross-checked).</i>"]))
    return blocks


def _german_series_label(result: dict, lectionary: str) -> str:
    return f"{_GERMAN_PDF_LABELS[lectionary]} · Predigtreihe {result.get('series', '')}".strip()


def _day_citation(result: dict, lectionary: str) -> str:
    """Source/copyright line for a single-day sheet, accurate to what's on the page.

    The one-year (historic) series draws its introit, collect, and gradual from the
    public-domain CSB 1917; the three-year series carries none of those — only
    LSB readings, hymn-of-the-day numbers, and the LSB Daily Lectionary, all facts.
    Citing the 1917 texts on a three-year sheet would describe content that isn't there.
    """
    if result.get("propers_source"):
        # Lenten ferial day: introit/collect are the historic Western texts,
        # not CSB 1917 — cite the actual source.
        return (f"Introit and collect: {result['propers_source']}, public domain "
                "(historic Western propers; not from Lutheran service books). "
                "Readings per The Lutheran Missal, “Lenten Lections” (2020).")
    if lectionary in _GERMAN_PDF_LABELS:
        return ("Readings per the Ordnung gottesdienstlicher Texte und Lieder (EKD/VELKD/UEK, 2018)"
                + (" with the exceptions of SELK synod paper 203 (2018)" if lectionary == "selk" else "")
                + "; references via kirchenjahr-evangelisch.de"
                + (f"; {_wue_source()} (W text, theme titles, colours, hymns)" if lectionary == "wue" else "")
                + ". References and hymn numbers only.")
    has_csb = lectionary == "one_year" and (
        result.get("introit") or result.get("collect") or result.get("gradual"))
    if has_csb:
        return ("Introit, collect, and gradual from the Common Service Book of the Lutheran "
                "Church (1917), public domain. Readings per the LSB Propers of the Day "
                "(CPH, 2007). For LSB collect and introit texts, see the LSB Altar Book.")
    return ("Readings, Hymn of the Day, and Daily Lectionary per the Lutheran Service Book "
            "(CPH, 2006) and the LSB Propers of the Day (CPH, 2007). Reading references and "
            "hymn numbers only; the texts themselves are not reproduced.")


def build_day_pdf(result: dict, lectionary: str, violet_advent: bool = True) -> io.BytesIO:
    """One-page PDF of the propers for a single date.

    `result` is the dict from app._lookup_result(): name, date_str, season,
    color_class, readings_parsed, collect, introit, gradual, hymn_of_the_day,
    daily, minor_feast, church_year, series.
    """
    from reportlab.platypus import KeepTogether, HRFlowable

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter,
        leftMargin=0.8 * inch, rightMargin=0.8 * inch,
        topMargin=0.6 * inch, bottomMargin=0.6 * inch,
        title=f"Propers — {result.get('name', '')}",
    )
    styles = getSampleStyleSheet()
    hexcol = _season_hex(result.get("color_class", ""),
                         violet_advent=(violet_advent and lectionary == "one_year"))

    title_style = ParagraphStyle("DayTitle", parent=styles["Title"], fontSize=18,
                                 textColor=colors.HexColor(hexcol), spaceAfter=2)
    sub_style = ParagraphStyle("DaySub", parent=styles["Normal"], fontSize=10,
                               textColor=colors.HexColor("#555555"), spaceAfter=10)
    h_style = ParagraphStyle("DayH", parent=styles["Heading2"], fontSize=11,
                             textColor=colors.HexColor(hexcol), spaceBefore=12, spaceAfter=3)
    body = ParagraphStyle("DayBody", parent=styles["Normal"], fontSize=9.5, leading=13)
    italic = ParagraphStyle("DayItalic", parent=body, fontName="Helvetica-Oblique",
                            leftIndent=8)
    source_style = ParagraphStyle("DaySource", parent=styles["Normal"], fontSize=7.5,
                                  textColor=colors.HexColor("#888888"), spaceBefore=18)

    german = lectionary in _GERMAN_PDF_LABELS
    if lectionary == "one_year":
        series_label = "One-Year (Historic) Series"
    elif german:
        series_label = _german_series_label(result, lectionary)
    else:
        series_label = f"Three-Year Series {result.get('series', '')}".strip()

    story = [
        Paragraph(result.get("name", ""), title_style),
    ] + ([Paragraph(f"<i>{_x(result['title'])}</i>", sub_style)] if result.get("title") else []) + [
        Paragraph(f"{result.get('date_str', '')} &nbsp;·&nbsp; {result.get('season', '')} "
                  f"&nbsp;·&nbsp; {result.get('church_year', '')} Church Year "
                  f"&nbsp;·&nbsp; {series_label}", sub_style),
        HRFlowable(width="100%", thickness=2, color=colors.HexColor(hexcol),
                   spaceBefore=0, spaceAfter=2),
    ]

    rp = result.get("readings_parsed")
    if rp:
        story.append(Paragraph("Appointed Readings", h_style))
        for r in rp:
            refs = " <i>or</i> ".join([r["ref"]] + list(r.get("alts") or []))
            story.append(Paragraph(f"<b>{r['label']}:</b> {refs}", body))

    intro = result.get("introit")
    if intro and (intro.get("name") or intro.get("text")):
        story.append(Paragraph("Introit", h_style))
        story.append(Paragraph(f"<i>{intro.get('name','')}</i> — {intro.get('ref','')}", body))
        if intro.get("text"):
            story.append(Paragraph(intro["text"], italic))
    if result.get("collect"):
        story.append(Paragraph("Collect of the Day", h_style))
        story.append(Paragraph(result["collect"], italic))
    if result.get("gradual"):
        story.append(Paragraph("Gradual", h_style))
        story.append(Paragraph(result["gradual"], italic))

    if german:
        # The German sheet: no LSB Hymn of the Day, daily lectionary or commemorations.
        for heading, kind, payload in _german_blocks(result):
            if heading:
                story.append(Paragraph(heading, h_style))
            pairs, lines = payload if kind == "pairs+lines" else ([], payload)
            for lbl, val in pairs:
                story.append(Paragraph(f"<b>{lbl}:</b> {val}", body))
            for ln in lines:
                story.append(Paragraph(ln, body))
        story.append(Paragraph(_day_citation(result, lectionary), source_style))
        doc.build(story)
        buf.seek(0)
        return buf

    hod = result.get("hymn_of_the_day")
    if hod:
        story.append(Paragraph("Hymn of the Day", h_style))
        story.append(Paragraph(" <i>or</i> ".join(hod), body))

    daily = result.get("daily")
    if daily:
        story.append(Paragraph("Daily Lectionary", h_style))
        story.append(Paragraph(" &nbsp;·&nbsp; ".join(
            f"<b>{d['label']}:</b> {d['ref']}" for d in daily), body))

    mf = result.get("minor_feast")
    if mf:
        story.append(Paragraph(f"Also Commemorated: {mf.get('name','')}", h_style))
        if mf.get("collect"):
            story.append(Paragraph(mf["collect"], italic))

    story.append(Paragraph(_day_citation(result, lectionary), source_style))

    doc.build(story)
    buf.seek(0)
    return buf


# ---------------------------------------------------------------------------
# Card-style "Propers for the Day" sheet — mirrors the web lookup card
# ---------------------------------------------------------------------------

def build_day_card_pdf(result: dict, lectionary: str, violet_advent: bool = True) -> io.BytesIO:
    """Single-day propers as a styled card matching the web /lookup view:
    a season-colored header band over a white card with sectioned content.

    Same `result` dict as build_day_pdf; this is the alternate visual style
    offered via ?style=card. Content is identical — only the presentation differs.
    """
    from reportlab.platypus import HRFlowable

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter,
        leftMargin=0.6 * inch, rightMargin=0.6 * inch,
        topMargin=0.6 * inch, bottomMargin=0.6 * inch,
        title=f"Propers — {result.get('name', '')}",
    )

    hexcol = _season_hex(result.get("color_class", ""),
                         violet_advent=(violet_advent and lectionary == "one_year"))
    header_bg = colors.HexColor(hexcol)

    CARD_PAD = 20
    inner_w  = doc.width - 2 * CARD_PAD

    white   = colors.white
    soft_w  = colors.Color(1, 1, 1, alpha=0.92)
    c_label = colors.HexColor("#6B7280")
    c_value = colors.HexColor("#1F3A5F")
    c_text  = colors.HexColor("#222222")
    c_muted = colors.HexColor("#8A8A8A")

    s_date  = ParagraphStyle("cDate",  fontSize=10,  textColor=soft_w, fontName="Helvetica",
                             spaceAfter=4)
    s_title = ParagraphStyle("cTitle", fontSize=23,  leading=26, textColor=white,
                             fontName="Helvetica-Bold", spaceAfter=7)
    s_meta  = ParagraphStyle("cMeta",  fontSize=9.5, textColor=soft_w, fontName="Helvetica",
                             leading=12)
    s_sec   = ParagraphStyle("cSec",   fontSize=9,   textColor=c_label,
                             fontName="Helvetica-Bold", spaceAfter=6, leading=11)
    s_collbl= ParagraphStyle("cColL",  fontSize=7.5, textColor=c_label,
                             fontName="Helvetica-Bold", spaceAfter=3, leading=10)
    s_val   = ParagraphStyle("cVal",   fontSize=11,  textColor=c_value, fontName="Helvetica",
                             leading=14)
    s_body  = ParagraphStyle("cBody",  fontSize=11,  textColor=c_text, leading=15,
                             fontName="Helvetica")
    s_it    = ParagraphStyle("cIt",    parent=s_body, fontName="Helvetica-Oblique", leftIndent=6)
    s_cap   = ParagraphStyle("cCap",   fontSize=8.5, textColor=c_muted, fontName="Helvetica",
                             spaceBefore=5)
    s_src   = ParagraphStyle("cSrc",   fontSize=7.5, textColor=c_muted, fontName="Helvetica",
                             leading=10, spaceBefore=4)
    s_fl    = ParagraphStyle("cFL",    fontSize=11,  textColor=colors.HexColor("#333333"),
                             fontName="Courier")

    # ---- Header band content ----
    german = lectionary in _GERMAN_PDF_LABELS
    if lectionary == "one_year":
        series_bit = "One-Year (Historic)"
    elif german:
        series_bit = _german_series_label(result, lectionary)
    else:
        series_bit = f"Series {result.get('series', '')}".strip()
    # Honor the violet-Advent preference in the displayed color name, matching the
    # header band and the web UI (which both render historic Advent as violet, not blue).
    color_name = result.get("color", "")
    if violet_advent and lectionary == "one_year" and color_name == "Blue":
        color_name = "Violet"
    meta_bits = [b for b in (
        result.get("season", ""), series_bit,
        f"{result.get('church_year', '')} Church Year",
        color_name,
    ) if b]
    header = [
        Paragraph(result.get("date_str", ""), s_date),
        Paragraph(result.get("name", ""), s_title),
    ] + ([Paragraph(f"<i>{_x(result['title'])}</i>", s_date)] if result.get("title") else []) + [
        Paragraph("&nbsp;&nbsp;&nbsp;&bull;&nbsp;&nbsp;&nbsp;".join(meta_bits), s_meta),
    ]

    # ---- Body sections (one table row each, so the card paginates cleanly) ----
    sections = []  # list of (title, [flowables])

    def section(title, flows):
        sections.append((title, flows))

    def grid(pairs, ncols):
        """Table of (label, value) cells laid out in rows of `ncols`."""
        cells = [[Paragraph(lbl.upper(), s_collbl), Paragraph(val, s_val)] for lbl, val in pairs]
        rows = []
        for i in range(0, len(cells), ncols):
            chunk = cells[i:i + ncols]
            chunk += [""] * (ncols - len(chunk))
            rows.append(chunk)
        t = Table(rows, colWidths=[inner_w / ncols] * ncols)
        t.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))
        return [t]

    rp = result.get("readings_parsed")
    if rp:
        pairs = [(r["label"], " <i>or</i> ".join([r["ref"]] + list(r.get("alts") or [])))
                 for r in rp]
        # German references are long ("Jes 65,17–19(20–22)23–25"): two columns.
        section("Appointed Readings", grid(pairs, 2 if german else 4))

    intro = result.get("introit")
    if intro and (intro.get("name") or intro.get("text")):
        flows = [Paragraph(f"<i>{intro.get('name','')}</i> &mdash; {intro.get('ref','')}", s_body)]
        if intro.get("text"):
            flows.append(Paragraph(intro["text"], s_it))
        section("Introit", flows)
    if result.get("collect"):
        section("Collect of the Day", [Paragraph(result["collect"], s_it)])
    if result.get("gradual"):
        section("Gradual", [Paragraph(result["gradual"], s_it)])

    hod = result.get("hymn_of_the_day")
    if german:
        # The German sheet: no LSB Hymn of the Day, daily lectionary or commemorations.
        s_line = ParagraphStyle("cLine", parent=s_body, fontSize=9.5, leading=13, spaceAfter=3)
        for heading, kind, payload in _german_blocks(result):
            pairs, lines = payload if kind == "pairs+lines" else ([], payload)
            flows = (grid(pairs, 3 if heading == "Proper of the Week" else 2) if pairs else []) \
                + [Paragraph(ln, s_line) for ln in lines]
            if heading and heading.startswith("Also "):
                # Card headings are set in capitals; the day's name (German data) is not.
                heading, _, day_name = heading.partition(": ")
                flows = [Paragraph(f"<b>{day_name}</b>", s_line)] + flows
            if heading:
                section(heading, flows)
            else:
                sections.append((None, flows))
        hod = daily = mf = None
    else:
        daily = result.get("daily")
        mf = result.get("minor_feast")
    if hod:
        section("Hymn of the Day", [Paragraph("  <i>or</i>  ".join(hod), s_body)])

    if daily:
        pairs = [(d["label"], d["ref"]) for d in daily]
        section("Daily Lectionary", grid(pairs, 2) + [
            Paragraph("LSB Daily Lectionary — two readings for personal or family devotion.", s_cap)])

    if mf:
        flows = [Paragraph(mf["collect"], s_it)] if mf.get("collect") else \
                [Paragraph("Commemorated this day.", s_body)]
        section(f"Also Commemorated: {mf.get('name','')}", flows)

    if result.get("file_label"):
        fl_box = Table([[Paragraph(result["file_label"], s_fl)]], colWidths=[inner_w])
        fl_box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EFEEE9")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#E0DED7")),
            ("ROUNDEDCORNERS", [6, 6, 6, 6]),
            ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ]))
        section("File Label", [
            fl_box,
            Paragraph("Use this as a filename prefix for recordings, videos, or documents "
                      "from this day.", s_cap),
        ])

    # Citation rides along as the final (untitled) row.
    sections.append((None, [Paragraph(_day_citation(result, lectionary), s_src)]))

    # ---- Assemble: colored header row over one white row per section ----
    rows = [[header]]
    for title, flows in sections:
        cell = ([Paragraph(title.upper(), s_sec)] + flows) if title else flows
        rows.append([cell])

    style = [
        ("BACKGROUND", (0, 0), (0, 0), header_bg),
        ("BACKGROUND", (0, 1), (0, -1), white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (0, 0), 22), ("RIGHTPADDING", (0, 0), (0, 0), 22),
        ("TOPPADDING", (0, 0), (0, 0), 20), ("BOTTOMPADDING", (0, 0), (0, 0), 20),
        ("LEFTPADDING", (0, 1), (0, -1), CARD_PAD), ("RIGHTPADDING", (0, 1), (0, -1), CARD_PAD),
        ("TOPPADDING", (0, 1), (0, -1), 13), ("BOTTOMPADDING", (0, 1), (0, -1), 13),
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#E0E0E0")),
        ("ROUNDEDCORNERS", [13, 13, 13, 13]),
    ]
    # Thin divider above each section row after the first (skip the header row at 0).
    for r in range(2, len(rows)):
        style.append(("LINEABOVE", (0, r), (0, r), 0.6, colors.HexColor("#E6E6E6")))

    card = Table(rows, colWidths=[doc.width], splitByRow=1)
    card.setStyle(TableStyle(style))

    doc.build([card])
    buf.seek(0)
    return buf
