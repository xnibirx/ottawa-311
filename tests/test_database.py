"""Checks against the real database. Anything a test writes is undone at the end."""
import csv

import psycopg
import pytest

from src import load
from src.db import ROOT, connect
from src.load import load_file
from tests.test_clean import GOOD, row

HEADINGS = ["heading"] * 11


@pytest.fixture
def db():
    with connect() as conn:
        with conn.transaction(force_rollback=True):
            yield conn


@pytest.fixture
def city_file(tmp_path):
    def write(*rows):
        path = tmp_path / "city.csv"
        with open(path, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows([HEADINGS, *rows])
        return path
    return write


def one(conn, query, *values):
    return conn.execute(query, values).fetchone()[0]


def test_loading_twice_changes_nothing(db, city_file):
    path = city_file(row(id="1"), row(id="2"))
    assert load_file(db, path)["inserted"] == 2
    again = load_file(db, path)
    assert (again["inserted"], again["updated"], again["unchanged"]) == (0, 0, 2)


def test_only_a_changed_request_is_updated(db, city_file):
    load_file(db, city_file(row(id="1", status="Active", closed=r"\N"), row(id="2")))
    result = load_file(db, city_file(row(id="1"), row(id="2")))
    assert (result["updated"], result["unchanged"]) == (1, 1)
    assert one(db, "SELECT status FROM city.request WHERE id = 1") == "Resolved"


def test_bad_and_repeated_rows_are_kept_with_a_reason(db, city_file):
    result = load_file(db, city_file(GOOD, GOOD, row(id="3", opened="soon")))
    assert result["rejected"] == 2
    reasons = db.execute("SELECT reason FROM city.rejected_row ORDER BY load_run_id DESC, line_number LIMIT 2").fetchall()
    assert "twice" in reasons[0][0]


def test_missing_department_is_filled_from_the_same_service(db, city_file):
    load_file(db, city_file(row(id="1", service="Test only | Essai"), row(id="2", service="Test only | Essai", department=r"\N")))
    assert one(db, "SELECT department FROM city.request_detail WHERE id = 2") == "Roads and Transportation"


def test_an_unknown_ward_stops_the_whole_file(db, city_file):
    before = one(db, "SELECT count(*) FROM city.request")
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        load_file(db, city_file(row(id="1"), row(id="2", ward="99")))
    assert one(db, "SELECT count(*) FROM city.request") == before


def test_reader_can_look_but_not_change():
    with connect("reader") as conn:
        assert one(conn, "SELECT count(*) FROM city.ward") == 24
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("DELETE FROM city.request")


def test_every_row_in_the_city_files_is_accounted_for():
    with connect("reader") as conn:
        first_loads = one(conn, "SELECT sum(inserted) FROM city.load_run")
        assert first_loads == one(conn, "SELECT count(*) FROM city.request")


def test_the_mass_closures_are_nine_days_in_may_2026():
    with connect("reader") as conn:
        found = conn.execute("SELECT count(*), min(closed_on)::text, max(closed_on)::text FROM city.mass_closure_day").fetchone()
        assert found == (9, "2026-05-14", "2026-05-22")


@pytest.mark.parametrize("path", sorted((ROOT / "sql/queries").glob("*.sql")), ids=lambda p: p.stem)
def test_every_query_runs_for_the_reader(path):
    with connect("reader") as conn:
        assert conn.execute(path.read_text("utf-8")).fetchall()


def test_newest_open_requests_use_their_index():
    with connect("reader") as conn:
        plan = "\n".join(r[0] for r in conn.execute(
            "EXPLAIN SELECT id FROM city.request WHERE ward_id = 14 AND status = 'Active' "
            "ORDER BY opened_on DESC, id DESC LIMIT 20"))
        assert "request_open_by_ward_idx" in plan
        assert "Sort" not in plan


def test_stored_report_matches_a_fresh_one():
    fresh = (ROOT / "sql/queries/3_time_to_close.sql").read_text("utf-8")
    with connect("reader") as conn:
        stored = conn.execute("SELECT * FROM city.department_time_to_close").fetchall()
        assert sorted(stored) == sorted(r[:5] for r in conn.execute(fresh).fetchall())


def test_a_lost_row_stops_the_load(db, city_file, monkeypatch):
    broken = load.UPSERT.replace("ON c.name = s.channel", "ON c.name = s.channel AND s.id <> 2")
    assert broken != load.UPSERT
    monkeypatch.setattr(load, "UPSERT", broken)  # pretend a mistake in the query drops request 2
    with pytest.raises(psycopg.errors.CheckViolation):
        load_file(db, city_file(row(id="1"), row(id="2")))
