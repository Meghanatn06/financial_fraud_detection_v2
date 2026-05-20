"""
database.py — SQLite connection and schema setup.

We use one database file (fraud.db) in the project folder.
All amounts in the DB are stored as INTEGER cents.
"""

import sqlite3
from pathlib import Path

# Project root = parent of helpers/
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "fraud.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"


def get_connection() -> sqlite3.Connection:
    """
    Open a connection to SQLite.
    row_factory lets us access columns by name: row["amount_cents"]
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # Enforce foreign keys (SQLite disables them by default).
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """
    Create tables from schema.sql if they do not exist yet.
    Called once when the Flask app starts.
    """
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Missing schema file: {SCHEMA_PATH}")

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_connection() as conn:
        conn.executescript(schema_sql)
        conn.commit()
