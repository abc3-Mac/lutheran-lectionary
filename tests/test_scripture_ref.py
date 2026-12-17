"""Regression tests for the client-side scripture-popup reference handling.

Reported 2026-06-17: clicking the Gospel for the Fourth Sunday after Pentecost
("Matthew 10:5a, 21-33") showed only verse 5 — everything after the comma was
dropped. Two distinct defects in static/main.js were responsible:

  1. The ESV API splits a discontiguous reference into one passage string per
     contiguous range; main.js rendered only passages[0], losing "21-33".
  2. The half-verse suffix ("5a") 404s on bible-api.com (KJV/ASV path) and is
     silently dropped by the ESV API.

The fix added a `normalizeRef()` helper (strips half-verse letters) and renders
ALL returned passages. These tests pin both behaviours. The JS regex is mirrored
here and asserted byte-for-byte against the source, so the two cannot drift.
"""

import os
import re

MAIN_JS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "main.js"
)

# Must stay identical to the regex literal in static/main.js's normalizeRef().
NORMALIZE_PATTERN = r"(\d)[a-z]\b"


def normalize_ref(ref):
    """Python mirror of the JS normalizeRef() — strips half-verse suffixes."""
    return re.sub(NORMALIZE_PATTERN, r"\1", ref)


def read_main_js():
    with open(MAIN_JS, encoding="utf-8") as f:
        return f.read()


# --- normalizeRef behaviour ------------------------------------------------

def test_strips_half_verse_suffix_reported_case():
    # The exact reference from the bug report.
    assert normalize_ref("Matthew 10:5a, 21-33") == "Matthew 10:5, 21-33"


def test_strips_trailing_and_internal_half_verses():
    assert normalize_ref("Psalm 16:9b-11") == "Psalm 16:9-11"
    assert normalize_ref("Matthew 16:13-19a") == "Matthew 16:13-19"


def test_preserves_book_numbers_and_chapter_refs():
    # Leading book numbers ("1 John") and cross-chapter refs must be untouched.
    assert normalize_ref("1 John 5:1-5") == "1 John 5:1-5"
    assert normalize_ref("2 Timothy 4:6-8, 16-18") == "2 Timothy 4:6-8, 16-18"
    assert normalize_ref("Genesis 1:1-2:3") == "Genesis 1:1-2:3"


def test_leaves_plain_refs_unchanged():
    for ref in ("Jeremiah 20:7-13", "Romans 6:12-23", "Psalm 91:1-10 (11-16)"):
        assert normalize_ref(ref) == ref


# --- guard the source against silent regressions ---------------------------

def test_js_regex_matches_python_mirror():
    src = read_main_js()
    # The JS literal is /(\d)[a-z]\b/g — assert the same pattern is present so
    # this test and the shipped regex cannot drift apart.
    assert "(\\d)[a-z]\\b" in src


def test_js_renders_all_passages_not_just_first():
    src = read_main_js()
    # The original bug: bodyEl.textContent = passages[0].trim();
    assert "passages[0]" not in src, "ESV path regressed to rendering only the first passage"
    assert "passages.map(" in src, "ESV path should join all returned passages"


def test_js_normalizes_before_fetching():
    src = read_main_js()
    assert "function normalizeRef" in src
    # Both fetch paths must use the normalized ref, not the raw display ref.
    assert "normalizeRef(ref)" in src


# --- bibleApiParts: references bible-api.com refuses as "too many chapters" ---

def test_bible_api_parts():
    import json
    import shutil
    import subprocess
    import pytest
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    src = read_main_js()
    start = src.index("function bibleApiParts(")
    fn = src[start:src.index("\n}\n", start) + 3]
    want = {
        "Psalm 31-32": [{"query": "Psalm 31", "heading": "Psalm 31"}, {"query": "Psalm 32", "heading": "Psalm 32"}],
        "Jude 1-25": [{"query": "Jude 1:1-25"}],
        "Jude 20-25": [{"query": "Jude 1:20-25"}],
        "Philemon 1-21": [{"query": "Philemon 1:1-21"}],
        "Isaiah 52:13-54:10": [{"query": "Isaiah 52", "from": 13}, {"query": "Isaiah 53"}, {"query": "Isaiah 54", "to": 10}],
        "Acts 11:19-30; 13:1-3": [{"query": "Acts 11:19-30"}, {"query": "Acts 13:1-3"}],
        "1 Peter 4:12-19; 5:6-11": [{"query": "1 Peter 4:12-19"}, {"query": "1 Peter 5:6-11"}],
        "Isaiah 45:8; Psalm 19:1": [{"query": "Isaiah 45:8"}, {"query": "Psalm 19:1"}],
        "Psalm 25:6-7; Psalm 25:1-2": [{"query": "Psalm 25:6-7"}, {"query": "Psalm 25:1-2"}],
        "Genesis 16:1-9, 15-17:22": [{"query": "Genesis 16:1-9"}, {"query": "Genesis 16:15-17:22"}],
        "1 Kings 12:20-13:5, 33-34": [{"query": "1 Kings 12:20-13:5"}, {"query": "1 Kings 13:33-34"}],
        "Isaiah 49:22-26; 50:4-51:8, 12-16": [{"query": "Isaiah 49:22-26"}, {"query": "Isaiah 50:4-51:8"},
                                              {"query": "Isaiah 51:12-16"}],
        "Leviticus, 18:1-5 19:9-18": [{"query": "Leviticus 18:1-5"}, {"query": "Leviticus 19:9-18"}],
        # left as they are
        "Isaiah 30:27-31:9": [{"query": "Isaiah 30:27-31:9"}],
        "Psalm 77": [{"query": "Psalm 77"}],
        "Psalm 119:1-40": [{"query": "Psalm 119:1-40"}],
        "Matthew 10:5, 21-33": [{"query": "Matthew 10:5, 21-33"}],
        "1 John 1:1-2:14": [{"query": "1 John 1:1-2:14"}],
    }
    out = subprocess.run([node, "-e", fn + f"console.log(JSON.stringify({json.dumps(list(want))}.map(bibleApiParts)))"],
                         capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == list(want.values())


# --- cleanPassage: the same bracket rules as clean_passage_for_bible_gateway() ---

def _js_function(name):
    src = read_main_js()
    start = src.index(f"function {name}(")
    return src[start:src.index("\n}\n", start) + 3]


def test_js_clean_passage_matches_python():
    import json
    import shutil
    import subprocess
    import pytest
    from liturgical_calendar.utils import clean_passage_for_bible_gateway
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    want = {
        "Luke 2:22-32 (33-40)": "Luke 2:22-32, 33-40",
        "Psalm 122 (antiphon: v. 6)": "Psalm 122",
        "Psalm 85:(1-6) 7-13 (antiphon: v. 9)": "Psalm 85:1-6, 7-13",
        "Galatians 2:2-10 (11-21)": "Galatians 2:2-10, 11-21",
        "Psalm 25:6\u20137; Psalm 25:1\u20132": "Psalm 25:6-7; Psalm 25:1-2",
        "The Song of Moses and Israel": "Exodus 15:1-18",
        "Matthew 21:1-11 (Palm Sunday Procession)": "Matthew 21:1-11",
        "John 20:24-29": "John 20:24-29",
    }
    for ref, cleaned in want.items():
        assert clean_passage_for_bible_gateway(ref) == cleaned
    out = subprocess.run([node, "-e", _js_function("cleanPassage")
                          + f"console.log(JSON.stringify({json.dumps(list(want))}.map(cleanPassage)))"],
                         capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == list(want.values())
    assert "bibleApiParts(cleanPassage(apiRef))" in read_main_js()
