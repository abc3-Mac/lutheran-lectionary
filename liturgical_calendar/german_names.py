"""Short forms of the German day names, for places with little room (the wheels, tables, widgets).

The full names come from the sources (kirchenjahr-evangelisch.de; SELK synod paper 203). The short
forms follow the abbreviations German church calendars use, and paper 203 itself prints most of them:
"1. So. n. Trinitatis", "Letzter So. n. Epiphanias", "2. So. n. d. Christfest", "5. So. v. d.
Passionszeit", and the bare Latin or common name where a day has one (Invokavit, Estomihi,
Gründonnerstag, Pfingstsonntag, Johannis, Michaelis).  Rules only -- no per-day table.
"""
import re

_RULES = [
    # the Israelsonntag keeps its theme, loses the number
    (r"^10\. Sonntag nach Trinitatis: Israelsonntag „(?:Gedenktag der )?(.+)“$", r"Israelsonntag: \1"),
    # "N. Sonntag der Passionszeit – Invokavit" -> "Invokavit": the common name after the dash
    (r"^.+ – (.+)$", r"\1"),
    # "Tag der … (Lichtmess)" -> "Lichtmess"; but "Martinstag (Bischof …)" -> "Martinstag"
    (r"^(?:Tag|Gedenktag) .+ \((.+)\)$", r"\1"),
    (r"^(\S+) \(.+\)$", r"\1"),
    # Sundays
    (r"^(\d+)\. Sonntag im Advent$", r"\1. Advent"),
    (r"Sonntag nach dem ", "So. n. d. "),
    (r"Sonntag nach ", "So. n. "),
    (r"Sonntag vor der ", "So. v. d. "),
    (r"Sonntag des Kirchenjahres", "So. d. Kirchenjahres"),
    # days of remembrance
    (r"^Tag des Gedenkens an die ", ""),
    (r"^Gedenktag des Augsburger Bekenntnisses$", "Augsburger Bekenntnis"),
    # saints' days: drop "Tag …", nominative for the title
    (r"^Tag des Apostels und Evangelisten ", "Apostel und Evangelist "),
    (r"^Tag des Apostels ", "Apostel "),
    (r"^Tag der Apostel ", "Apostel "),
    (r"^Tag des Evangelisten ", "Evangelist "),
    (r"^Tag des Erzmärtyrers ", "Erzmärtyrer "),
    (r"^Tag der unschuldigen Kinder$", "Unschuldige Kinder"),
    (r"^Tag der (?=[A-ZÄÖÜ])", ""),          # not before an adjective ("Tag der deutschen Einheit")
    (r" des Jüngeren$", " d. J."),
    (r" des Älteren$", " d. Ä."),
]


def short_name(name: str) -> str:
    """The short form of a German day name; names that are already short come back unchanged."""
    out = name
    for pat, rep in _RULES:
        out = re.sub(pat, rep, out)
    return out
