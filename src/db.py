"""Connects to the database with the settings in .env."""
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def connect(role: str = "owner") -> psycopg.Connection:
    """role: "owner" builds and loads, "reader" can only read."""
    key = f"OTTAWA_{role.upper()}_PW"
    if key not in os.environ:
        raise RuntimeError(f"{key} is not set. Run setup.ps1 first.")
    return psycopg.connect(
        host=os.getenv("OTTAWA_HOST", "localhost"),
        port=os.getenv("OTTAWA_PORT", "5433"),
        dbname=os.getenv("OTTAWA_DB", "ottawa311"),
        user=f"ottawa311_{role}",
        password=os.environ[key],
    )
