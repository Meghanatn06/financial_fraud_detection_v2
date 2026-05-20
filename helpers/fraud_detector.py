"""
fraud.py — Database, CSV parsing, and subset-sum fraud detection.
All backend logic lives in this one file (easy to read for college projects).
"""

import csv
import io
import json
import sqlite3
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "fraud.db"
SAMPLE_CSV = BASE_DIR / "sample.csv"

MAX_TRANSACTIONS = 28
MAX_SOLUTIONS = 20

# SQLite tables (created automatically on startup)
SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    uploaded_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL,
    amount_cents INTEGER NOT NULL,
    description TEXT,
    transaction_date TEXT,
    account_id TEXT,
    FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS detection_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL,
    target_cents INTEGER NOT NULL,
    tolerance_cents INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    total_cents INTEGER NOT NULL,
    transaction_ids TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES detection_runs(id) ON DELETE CASCADE
);
"""


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Create tables. Reset DB if an older schema (upload_batches) is detected."""
    with get_db() as conn:
        old = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='upload_batches'"
        ).fetchone()
        if old:
            conn.executescript(
                """
                DROP TABLE IF EXISTS alerts;
                DROP TABLE IF EXISTS detection_runs;
                DROP TABLE IF EXISTS transactions;
                DROP TABLE IF EXISTS upload_batches;
                DROP TABLE IF EXISTS batches;
                """
            )
        conn.executescript(SCHEMA)
        conn.commit()


def dollars_to_cents(amount_str: str) -> int:
    """Convert '9400.00' or '$9,400.50' to integer cents."""
    cleaned = amount_str.strip().replace(",", "").replace("$", "")
    if not cleaned:
        raise ValueError("Empty amount")
    if "." in cleaned:
        dollars, cents = cleaned.split(".", 1)
        cents = (cents + "00")[:2]
    else:
        dollars, cents = cleaned, "00"
    return int(dollars or 0) * 100 + int(cents)


def cents_to_dollars(cents: int) -> float:
    return round(cents / 100.0, 2)


def parse_csv(file_bytes: bytes) -> list[dict[str, Any]]:
    """Parse CSV with required 'amount' column."""
    reader = csv.DictReader(io.StringIO(file_bytes.decode("utf-8-sig")))
    if not reader.fieldnames:
        raise ValueError("CSV has no header row")

    fields = {n.strip().lower(): n for n in reader.fieldnames}
    if "amount" not in fields:
        raise ValueError("CSV must include an 'amount' column")

    amount_col = fields["amount"]
    desc_col = fields.get("description")
    date_col = fields.get("transaction_date") or fields.get("date")
    acct_col = fields.get("account_id") or fields.get("account")

    rows: list[dict[str, Any]] = []
    for num, row in enumerate(reader, start=2):
        raw = (row.get(amount_col) or "").strip()
        if not raw:
            continue
        try:
            cents = dollars_to_cents(raw)
        except ValueError as exc:
            raise ValueError(f"Row {num}: invalid amount '{raw}'") from exc
        if cents <= 0:
            raise ValueError(f"Row {num}: amount must be positive")
        rows.append(
            {
                "amount_cents": cents,
                "description": (row.get(desc_col) or "").strip() if desc_col else "",
                "transaction_date": (row.get(date_col) or "").strip() if date_col else "",
                "account_id": (row.get(acct_col) or "").strip() if acct_col else "",
            }
        )

    if not rows:
        raise ValueError("No valid transactions in CSV")
    return rows


def save_batch(conn: sqlite3.Connection, filename: str, transactions: list[dict]) -> int:
    cur = conn.execute("INSERT INTO batches (filename) VALUES (?)", (filename,))
    batch_id = cur.lastrowid
    for tx in transactions:
        conn.execute(
            """
            INSERT INTO transactions
                (batch_id, amount_cents, description, transaction_date, account_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (batch_id, tx["amount_cents"], tx["description"], tx["transaction_date"], tx["account_id"]),
        )
    conn.commit()
    return batch_id


def tx_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "amount": cents_to_dollars(row["amount_cents"]),
        "description": row["description"] or "",
        "transaction_date": row["transaction_date"] or "",
        "account_id": row["account_id"] or "",
    }


def find_subsets(
    amounts_cents: list[int],
    target_cents: int,
    tolerance_cents: int = 0,
    max_solutions: int = MAX_SOLUTIONS,
    min_subset_size: int = 2,
) -> list[list[int]]:
    """
    Subset-sum: find index subsets whose sum is within [target ± tolerance].
    Uses backtracking with pruning (educational, works for small n).
    """
    n = len(amounts_cents)
    if n > MAX_TRANSACTIONS:
        raise ValueError(f"Max {MAX_TRANSACTIONS} transactions allowed, got {n}")

    low, high = target_cents - tolerance_cents, target_cents + tolerance_cents
    order = sorted(range(n), key=lambda i: amounts_cents[i], reverse=True)
    solutions: list[list[int]] = []
    picked: list[int] = []

    def search(pos: int, total: int) -> None:
        if len(solutions) >= max_solutions:
            return
        if pos >= len(order):
            return
        rest = sum(amounts_cents[order[i]] for i in range(pos, n))
        if total + rest < low or total > high:
            return
        search(pos + 1, total)
        i = order[pos]
        amt = amounts_cents[i]
        if total + amt <= high:
            picked.append(i)
            if low <= total + amt <= high and len(picked) >= min_subset_size:
                solutions.append(picked.copy())
            search(pos + 1, total + amt)
            picked.pop()

    search(0, 0)
    return solutions


def run_detection(
    conn: sqlite3.Connection,
    batch_id: int,
    target_cents: int,
    tolerance_cents: int = 0,
    max_solutions: int = MAX_SOLUTIONS,
    min_subset_size: int = 2,
) -> dict[str, Any]:
    """Run subset-sum on a batch and store alerts."""
    txs = conn.execute(
        """
        SELECT id, amount_cents, description, transaction_date, account_id
        FROM transactions WHERE batch_id = ? ORDER BY id
        """,
        (batch_id,),
    ).fetchall()

    if not txs:
        raise ValueError("No transactions in this batch")

    # Group transactions by account_id
    from collections import defaultdict
    txs_by_account = defaultdict(list)
    for t in txs:
        acct_id = t["account_id"] or ""
        txs_by_account[acct_id].append(t)

    subsets_txs: list[list[Any]] = []

    # Run subset-sum solver for each account group
    for acct_id, acct_txs in txs_by_account.items():
        if len(subsets_txs) >= max_solutions:
            break

        n_acct = len(acct_txs)
        if n_acct > MAX_TRANSACTIONS:
            account_desc = f"'{acct_id}'" if acct_id else "empty/unspecified account"
            raise ValueError(
                f"Account {account_desc} has {n_acct} transactions, which exceeds "
                f"the maximum limit of {MAX_TRANSACTIONS} for subset-sum detection."
            )

        amounts = [t["amount_cents"] for t in acct_txs]
        acct_subsets = find_subsets(
            amounts,
            target_cents,
            tolerance_cents,
            max_solutions=max_solutions - len(subsets_txs),
            min_subset_size=min_subset_size,
        )

        for indices in acct_subsets:
            chosen = [acct_txs[i] for i in indices]
            subsets_txs.append(chosen)

    cur = conn.execute(
        "INSERT INTO detection_runs (batch_id, target_cents, tolerance_cents) VALUES (?, ?, ?)",
        (batch_id, target_cents, tolerance_cents),
    )
    run_id = cur.lastrowid
    alerts: list[dict] = []

    for chosen in subsets_txs:
        tx_ids = [t["id"] for t in chosen]
        total_cents = sum(t["amount_cents"] for t in chosen)
        conn.execute(
            "INSERT INTO alerts (run_id, total_cents, transaction_ids) VALUES (?, ?, ?)",
            (run_id, total_cents, json.dumps(tx_ids)),
        )
        alerts.append(
            {
                "total": cents_to_dollars(total_cents),
                "transaction_ids": tx_ids,
                "transactions": [tx_to_dict(t) for t in chosen],
            }
        )

    conn.commit()
    return {
        "run_id": run_id,
        "batch_id": batch_id,
        "target": cents_to_dollars(target_cents),
        "tolerance": cents_to_dollars(tolerance_cents),
        "alerts": alerts,
        "message": (
            f"Found {len(alerts)} suspicious subset(s)."
            if alerts
            else "No subsets matched the target."
        ),
    }
