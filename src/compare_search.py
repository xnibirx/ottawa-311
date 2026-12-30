"""Scores each way of searching on reference/search_cases.csv.

    python -m src.compare_search

"tune" searches were used to choose settings. "final" ones were kept aside for the last score.
"""
import csv
import re
import sys

from src.db import ROOT, connect
from src.search import search

WAYS = {"Words only": ("words", "bge"), "Meaning, MiniLM": ("meaning", "minilm"), "Meaning, BGE": ("meaning", "bge"),
        "Both, MiniLM": ("both", "minilm"), "Both, BGE": ("both", "bge")}


def cases(part: str) -> list[dict]:
    with open(ROOT / "reference/search_cases.csv", encoding="utf-8", newline="") as f:
        return [row for row in csv.DictReader(f) if row["part"] == part]


def place(conn, case: dict, method: str, model: str) -> int | None:
    """Where the first right answer is in the top 5, or None."""
    found = search(conn, case["search"], method, model)
    return next((i for i, row in enumerate(found, 1) if re.search(case["accept"], row[2])), None)


def main(part: str = "final") -> None:
    rows = cases(part)
    with connect("reader") as conn:
        print(f"{len(rows)} searches ({part})   right first   right in top 5")
        for name, (method, model) in WAYS.items():
            places = [place(conn, c, method, model) for c in rows]
            print(f"{name:24}{sum(p == 1 for p in places):11}{sum(p is not None for p in places):17}")
            if "--misses" in sys.argv:
                print("   missed:", [c["search"] for c, p in zip(rows, places) if p is None])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "final")
