"""German Bible references (Loccum notation) -> English references.

The German lectionary data keeps its references exactly as the sources print them
("Jes 63,15–64,3", "Jak 5,7–8(9–11)", "1. Tim 6,15b.16a.c"). The scripture popup and the
BibleGateway links need English book names and English punctuation, so this module maps

    book abbreviation  ->  English book name      (1. Mose -> Genesis, Offb -> Revelation, ...)
    ","  chapter,verse ->  ":"
    "."  verse list    ->  ", "
    "–"  range         ->  "-"

`to_english(ref)` returns None when the text is not a Bible reference (an instruction such
as "zusätzlich: Lk 2,1-20"); `alternatives(cell)` splits "A oder B" into its references.
"""

import re

# German abbreviation (without the ordinal) -> English name. Ordinal books are keyed "N. Abbr".
BOOKS = {
    "1. Mose": "Genesis", "2. Mose": "Exodus", "3. Mose": "Leviticus", "4. Mose": "Numbers",
    "5. Mose": "Deuteronomy", "Ex": "Exodus",
    "Jos": "Joshua", "Ri": "Judges", "Rut": "Ruth",
    "1. Sam": "1 Samuel", "2. Sam": "2 Samuel", "1. Kön": "1 Kings", "2. Kön": "2 Kings",
    "1. Chr": "1 Chronicles", "2. Chr": "2 Chronicles", "Esr": "Ezra", "Neh": "Nehemiah",
    "Est": "Esther", "Hiob": "Job", "Ps": "Psalm", "Psalm": "Psalm", "Spr": "Proverbs",
    "Pred": "Ecclesiastes", "Koh": "Ecclesiastes", "Hld": "Song of Songs",
    "Jes": "Isaiah", "Jer": "Jeremiah", "Klgl": "Lamentations", "Hes": "Ezekiel", "Ez": "Ezekiel",
    "Dan": "Daniel", "Daniel": "Daniel", "Hos": "Hosea", "Joel": "Joel", "Am": "Amos",
    "Amos": "Amos", "Obd": "Obadiah", "Jona": "Jonah", "Mi": "Micah", "Micha": "Micah",
    "Nah": "Nahum", "Hab": "Habakkuk", "Zef": "Zephaniah", "Hag": "Haggai", "Sach": "Zechariah",
    "Mal": "Malachi",
    "Mt": "Matthew", "Mk": "Mark", "Lk": "Luke", "Joh": "John", "Apg": "Acts", "Röm": "Romans",
    "1. Kor": "1 Corinthians", "2. Kor": "2 Corinthians", "Gal": "Galatians", "Eph": "Ephesians",
    "Phil": "Philippians", "Kol": "Colossians", "1. Thess": "1 Thessalonians",
    "2. Thess": "2 Thessalonians", "1. Tim": "1 Timothy", "2. Tim": "2 Timothy", "Tit": "Titus",
    "Phlm": "Philemon", "Hebr": "Hebrews", "Jak": "James", "1. Petr": "1 Peter",
    "2. Petr": "2 Peter", "1. Joh": "1 John", "2. Joh": "2 John", "3. Joh": "3 John",
    "Jud": "Jude", "Offb": "Revelation",
    "Sir": "Sirach", "Weish": "Wisdom", "Tob": "Tobit", "Bar": "Baruch",
    "1. Makk": "1 Maccabees", "2. Makk": "2 Maccabees",
    # written out in full (the site does so in a few places)
    "Jesaja": "Isaiah", "Jeremia": "Jeremiah", "Hesekiel": "Ezekiel", "Sacharja": "Zechariah",
    "Matthäus": "Matthew", "Markus": "Mark", "Lukas": "Luke", "Johannes": "John", "Römer": "Romans",
    "Galater": "Galatians", "Epheser": "Ephesians", "Philipper": "Philippians", "Kolosser": "Colossians",
    "Hebräer": "Hebrews", "Jakobus": "James", "Offenbarung": "Revelation", "Psalmen": "Psalm",
}

_BOOK_RE = re.compile(r"^\s*((?:[1-5]\.?\s?)?[A-ZÄÖÜ][a-zäöü]*)\.?\s*(?=[\d(])")
_SPEC_OK = re.compile(r"^[\d:,\-()\s abc]*\d[\d:,\-()\s abc]*\)?$")
_OR = re.compile(r"\s+oder:?\s+")


def _book(raw: str) -> str | None:
    key = re.sub(r"^([1-5])\.?\s?", r"\1. ", raw)
    return BOOKS.get(key)


def _spec(spec: str) -> str | None:
    """German chapter/verse part -> English, or None if it is not one."""
    s = spec.strip().replace("–", "-").replace("—", "-")
    s = re.sub(r"\s*\[\+\]\s*$", "", s)                   # editorial "[+]" marker
    s = re.sub(r"\s+", "", s)
    if "," not in s and re.match(r"^\d+\.\d", s):         # "33.18-23" printed for "33,18-23"
        s = s.replace(".", ",", 1)
    # a lone half-verse letter after a list point ("16a.c") belongs to the previous verse
    s = re.sub(r"(\d+)([a-c])\.([a-c])(?=$|[.;)\-])", r"\1\2.\1\3", s)
    # "11f" = verse 11 and the following one
    s = re.sub(r"(?<![\d,\-])(\d+)f(?=$|[.;)(\-])", lambda m: f"{m.group(1)}-{int(m.group(1)) + 1}", s)
    s = re.sub(r"([,.(])(\d+)f(?=$|[.;)(\-])", lambda m: f"{m.group(1)}{m.group(2)}-{int(m.group(2)) + 1}", s)
    s = re.sub(r"(\d+),(\(?\d)", r"\1:\2", s)             # chapter,verse
    s = s.replace(".", ", ")
    s = re.sub(r"(\d[a-c]?)\(", r"\1 (", s)
    s = re.sub(r"\)(\d)", r") \1", s)
    if not _SPEC_OK.match(s) or not re.match(r"^\(?\d", s):
        return None
    return s


def to_english(ref: str) -> str | None:
    """One German reference (possibly "Book c,v; c,v" or "Book c,v; Book c,v") -> English."""
    if not ref or not ref.strip():
        return None
    out, book = [], None
    for part in ref.split(";"):
        part = part.strip()
        m = _BOOK_RE.match(part)
        if m:
            book = _book(m.group(1))
            if book is None:
                return None
            spec = _spec(part[m.end():])
            if spec is None:
                return None
            out.append(f"{book} {spec}")
        else:
            if book is None or not part:
                return None
            spec = _spec(part)
            if spec is None:
                return None
            out.append(spec)
    return "; ".join(out)


def alternatives(cell: str) -> list[str]:
    """Split "A oder B" / "A oder: B" into its German parts."""
    return [p.strip() for p in _OR.split(cell.strip()) if p.strip()] if cell else []


def is_reference(cell: str) -> bool:
    """True when every "oder" alternative in the cell parses as a Bible reference."""
    parts = alternatives(cell)
    return bool(parts) and all(to_english(p) for p in parts)


# ----------------------------------------------------------------------------------------------
# Written-out German book names (as the Württemberg Amtsblatt prints them) -> the abbreviations
# above, so such references can be shown in the site's abbreviated form ("Hebräer 10,19-25" ->
# "Hebr 10,19–25"). An ordinal stays in front ("1. Korinther" -> "1. Kor"); "Mose" keeps its name.
FULL_BOOKS = {
    "Mose": "Mose", "Josua": "Jos", "Richter": "Ri", "Rut": "Rut", "Samuel": "Sam", "Könige": "Kön",
    "Chronik": "Chr", "Esra": "Esr", "Nehemia": "Neh", "Ester": "Est", "Hiob": "Hiob",
    "Psalm": "Ps", "Psalmen": "Ps", "Sprüche": "Spr", "Prediger Salomo": "Pred", "Prediger": "Pred",
    "Hoheslied": "Hld", "Jesaja": "Jes", "Jeremia": "Jer", "Klagelieder": "Klgl",
    "Hesekiel": "Hes", "Daniel": "Dan", "Hosea": "Hos", "Joel": "Joel", "Amos": "Am",
    "Obadja": "Obd", "Jona": "Jona", "Micha": "Mi", "Nahum": "Nah", "Habakuk": "Hab",
    "Zefanja": "Zef", "Haggai": "Hag", "Sacharja": "Sach", "Maleachi": "Mal",
    "Matthäus": "Mt", "Markus": "Mk", "Lukas": "Lk", "Johannes": "Joh",
    "Apostelgeschichte": "Apg", "Römer": "Röm", "Korinther": "Kor", "Galater": "Gal",
    "Epheser": "Eph", "Philipper": "Phil", "Kolosser": "Kol", "Thessalonicher": "Thess",
    "Timotheus": "Tim", "Titus": "Tit", "Philemon": "Phlm", "Hebräer": "Hebr",
    "Jakobus": "Jak", "Petrus": "Petr", "Judas": "Jud", "Offenbarung": "Offb",
    "Offenbarung an Johannes": "Offb", "Jesus Sirach": "Sir", "Weisheit": "Weish", "Tobias": "Tob", "Baruch": "Bar",
}
_FULL_RE = re.compile(r"^\s*(?:([1-5])\.\s*)?(" + "|".join(sorted(map(re.escape, FULL_BOOKS), key=len, reverse=True))
                      + r")\s+(?=[\d(])")


def site_form(ref: str) -> str | None:
    """A reference with written-out book names in the site's abbreviated notation:
    book abbreviated, ranges with "–", "+" (Württemberg's "and") as ".", no "." next to a bracket,
    no final full stop. Returns None when a part is not a reference to a known book.
    Notation only: verse numbers are never changed."""
    if not ref or not ref.strip():
        return None
    alts = alternatives(ref)
    if len(alts) > 1:
        forms = [site_form(a) for a in alts]
        return None if None in forms else " oder ".join(forms)
    out = []
    for part in ref.split(";"):
        part = part.strip()
        m = _FULL_RE.match(part)
        if m:
            num, name = m.group(1), m.group(2)
            abbr = FULL_BOOKS[name]
            book = f"{num}. {abbr}" if num else abbr
            spec = part[m.end():]
        elif out:
            book, spec = None, part
        else:
            return None
        if re.search(r"\d\s+\d", spec):            # "11,1 2": not a clean reference
            return None
        spec = re.sub(r"\s+", "", spec)
        spec = spec.replace("+", ".").replace(".(", "(").replace(".)", ")").rstrip(".")
        spec = re.sub(r"(?<=[\dabcf)])[-–](?=[\d(])", "–", spec)
        out.append(f"{book} {spec}" if book else spec)
    return "; ".join(out)
