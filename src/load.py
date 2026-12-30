"""Loads the city's files. Safe to run again: rows are added, updated or left alone, never doubled.

    python -m src.load data/requests_2025.csv data/requests_2026.csv
    python -m src.load                      only brings the tables up to date
"""
import csv
import hashlib
import sys
import time
from pathlib import Path

from src.clean import BadRow, clean
from src.db import ROOT, connect

STAGING = """
CREATE TEMP TABLE staging (
    id bigint, department text, service_en text, service_fr text, channel text, ward_id smallint,
    status text, opened_on date, closed_on date, latitude numeric(5,3), longitude numeric(6,3)
) ON COMMIT DROP
"""

# A few rows have no department. If the same service has one elsewhere, use that.
FILL_DEPARTMENT = """
UPDATE staging s SET department = k.department
FROM (SELECT service_en, min(department) AS department FROM staging
      WHERE department IS NOT NULL GROUP BY service_en HAVING count(DISTINCT department) = 1) k
WHERE s.department IS NULL AND s.service_en = k.service_en
"""

LOOKUPS = [
    "INSERT INTO city.department (name) SELECT DISTINCT coalesce(department, 'Not specified') FROM staging "
    "ON CONFLICT DO NOTHING",
    "INSERT INTO city.channel (name) SELECT DISTINCT channel FROM staging ON CONFLICT DO NOTHING",
    """INSERT INTO city.service (department_id, name_en, name_fr)
       SELECT d.id, s.service_en, min(s.service_fr) FROM staging s
       JOIN city.department d ON d.name = coalesce(s.department, 'Not specified')
       GROUP BY d.id, s.service_en ON CONFLICT DO NOTHING""",
]

# Only touches a row when something in it really changed. xmax = 0 means the row is new.
UPSERT = """
WITH changed AS (
    INSERT INTO city.request AS r
        (id, service_id, channel_id, ward_id, status, opened_on, closed_on, latitude, longitude)
    SELECT s.id, v.id, c.id, s.ward_id, s.status, s.opened_on, s.closed_on, s.latitude, s.longitude
    FROM staging s
    JOIN city.department d ON d.name = coalesce(s.department, 'Not specified')
    JOIN city.service v    ON v.department_id = d.id AND v.name_en = s.service_en
    JOIN city.channel c    ON c.name = s.channel
    ON CONFLICT (id) DO UPDATE SET
        service_id = EXCLUDED.service_id, channel_id = EXCLUDED.channel_id, ward_id = EXCLUDED.ward_id,
        status = EXCLUDED.status, opened_on = EXCLUDED.opened_on, closed_on = EXCLUDED.closed_on,
        latitude = EXCLUDED.latitude, longitude = EXCLUDED.longitude
    WHERE (r.service_id, r.channel_id, r.ward_id, r.status, r.opened_on, r.closed_on, r.latitude, r.longitude)
        IS DISTINCT FROM
        (EXCLUDED.service_id, EXCLUDED.channel_id, EXCLUDED.ward_id, EXCLUDED.status, EXCLUDED.opened_on,
         EXCLUDED.closed_on, EXCLUDED.latitude, EXCLUDED.longitude)
    RETURNING (xmax = 0) AS is_new
)
SELECT count(*) FILTER (WHERE is_new), count(*) FILTER (WHERE NOT is_new) FROM changed
"""


def update_tables(conn) -> None:
    """Runs each numbered SQL file once, in order, and remembers which are done."""
    if not conn.execute("SELECT to_regclass('city.schema_change')").fetchone()[0]:
        older = conn.execute("SELECT to_regclass('city.request')").fetchone()[0]
        with conn.transaction():
            conn.execute("CREATE SCHEMA IF NOT EXISTS city")
            conn.execute("CREATE TABLE city.schema_change (file text PRIMARY KEY, applied_at timestamptz DEFAULT now())")
            if older:  # built before this list existed
                conn.execute("INSERT INTO city.schema_change VALUES ('01_tables.sql'), ('02_views.sql')")
    done = {name for name, in conn.execute("SELECT file FROM city.schema_change")}
    for path in sorted((ROOT / "sql").glob("*.sql")):
        if path.name in done or path.name.startswith("00"):  # 00 is run by setup.ps1
            continue
        with conn.transaction(), conn.cursor() as cur:
            cur.execute(path.read_text("utf-8"))
            if path.name == "01_tables.sql":
                with open(ROOT / "reference/wards.csv", encoding="utf-8", newline="") as f:
                    cur.executemany("INSERT INTO city.ward VALUES (%s, %s, %s, %s)", list(csv.reader(f))[1:])
            cur.execute("INSERT INTO city.schema_change VALUES (%s)", (path.name,))


def load_file(conn, path: Path) -> dict:
    """Loads one file. Everything happens, or nothing does."""
    read, seen, rejected = 0, set(), []
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS pg_temp.staging")
        cur.execute(STAGING)
        with open(path, encoding="utf-8-sig", newline="") as f, \
                cur.copy("COPY staging FROM STDIN") as copy:
            rows = csv.reader(f)
            next(rows)  # headings
            for row in rows:
                read += 1
                try:
                    request = clean(row)
                    if request.id in seen:
                        raise BadRow("this number appears twice in the file")
                except BadRow as reason:
                    rejected.append((rows.line_num, str(reason), ",".join(row)))
                    continue
                seen.add(request.id)
                copy.write_row(request.values())
        # Without this PostgreSQL has no idea how many rows it just received, and the next step
        # gets a plan that slows down with the square of the file size.
        cur.execute("ANALYZE staging")
        cur.execute(FILL_DEPARTMENT)
        for statement in LOOKUPS:
            cur.execute(statement)
        inserted, updated = cur.execute(UPSERT).fetchone()
        # Counted in the table, not worked out by subtraction, so a lost row can't hide as "unchanged".
        stored = cur.execute("SELECT count(*) FROM staging JOIN city.request USING (id)").fetchone()[0]
        result = {"rows_read": read, "inserted": inserted, "updated": updated,
                  "unchanged": stored - inserted - updated, "rejected": len(rejected)}
        run_id = cur.execute(
            """INSERT INTO city.load_run (file_name, file_sha256, rows_read, inserted, updated, unchanged, rejected)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (path.name, hashlib.sha256(path.read_bytes()).hexdigest(), *result.values())).fetchone()[0]
        cur.executemany("INSERT INTO city.rejected_row VALUES (%s, %s, %s, %s)",
                        [(run_id, *r) for r in rejected])
    return result


def main(paths: list[str]) -> None:
    with connect() as conn:
        conn.autocommit = True
        update_tables(conn)
        for path in map(Path, paths):
            start = time.perf_counter()
            result = load_file(conn, path)
            print(path.name, *(f"{k} {v:,}" for k, v in result.items()),
                  f"{time.perf_counter() - start:.0f} s", sep="  ")
        # VACUUM also marks which pages are clean, which lets an index answer without reading the table.
        conn.execute("VACUUM ANALYZE city.request")
        conn.execute("REFRESH MATERIALIZED VIEW city.mass_closure_day")
        conn.execute("REFRESH MATERIALIZED VIEW city.department_time_to_close")  # uses the one above


if __name__ == "__main__":
    main(sys.argv[1:])
