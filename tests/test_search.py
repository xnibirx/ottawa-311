"""Checks the search. The database part uses small made-up vectors, so only one test needs the model."""
from src.compare_search import cases, place
from src.db import connect
from src.search import describe, search


def test_short_forms_are_spelled_out():
    assert describe("Roads", "Catchbasin/Maint. Hole Blocked") == "Storm drain (catch basin)/Manhole Blocked (Roads)"
    assert describe("Garbage", "Black Box - SWC") == "Black Box - Curbside collection (Garbage)"


def test_word_search_matches_other_forms_of_a_word():
    with connect("reader") as conn:
        assert "Pothole" in search(conn, "potholes", method="words")[0][2]


def test_every_usable_service_is_prepared_and_internal_ones_are_not():
    with connect("reader") as conn:
        missing, internal = conn.execute("""
            SELECT count(*) FILTER (WHERE usable AND n < 2), count(*) FILTER (WHERE NOT usable AND n > 0)
            FROM (SELECT s.name_en <> 'Not specified' AND s.name_en !~* 'not cc use' AS usable,
                         (SELECT count(*) FROM city.service_embedding e WHERE e.service_id = s.id) AS n
                  FROM city.service s) x""").fetchone()
        assert (missing, internal) == (0, 0)


def test_search_text_cannot_change_the_query():
    with connect("reader") as conn:
        assert search(conn, "'; DROP TABLE city.request; --", method="words") is not None
        assert conn.execute("SELECT count(*) FROM city.request").fetchone()[0] > 0


def test_meaning_stays_better_than_words():
    """If a change makes the search clearly worse, this fails."""
    rows = cases("final")
    with connect("reader") as conn:
        meaning = sum(place(conn, c, "meaning", "bge") is not None for c in rows)
        words = sum(place(conn, c, "words", "bge") is not None for c in rows)
    assert meaning >= 0.7 * len(rows)
    assert meaning > words
