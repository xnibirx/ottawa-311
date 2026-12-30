"""Rules for one row. No database needed."""
from datetime import date

import pytest

from src.clean import BadRow, clean, split_languages

GOOD = ["202657000001", "Resolved", "Roads and Transportation", "Pothole | Nid-de-poule", "2026-03-01",
        "2026-03-04", "1 Main St", "45.42153", "-75.69719", "14", "Web"]


def row(**changes):
    names = ["id", "status", "department", "service", "opened", "closed", "address", "lat", "lon", "ward", "channel"]
    return [changes.get(name, value) for name, value in zip(names, GOOD)]


def test_good_row():
    r = clean(GOOD)
    assert (r.id, r.service_en, r.service_fr, r.ward_id) == (202657000001, "Pothole", "Nid-de-poule", 14)
    assert r.closed_on == date(2026, 3, 4)


def test_location_is_rounded_and_address_is_not_kept():
    r = clean(GOOD)
    assert (r.latitude, r.longitude) == (45.422, -75.697)
    assert "1 Main St" not in r.values()


def test_address_with_a_comma_does_not_shift_the_other_columns():
    r = clean(GOOD[:6] + ["1073 CHABLIS", " PARC DE"] + GOOD[7:])
    assert (r.ward_id, r.channel, r.latitude) == (14, "Web", 45.422)


def test_blank_markers_become_nothing():
    r = clean(row(ward=r"\N", lat=r"\N", lon=r"\N", service=r"\N"))
    assert (r.ward_id, r.latitude, r.service_en) == (None, None, "Not specified")


def test_point_outside_ottawa_is_dropped_but_the_request_stays():
    assert clean(row(lat="9.75", lon="1")).latitude is None


def test_split_languages_without_french():
    assert split_languages("Pothole") == ("Pothole", "Pothole")


@pytest.mark.parametrize("bad, reason", [
    (row(closed="2026-02-01"), "closed before"),
    (row(status="Active"), "disagree"),
    (row(closed=r"\N"), "disagree"),
    (row(opened="soon"), "isoformat"),
    (row(id=r"\N"), "missing"),
    (GOOD[:5], "columns"),
])
def test_unusable_rows_say_why(bad, reason):
    with pytest.raises(BadRow, match=reason):
        clean(bad)
