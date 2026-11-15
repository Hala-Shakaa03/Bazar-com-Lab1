

import os
import sqlite3
from pathlib import Path

DB_PATH = Path(
    os.environ.get(
        "ORDER_DB_PATH",
        str(Path(__file__).resolve().parent / "orders.db")
    )
)


def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                order_id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.commit()

    finally:
        connection.close()


def save_order(book_id, quantity, status="success"):
    if not isinstance(book_id, int) or book_id <= 0:
        raise ValueError("Invalid book ID")

    if not isinstance(quantity, int) or quantity <= 0:
        raise ValueError("Quantity must be positive")

    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO orders (book_id, quantity, status)
            VALUES (?, ?, ?)
            """,
            (book_id, quantity, status)
        )

        conn.commit()
        return cursor.lastrowid

    finally:
        conn.close()
