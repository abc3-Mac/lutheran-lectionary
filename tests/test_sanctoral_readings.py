"""Readings of the saints' days and fixed feasts, read against LSB Propers of the Day (17 December 2026).

Fourteen of them had other readings before. Both series share one set."""

import re

import pytest

from liturgical_calendar.data.one_year import ONE_YEAR_SLOTS
from liturgical_calendar.data.sanctoral import SANCTORAL_SLOTS

LSB = {
    "st_andrew": (
        "Ezekiel 3:16-21",
        "Psalm 139:1-12",
        "Romans 10:8b-18",
        "John 1:35-42a",
    ),
    "st_thomas": (
        "Judges 6:36-40",
        "Psalm 136:1-4",
        "Ephesians 4:7, 11-16",
        "John 20:24-29",
    ),
    "holy_innocents": (
        "Jeremiah 31:15-17",
        "Psalm 54",
        "Revelation 14:1-5",
        "Matthew 2:13-18",
    ),
    "confession_of_st_peter": (
        "Acts 4:8-13",
        "Psalm 118:19-29",
        "2 Peter 1:1-15",
        "Mark 8:27-35(36-9:1)",
    ),
    "conversion_of_st_paul": (
        "Acts 9:1-22",
        "Psalm 67",
        "Galatians 1:11-24",
        "Matthew 19:27-30",
    ),
    "presentation_of_lord": (
        "1 Samuel 1:21-28",
        "Psalm 84",
        "Hebrews 2:14-18",
        "Luke 2:22-32 (33-40)",
    ),
    "st_matthias": (
        "Isaiah 66:1-2",
        "Psalm 134",
        "Acts 1:15-26",
        "Matthew 11:25-30",
    ),
    "annunciation": (
        "Isaiah 7:10-14",
        "Psalm 45:7-17",
        "Hebrews 10:4-10",
        "Luke 1:26-38",
    ),
    "st_mark": (
        "Isaiah 52:7-10",
        "Psalm 146",
        "2 Timothy 4:5-18",
        "Mark 16:14-20",
    ),
    "philip_and_james": (
        "Isaiah 30:18-21",
        "Psalm 36:5-12",
        "Ephesians 2:19-22",
        "John 14:1-14",
    ),
    "st_barnabas": (
        "Isaiah 42:5-12",
        "Psalm 112",
        "Acts 11:19-30; 13:1-3",
        "Mark 6:7-13",
    ),
    "nativity_of_john_baptist": (
        "Isaiah 40:1-5",
        "Psalm 85:(1-6) 7-13",
        "Acts 13:13-26",
        "Luke 1:57-80",
    ),
    "st_peter_st_paul": (
        "Acts 15:1-12 (13-21)",
        "Psalm 46",
        "Galatians 2:1-10",
        "Matthew 16:13-19",
    ),
    "st_mary_magdalene": (
        "Proverbs 31:10-31",
        "Psalm 73:23-28",
        "Acts 13:26-31",
        "John 20:1-2, 10-18",
    ),
    "st_james": (
        "Acts 11:27-12:5",
        "Psalm 56",
        "Romans 8:28-39",
        "Mark 10:35-45",
    ),
    "st_bartholomew": (
        "Proverbs 3:1-8",
        "Psalm 121",
        "2 Corinthians 4:7-10",
        "Luke 22:24-30 | John 1:43-51",
    ),
    "st_matthew": (
        "Ezekiel 2:8-3:11",
        "Psalm 119:33-40",
        "Ephesians 4:7-16",
        "Matthew 9:9-13",
    ),
    "st_michael": (
        "Daniel 10:10-14;12:1-3",
        "Psalm 91",
        "Revelation 12:7-12",
        "Matthew 18:1-11 | Luke 10:17-20",
    ),
    "st_luke": (
        "Isaiah 35:5-8",
        "Psalm 147:1-11",
        "2 Timothy 4:5-18",
        "Luke 10:1-9",
    ),
    "simon_and_jude": (
        "Jeremiah 26:1-16",
        "Psalm 43",
        "1 Peter 1:3-9",
        "John 15:(12-16) 17-21",
    ),
    "all_saints": (
        "Revelation 7:(2-8)9-17",
        "Psalm 149",
        "1 John 3:1-3",
        "Matthew 5:1-12",
    ),
    "st_stephen": (
        "2 Chronicles 24:17-22",
        "Psalm 119:137-144",
        "Acts 6:8-7:2a, 51-60",
        "Matthew 23:34-39",
    ),
    "st_john_apostle": (
        "Revelation 1:1-6",
        "Psalm 11",
        "1 John 1:1-2:2",
        "John 21:20-25",
    ),
    "st_timothy": (
        "Acts 16:1-5",
        "Psalm 71:15-24",
        "1 Timothy 6:11-16",
        "Matthew 24:42-47",
    ),
    "st_titus": (
        "Acts 20:28-35",
        "Psalm 71:1-14",
        "Titus 1:1-9",
        "Luke 10:1-9",
    ),
    "st_joseph": (
        "2 Samuel 7:4-16",
        "Psalm 127",
        "Romans 4:13-18",
        "Matthew 2:13-15, 19-23",
    ),
    "visitation": (
        "Isaiah 11:1-5",
        "Psalm 138",
        "Romans 12:9-16",
        "Luke 1:39-45 (46-56)",
    ),
    "mary_mother_lord": (
        "Isaiah 61:7-11",
        "Psalm 45:10-17",
        "Galatians 4:4-7",
        "Luke 1:(39-45) 46-55",
    ),
    "martyrdom_john_baptist": (
        "Revelation 6:9-11",
        "Psalm 71:1-8",
        "Romans 6:1-5",
        "Mark 6:14-29",
    ),
    "holy_cross": (
        "Numbers 21:4-9",
        "Psalm 40:1-11",
        "1 Corinthians 1:18-25",
        "John 12:20-33",
    ),
    "st_james_jerusalem": (
        "Acts 15:12-22a",
        "Psalm 133",
        "James 1:1-12",
        "Matthew 13:54-58",
    ),
}


def plain(ref):
    """Without the antiphon, and without differences of spacing or dash."""
    return re.sub(r"\(antiphon.*|\s+", "", ref).replace("–", "-")


def test_every_feast_is_listed():
    assert set(LSB) == set(SANCTORAL_SLOTS)


@pytest.mark.parametrize("slot", LSB)
def test_readings(slot):
    want = [plain(r) for r in LSB[slot]]
    assert [plain(SANCTORAL_SLOTS[slot]["readings"][c]) for c in ("ot", "ps", "ep", "go")] == want
    if slot in ONE_YEAR_SLOTS:
        assert [plain(ONE_YEAR_SLOTS[slot]["readings"][c]) for c in ("ot", "ps", "ep", "go")] == want
