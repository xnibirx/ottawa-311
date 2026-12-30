"""Times the website's questions without and with the changes in sql/03_speed.sql.

    python -m src.speed

"Without" is measured inside a transaction that is undone, so nothing in the database changes.
Each question runs 15 times with the data already in memory, and the middle time is shown.
"""
from statistics import median

from src.db import ROOT, connect

RUNS = 15
QUESTIONS = {
    "20 newest open requests in a ward":
        "SELECT id, service, opened_on FROM city.request_detail WHERE ward_id = 14 AND status = 'Active' "
        "ORDER BY opened_on DESC, id DESC LIMIT 20",
    "Potholes by month":
        "SELECT date_trunc('month', opened_on)::date AS month, count(*) FROM city.request WHERE service_id = "
        "(SELECT id FROM city.service WHERE name_en = 'Road Maintenance - Travelled Surface Pothole') "
        "GROUP BY month ORDER BY month",
    "Last 30 days by department":
        "SELECT department, count(*) FROM city.request_detail WHERE opened_on > DATE '2026-11-29' GROUP BY department",
}
REPORT = "Time to close by department"
UNDO = """
DROP INDEX city.request_open_by_ward_idx, city.request_service_opened_idx, city.request_opened_idx;
CREATE INDEX request_service_idx ON city.request (service_id);
"""


def measure(conn, query: str, runs: int = RUNS) -> tuple[float, int]:
    """Middle time in milliseconds, and how many 8 kB pages were read."""
    plans = [conn.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query).fetchone()[0][0] for _ in range(runs)]
    top = plans[-1]["Plan"]
    return median(p["Execution Time"] for p in plans), top["Shared Hit Blocks"] + top["Shared Read Blocks"]


def main() -> None:
    report = (ROOT / "sql/queries/3_time_to_close.sql").read_text("utf-8")
    with connect() as conn:
        conn.autocommit = True
        with conn.transaction(force_rollback=True):
            conn.execute(UNDO)
            before = {name: measure(conn, q) for name, q in QUESTIONS.items()}
        before[REPORT] = measure(conn, report, 5)
        after = {name: measure(conn, q) for name, q in QUESTIONS.items()}
        after[REPORT] = measure(conn, "SELECT * FROM city.department_time_to_close")

        print(f"{'':36}{'before':>12}{'after':>12}{'':>10}{'pages before':>14}{'after':>8}")
        for name, (old, old_pages) in before.items():
            new, new_pages = after[name]
            gain = "stored" if name == REPORT else f"{old / new:.0f}x"  # reading a stored answer isn't a faster query
            print(f"{name:36}{old:9.1f} ms{new:9.2f} ms{gain:>10}{old_pages:14,}{new_pages:8,}")


if __name__ == "__main__":
    main()
