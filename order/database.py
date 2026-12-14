
import os
import sqlite3
import uuid
from pathlib import Path

DB_PATH = Path(
    os.environ.get(
        "ORDER_DB_PATH",
        str(Path(__file__).resolve().parent / "orders.db")
    )
)

REPLICA_ID = os.getenv("REPLICA_ID", "order1")


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                order_id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                replication_key TEXT
            )
        """)

        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(orders)")
        }

        if "replication_key" not in columns:
            conn.execute(
                "ALTER TABLE orders ADD COLUMN replication_key TEXT"
            )

        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_orders_replication_key
            ON orders(replication_key)
        """)

        conn.execute("""
            UPDATE orders
            SET replication_key = ? || CAST(order_id AS TEXT)
            WHERE replication_key IS NULL
        """, (f"legacy-{REPLICA_ID}-",))

        # Persistent queue for orders waiting for replication
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pending_replications (
                replication_key TEXT PRIMARY KEY,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.commit()

    finally:
        conn.close()


def save_order(book_id, quantity, status="success"):
    if type(book_id) is not int or book_id <= 0:
        raise ValueError("Invalid book ID")

    if type(quantity) is not int or quantity <= 0:
        raise ValueError("Quantity must be positive")

    replication_key = str(uuid.uuid4())
    conn = get_connection()

    try:
        cursor = conn.execute(
            """
            INSERT INTO orders (
                book_id, quantity, status, replication_key
            )
            VALUES (?, ?, ?, ?)
            """,
            (book_id, quantity, status, replication_key)
        )

        # Save pending replication in the same transaction
        conn.execute(
            """
            INSERT INTO pending_replications (replication_key)
            VALUES (?)
            """,
            (replication_key,)
        )

        conn.commit()
        return cursor.lastrowid

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def get_order_by_id(order_id):
    conn = get_connection()

    try:
        row = conn.execute(
            """
            SELECT order_id, book_id, quantity,
                   status, created_at, replication_key
            FROM orders
            WHERE order_id = ?
            """,
            (order_id,)
        ).fetchone()

        return dict(row) if row else None

    finally:
        conn.close()


def save_replica_order(order):
    if not isinstance(order, dict):
        raise ValueError("Invalid order data")

    key = order.get("replication_key")
    book_id = order.get("book_id")
    quantity = order.get("quantity")
    status = order.get("status")
    created_at = order.get("created_at")

    if not isinstance(key, str) or not key.strip():
        raise ValueError("Invalid replication key")

    if type(book_id) is not int or book_id <= 0:
        raise ValueError("Invalid book ID")

    if type(quantity) is not int or quantity <= 0:
        raise ValueError("Invalid quantity")

    if not isinstance(status, str) or not status:
        raise ValueError("Invalid status")

    if not isinstance(created_at, str) or not created_at:
        raise ValueError("Invalid creation time")

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        existing = conn.execute(
            "SELECT * FROM orders WHERE replication_key = ?",
            (key,)
        ).fetchone()

        if existing:
            if (
                existing["book_id"] != book_id
                or existing["quantity"] != quantity
                or existing["status"] != status
                or existing["created_at"] != created_at
            ):
                raise ValueError("Conflicting replicated order")

            conn.commit()
            return False

        # Received replica orders don't need to be sent back
        conn.execute(
            """
            INSERT INTO orders (
                book_id, quantity, status,
                created_at, replication_key
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (book_id, quantity, status, created_at, key)
        )

        conn.commit()
        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def get_pending_orders():
    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT o.order_id, o.book_id, o.quantity,
                   o.status, o.created_at, o.replication_key
            FROM orders AS o
            JOIN pending_replications AS p
              ON o.replication_key = p.replication_key
            ORDER BY o.order_id
            """
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


def mark_order_replicated(replication_key):
    conn = get_connection()

    try:
        conn.execute(
            """
            DELETE FROM pending_replications
            WHERE replication_key = ?
            """,
            (replication_key,)
        )

        conn.commit()

    finally:
        conn.close()
