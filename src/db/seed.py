"""Idempotent seed script for Acme Cloud mock enterprise data."""

from __future__ import annotations

from pathlib import Path

from src.core.config import get_settings
from src.db.database import get_connection, init_db

SEED_CUSTOMERS = [
    ("4821", "Elena Martinez", "elena.martinez@example.com", "Pro", "2025-06-15T10:00:00Z"),
    ("1042", "Liam O'Connor", "liam.oconnor@example.com", "Enterprise", "2025-01-20T09:30:00Z"),
    ("2099", "Sofia Chen", "sofia.chen@example.com", "Starter", "2026-09-01T14:15:00Z"),
    ("3310", "Noah Patel", "noah.patel@example.com", "Pro", "2026-11-10T08:00:00Z"),
]

SEED_ORDERS = [
    ("ORD-4821-01", "4821", "Pro", 299.00, "paid", "2026-12-01T12:00:00Z"),
    ("ORD-1042-01", "1042", "Enterprise", 1499.00, "paid", "2026-12-01T08:00:00Z"),
    ("ORD-2099-01", "2099", "Starter", 49.00, "paid", "2026-12-05T16:20:00Z"),
    ("ORD-3310-01", "3310", "Pro", 299.00, "paid", "2026-12-10T11:00:00Z"),
]

SEED_PAYMENTS = [
    # Customer #4821 was double-charged $299.00 on ORD-4821-01
    ("PAY-4821-A", "ORD-4821-01", "4821", 299.00, "succeeded", "2026-12-01T12:00:05Z", 0.0),
    ("PAY-4821-B", "ORD-4821-01", "4821", 299.00, "succeeded", "2026-12-01T12:00:19Z", 0.0),
    # Normal single payments for other customers
    ("PAY-1042-A", "ORD-1042-01", "1042", 1499.00, "succeeded", "2026-12-01T08:00:10Z", 0.0),
    ("PAY-2099-A", "ORD-2099-01", "2099", 49.00, "succeeded", "2026-12-05T16:20:04Z", 0.0),
    ("PAY-3310-A", "ORD-3310-01", "3310", 299.00, "succeeded", "2026-12-10T11:00:09Z", 0.0),
]


def seed_database(db_path: Path | None = None) -> None:
    """Initialize schema and idempotently seed mock enterprise records."""
    target = db_path or get_settings().sqlite_db_path
    init_db(target)
    with get_connection(target) as conn:
        conn.executemany(
            """
            INSERT OR IGNORE INTO customers (customer_id, name, email, plan, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            SEED_CUSTOMERS,
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO orders (
                order_id, customer_id, plan, amount_usd, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            SEED_ORDERS,
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO payments (
                payment_id, order_id, customer_id, amount_usd, status, paid_at, refunded_amount_usd
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            SEED_PAYMENTS,
        )


if __name__ == "__main__":
    seed_database()
    print("Seeded Acme Cloud SQLite database successfully.")
