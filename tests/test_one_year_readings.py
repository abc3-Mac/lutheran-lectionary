"""The one-year series has its own readings everywhere, not the three-year ones of the shared slots."""

from datetime import date

import app as A
from liturgical_calendar.data.one_year import ONE_YEAR_SLOTS
from liturgical_calendar.ical_export import _readings_str


def test_every_one_year_day_has_its_own_readings():
    for year in range(2020, 2041):
        for ev in A.get_calendar(year).all_events(lectionary="one_year"):
            own = ONE_YEAR_SLOTS.get(ev["slot"])
            assert not own or ev["readings"] == own["readings"], (ev["date"], ev["slot"])


def test_export_agrees_with_the_day_page():
    from icalendar import Calendar
    c = A.app.test_client()
    for lectionary in ("one_year", "three_year"):
        body = c.get(f"/export/ical?year=2026&lectionary={lectionary}").data
        cal = A.get_calendar(2026)
        events = cal.all_events(lectionary=lectionary)
        text = {str(e["UID"]).split("@")[0][11:-4]: str(e["DESCRIPTION"]) for e in Calendar.from_ical(body).walk("VEVENT")}
        for ev in events:
            assert text[ev["slot"]].startswith(_readings_str(ev["readings"]))
            day, _ = A._lookup_result(ev["date"], lectionary)
            if day["slot"] == ev["slot"]:
                for r in day["readings_parsed"]:
                    assert r["ref"] in text[ev["slot"]], (ev["date"], r["ref"])


def test_first_sunday_in_advent():
    c = A.app.test_client()
    ics = c.get("/export/ical?year=2026&lectionary=one_year").data.replace(b"\r\n ", b"").decode()
    advent = ics[ics.index("SUMMARY:First Sunday in Advent"):][:400]
    assert "Jeremiah 23:5-8" in advent and "Matthew 21:1-9" in advent and "Mark 11" not in advent
    feed = c.get("/api/calendar/2026?lectionary=one_year").get_json()["events"][0]
    assert feed["readings"]["go"] == "Matthew 21:1-9"
    assert feed["date"] == date(2026, 11, 29).isoformat()


def test_search_finds_one_year_references():
    page = A.app.test_client().get("/search?q=Jeremiah+23:5&year=2026").get_data(as_text=True)
    assert "1 result" in page and "First Sunday in Advent" in page
