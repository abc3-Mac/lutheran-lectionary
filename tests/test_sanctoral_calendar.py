"""Saints' days in the calendar list, its PDF and the search (St. Stephen, St. John, ...)."""

from datetime import date, timedelta

import pytest

import app as A

LSB = ("three_year", "one_year")


@pytest.fixture
def client():
    return A.app.test_client()


def rows(year, lectionary, minor=True):
    cal = A.get_calendar(year)
    return A._with_sanctoral(cal, A._events_for_display(cal, lectionary, minor), lectionary, minor)


def slots_on(evs, d):
    return [e["slot"] for e in evs if e["date"] == d]


@pytest.mark.parametrize("lectionary", LSB)
def test_christmas_week(lectionary):
    evs = rows(2026, lectionary)
    assert slots_on(evs, date(2026, 12, 26)) == ["st_stephen"]
    assert slots_on(evs, date(2026, 12, 27)) == ["christmas_sunday_1", "st_john_apostle"]
    assert slots_on(evs, date(2026, 12, 28)) == ["holy_innocents"]
    evs = rows(2027, lectionary)
    assert slots_on(evs, date(2027, 12, 26)) == ["christmas_sunday_1", "st_stephen"]
    assert slots_on(evs, date(2027, 12, 27)) == ["st_john_apostle"]
    stephen = next(e for e in evs if e["slot"] == "st_stephen")
    assert (stephen["name"], stephen["color"], stephen["season"]) == ("St. Stephen, Martyr", "Red", "Christmas")
    assert "Matthew 23:34-39" in [r["ref"] for r in stephen["readings_parsed"]]


def test_visitation_is_kept_on_its_own_day_in_each_series():
    for lectionary, d in (("three_year", date(2027, 5, 31)), ("one_year", date(2027, 7, 2))):
        assert [e["date"] for e in rows(2026, lectionary) if e["slot"] == "visitation"] == [d]


@pytest.mark.parametrize("lectionary", LSB)
def test_minor_feasts_off(lectionary):
    slots = {e["slot"] for e in rows(2026, lectionary, minor=False)}
    assert not slots & {"st_stephen", "st_john_apostle", "holy_innocents", "visitation"}
    assert "annunciation" in slots


@pytest.mark.parametrize("lectionary", LSB)
@pytest.mark.parametrize("minor", (True, False))
def test_twenty_years(lectionary, minor):
    for year in range(2020, 2041):
        cal = A.get_calendar(year)
        evs = rows(year, lectionary, minor)
        assert [e["date"] for e in evs] == sorted(e["date"] for e in evs)
        seasons = [s["season"] for s in A._group_by_season(evs)]
        assert len(seasons) == len(set(seasons)), (year, seasons)
        shown = {}
        for e in evs:
            shown.setdefault(e["date"], []).extend(n for n in (e["name"], e.get("alt_name")) if n)
        for d, names in shown.items():
            assert len(names) == len(set(names)), (d, names)
        if minor:  # every saint's day the day page names is in the list
            d = cal.advent_1
            while d < cal.next_advent_1:
                feast = cal.lookup(d, lectionary=lectionary).get("minor_feast")
                assert not feast or feast["name"] in shown.get(d, []), (d, feast["name"])
                d += timedelta(days=1)


def test_german_orders_are_unchanged():
    for lectionary in ("ogtl", "selk", "wue"):
        cal = A.get_calendar(2026)
        assert rows(2026, lectionary) == A._events_for_display(cal, lectionary, True)


@pytest.mark.parametrize("lectionary", LSB)
def test_calendar_page_and_pdf(client, lectionary):
    page = client.get(f"/calendar?year=2026&lectionary={lectionary}").get_data(as_text=True)
    assert page.count("St. Stephen, Martyr") == 1 and "St. John, Apostle and Evangelist" in page
    page = client.get(f"/calendar?year=2026&lectionary={lectionary}&commemorations=1").get_data(as_text=True)
    assert page.count("St. Stephen, Martyr") == 1
    r = client.get(f"/pdf?year=2026&lectionary={lectionary}")
    assert r.status_code == 200 and r.data.startswith(b"%PDF")


def test_search_finds_saints_days(client):
    page = client.get("/search?q=Stephen&year=2026").get_data(as_text=True)
    assert "2 results" in page and page.count("St. Stephen, Martyr") == 2
    assert client.get("/search?q=Innocents&year=2026").get_data(as_text=True).count("The Holy Innocents, Martyrs") == 2


def test_wheel_and_data_feed_are_unchanged(client):
    assert "st_stephen" not in {e["slot"] for e in client.get("/api/calendar/2026").get_json()["events"]}


def test_all_saints_has_the_readings_of_its_series():
    psalm = {l: next(e for e in rows(2026, l) if e["slot"] == "all_saints")["readings_parsed"][1]["ref"] for l in LSB}
    assert psalm["one_year"] == "Psalm 149 (antiphon: v. 4)" and psalm["three_year"] == "Psalm 149"


def _ics(client, url):
    from icalendar import Calendar
    r = client.get(url)
    assert r.status_code == 200
    return list(Calendar.from_ical(r.data).walk("VEVENT"))


@pytest.mark.parametrize("lectionary", LSB)
@pytest.mark.parametrize("path", ("/export/ical?year=2026&", "/export/ical/subscribe?"))
def test_ical_has_the_saints_days(client, lectionary, path):
    evs = _ics(client, f"{path}lectionary={lectionary}")
    uids = [str(e["UID"]) for e in evs]
    assert len(uids) == len(set(uids))
    names = [str(e["SUMMARY"]) for e in evs]
    for name in ("St. Stephen, Martyr", "St. John, Apostle and Evangelist", "The Visitation", "The Holy Innocents, Martyrs"):
        assert names.count(name) == (1 if "year=" in path else 2), name


def test_ical_saints_day_entry(client):
    e = next(e for e in _ics(client, "/export/ical?year=2026") if str(e["SUMMARY"]) == "St. Stephen, Martyr")
    assert e["DTSTART"].dt == date(2026, 12, 26) and str(e["COLOR"]) == "red"
    assert "Matthew 23:34-39" in str(e["DESCRIPTION"]) and "Collect:" in str(e["DESCRIPTION"])


def test_ical_german_orders_have_no_lsb_saints_days(client):
    assert not [e for e in _ics(client, "/export/ical?year=2026&lectionary=ogtl") if "st_stephen-" in str(e["UID"])]
