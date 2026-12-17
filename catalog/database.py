import os
import sqlite3
from pathlib import Path

DB_PATH = Path(
    os.environ.get(
        "CATALOG_DB_PATH",
        str(Path(__file__).with_name("catalog.db"))
    )
)


def init_db():
    with sqlite3.connect(DB_PATH) as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                topic TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity >= 0),
                price REAL NOT NULL CHECK(price >= 0)
            )
        """)

        books = [
            (1, "How to get a good grade in DOS in 40 minutes a day.",
             "distributed systems", 5, 40),

            (2, "RPCs for Noobs.",
             "distributed systems", 5, 50),

            (3, "Xen and the Art of Surviving Undergraduate School.",
             "undergraduate school", 5, 60),

            (4, "Cooking for the Impatient Undergrad.",
             "undergraduate school", 5, 30),

            # New books for Lab 2

            (5, "How to finish Project 3 on time",
             "distributed systems", 5, 45),

            (6, "Why theory classes are so hard.",
             "undergraduate school", 5, 35),

            (7, "Spring in the Pioneer Valley",
             "undergraduate school", 5, 25)
        ]

        conn.executemany("""
            INSERT OR IGNORE INTO books
            (id, title, topic, quantity, price)
            VALUES (?, ?, ?, ?, ?)
        """, books)

        conn.commit()