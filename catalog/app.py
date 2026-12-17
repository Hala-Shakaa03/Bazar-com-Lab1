from flask import Flask, jsonify, request
from database import init_db, DB_PATH
import sqlite3
import os
import requests
import time
from threading import Lock

app = Flask(__name__)

REPLICA_ID = os.environ.get("REPLICA_ID", "catalog1")
PEER_CATALOG_URL = os.environ.get("PEER_CATALOG_URL")
FRONTEND_URL = os.environ.get("FRONTEND_URL")

write_lock = Lock()
blocked_books = set()


# Invalidate cached information before an update
def invalidate_cache(item_id):
    if FRONTEND_URL:
        response = requests.post(
            f"{FRONTEND_URL}/invalidate/{item_id}",
            timeout=5
        )
        response.raise_for_status()


# Allow caching again after synchronization
def complete_invalidation(item_id):
    if FRONTEND_URL:
        response = requests.post(
            f"{FRONTEND_URL}/invalidate/{item_id}/complete",
            timeout=5
        )
        response.raise_for_status()


# Send the current book state to the secondary
def replicate_book(item_id, quantity, price):
    if PEER_CATALOG_URL:
        response = requests.put(
            f"{PEER_CATALOG_URL}/replicate/{item_id}",
            json={
                "quantity": quantity,
                "price": price
            },
            timeout=5
        )
        response.raise_for_status()


# Return primary database contents for initial synchronization
@app.route("/sync", methods=["GET"])
def sync():
    if REPLICA_ID != "catalog1":
        return jsonify({"error": "Not primary"}), 403

    with write_lock:
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute("""
                SELECT id, title, topic, quantity, price
                FROM books
            """).fetchall()

    return jsonify(rows), 200


# Synchronize secondary database before accepting requests
def initial_sync():
    if REPLICA_ID != "catalog2" or not PEER_CATALOG_URL:
        return

    while True:
        try:
            response = requests.get(
                f"{PEER_CATALOG_URL}/sync",
                timeout=5
            )
            response.raise_for_status()

            books = response.json()

            with sqlite3.connect(DB_PATH) as conn:
                conn.executemany("""
                    INSERT INTO books
                    (id, title, topic, quantity, price)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        title = excluded.title,
                        topic = excluded.topic,
                        quantity = excluded.quantity,
                        price = excluded.price
                """, books)

                conn.commit()

            print(
                "Initial catalog synchronization successful",
                flush=True
            )
            return

        except (requests.RequestException,
                sqlite3.Error, ValueError) as error:

            print(
                f"Initial synchronization failed: {error}",
                flush=True
            )

            time.sleep(3)


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "service": "catalog",
        "replica": REPLICA_ID,
        "status": "running"
    }), 200


@app.route("/search/<path:topic>", methods=["GET"])
def search(topic):
    with sqlite3.connect(DB_PATH) as conn:
        books = conn.execute(
            "SELECT id, title FROM books "
            "WHERE LOWER(topic) = LOWER(?)",
            (topic,)
        ).fetchall()

    return jsonify([
        {"id": book[0], "title": book[1]}
        for book in books
    ]), 200


@app.route("/info/<int:item_id>", methods=["GET"])
def info(item_id):

    if item_id in blocked_books:
        return jsonify({
            "error": "Book synchronization required"
        }), 503

    with sqlite3.connect(DB_PATH) as conn:
        book = conn.execute(
            "SELECT title, quantity, price "
            "FROM books WHERE id = ?",
            (item_id,)
        ).fetchone()

    if book is None:
        return jsonify({
            "error": "Book not found"
        }), 404

    return jsonify({
        "title": book[0],
        "quantity": book[1],
        "price": book[2]
    }), 200


# Receive updates from the primary replica
@app.route("/replicate/<int:item_id>", methods=["PUT"])
def replicate(item_id):

    if REPLICA_ID != "catalog2":
        return jsonify({"error": "Invalid replica"}), 403

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request"}), 400

    quantity = data.get("quantity")
    price = data.get("price")

    if type(quantity) is not int or quantity < 0:
        return jsonify({"error": "Invalid quantity"}), 400

    if type(price) not in (int, float) or not (
        0 <= price < float("inf")
    ):
        return jsonify({"error": "Invalid price"}), 400

    with sqlite3.connect(DB_PATH, timeout=10) as conn:
        cursor = conn.execute(
            "UPDATE books SET quantity = ?, price = ? "
            "WHERE id = ?",
            (quantity, price, item_id)
        )

        if cursor.rowcount == 0:
            return jsonify({"error": "Book not found"}), 404

        conn.commit()

    return jsonify({
        "message": "Replication successful",
        "replica": REPLICA_ID
    }), 200


# Recover a blocked book using the primary database
@app.route("/recover/<int:item_id>", methods=["POST"])
def recover(item_id):

    if REPLICA_ID != "catalog1":
        return jsonify({"error": "Not primary"}), 403

    with write_lock:
        with sqlite3.connect(DB_PATH) as conn:
            book = conn.execute(
                "SELECT quantity, price FROM books WHERE id = ?",
                (item_id,)
            ).fetchone()

        if book is None:
            return jsonify({"error": "Book not found"}), 404

        try:
            invalidate_cache(item_id)
            replicate_book(item_id, book[0], book[1])
            complete_invalidation(item_id)

            blocked_books.discard(item_id)

        except requests.RequestException:
            blocked_books.add(item_id)

            return jsonify({
                "error": "Recovery failed"
            }), 503

    return jsonify({
        "message": "Book recovered successfully"
    }), 200


@app.route("/update/<int:item_id>", methods=["PUT"])
def update_book(item_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict) or len(data) != 1:
        return jsonify({"error": "Invalid request"}), 400

    if "quantity_delta" in data:
        delta = data["quantity_delta"]

        if type(delta) is not int or delta == 0:
            return jsonify({
                "error": "Invalid quantity change"
            }), 400

    elif "price" in data:
        new_price = data["price"]

        if type(new_price) not in (int, float) or not (
            0 <= new_price < float("inf")
        ):
            return jsonify({"error": "Invalid price"}), 400

    else:
        return jsonify({"error": "Unknown update field"}), 400

    # Forward secondary writes to the primary
    if REPLICA_ID == "catalog2":
        try:
            response = requests.put(
                f"{PEER_CATALOG_URL}/update/{item_id}",
                json=data,
                timeout=30
            )

            return jsonify(
                response.json()
            ), response.status_code

        except requests.RequestException:
            return jsonify({
                "error": "Primary replica unavailable"
            }), 503

    with write_lock:

        if item_id in blocked_books:
            return jsonify({
                "error": "Book recovery required"
            }), 503

        conn = sqlite3.connect(DB_PATH, timeout=10)

        try:
            conn.execute("BEGIN IMMEDIATE")

            book = conn.execute(
                "SELECT quantity, price FROM books WHERE id = ?",
                (item_id,)
            ).fetchone()

            if book is None:
                return jsonify({"error": "Book not found"}), 404

            old_quantity, old_price = book
            quantity, price = book

            if "quantity_delta" in data:
                quantity += delta

                if quantity < 0:
                    return jsonify({
                        "error": "Out of stock"
                    }), 409

            else:
                price = new_price

            # Invalidate before changing either database
            try:
                invalidate_cache(item_id)

            except requests.RequestException:
                conn.rollback()
                blocked_books.add(item_id)

                return jsonify({
                    "error": "Cache invalidation failed",
                    "recovery_required": True
                }), 503

            try:
                conn.execute(
                    "UPDATE books SET quantity = ?, price = ? "
                    "WHERE id = ?",
                    (quantity, price, item_id)
                )

                replicate_book(item_id, quantity, price)

                conn.commit()

            except (requests.RequestException, sqlite3.Error):

                conn.rollback()

                # Restore secondary to the previous state
                try:
                    replicate_book(
                        item_id, old_quantity, old_price
                    )

                    complete_invalidation(item_id)

                except requests.RequestException:
                    blocked_books.add(item_id)

                return jsonify({
                    "error": "Update or replication failed",
                    "recovery_required": (
                        item_id in blocked_books
                    )
                }), 503

            # Both databases have committed successfully
            cache_completed = True

            try:
                complete_invalidation(item_id)

            except requests.RequestException:
                blocked_books.add(item_id)
                cache_completed = False

            return jsonify({
                "message": "Book updated successfully",
                "id": item_id,
                "quantity": quantity,
                "price": price,
                "cache_completed": cache_completed
            }), 200

        finally:
            conn.close()


if __name__ == "__main__":
    init_db()

    initial_sync()

    app.run(
        host="0.0.0.0",
        port=5001,
        debug=False,
        threaded=True
    )