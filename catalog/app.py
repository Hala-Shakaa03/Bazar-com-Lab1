from flask import Flask, jsonify, request
from database import init_db, DB_PATH
import sqlite3
import os
import requests
from threading import Lock

app = Flask(__name__)

REPLICA_ID = os.environ.get("REPLICA_ID", "catalog1")
PEER_CATALOG_URL = os.environ.get("PEER_CATALOG_URL")
FRONTEND_URL = os.environ.get("FRONTEND_URL")

write_lock = Lock()


# Send cache invalidation before database updates
def invalidate_cache(item_id):
    if FRONTEND_URL:
        response = requests.post(
            f"{FRONTEND_URL}/invalidate/{item_id}",
            timeout=5
        )
        response.raise_for_status()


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
        cursor = conn.execute(
            "SELECT id, title FROM books WHERE LOWER(topic) = LOWER(?)",
            (topic,)
        )
        books = cursor.fetchall()

    results = []

    for book in books:
        results.append({
            "id": book[0],
            "title": book[1]
        })

    return jsonify(results), 200


@app.route("/info/<int:item_id>", methods=["GET"])
def info(item_id):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute(
            "SELECT title, quantity, price FROM books WHERE id = ?",
            (item_id,)
        )
        book = cursor.fetchone()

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

    data = request.get_json(silent=True)

    if REPLICA_ID != "catalog2":
        return jsonify({"error": "Invalid replica"}), 403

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
            "UPDATE books SET quantity = ?, price = ? WHERE id = ?",
            (quantity, price, item_id)
        )

        if cursor.rowcount == 0:
            return jsonify({"error": "Book not found"}), 404

        conn.commit()

    return jsonify({
        "message": "Replication successful",
        "replica": REPLICA_ID
    }), 200


@app.route("/update/<int:item_id>", methods=["PUT"])
def update_book(item_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict) or len(data) != 1:
        return jsonify({"error": "Invalid request"}), 400

    if "quantity_delta" in data:

        delta = data["quantity_delta"]

        if type(delta) is not int or delta == 0:
            return jsonify({"error": "Invalid quantity change"}), 400

    elif "price" in data:

        new_price = data["price"]

        if type(new_price) not in (int, float) or not (
            0 <= new_price < float("inf")
        ):
            return jsonify({"error": "Invalid price"}), 400

    else:
        return jsonify({"error": "Unknown update field"}), 400

    # Forward write requests to the primary replica
    if REPLICA_ID == "catalog2":

        try:
            response = requests.put(
                f"{PEER_CATALOG_URL}/update/{item_id}",
                json=data,
                timeout=30
            )

            return jsonify(response.json()), response.status_code

        except requests.RequestException:
            return jsonify({
                "error": "Primary replica unavailable"
            }), 503

    # Serialize writes on the primary replica
    with write_lock:

        conn = sqlite3.connect(DB_PATH, timeout=10)

        try:
            conn.execute("BEGIN IMMEDIATE")

            book = conn.execute(
                "SELECT quantity, price FROM books WHERE id = ?",
                (item_id,)
            ).fetchone()

            if book is None:
                return jsonify({"error": "Book not found"}), 404

            quantity, price = book

            if "quantity_delta" in data:

                quantity += delta

                if quantity < 0:
                    return jsonify({"error": "Out of stock"}), 409

            else:
                price = new_price

            # Invalidate cached data before writing
            try:
                invalidate_cache(item_id)

            except requests.RequestException:

                conn.rollback()

                return jsonify({
                    "error": "Cache invalidation failed"
                }), 503

            conn.execute(
                "UPDATE books SET quantity = ?, price = ? WHERE id = ?",
                (quantity, price, item_id)
            )

            # Synchronize the second replica
            if PEER_CATALOG_URL:

                try:
                    response = requests.put(
                        f"{PEER_CATALOG_URL}/replicate/{item_id}",
                        json={
                            "quantity": quantity,
                            "price": price
                        },
                        timeout=5
                    )

                    response.raise_for_status()

                except requests.RequestException:

                    conn.rollback()

                    return jsonify({
                        "error": "Replication failed"
                    }), 503

            conn.commit()

        finally:
            conn.close()

    return jsonify({
        "message": "Book updated successfully",
        "id": item_id,
        "quantity": quantity,
        "price": price
    }), 200


if __name__ == "__main__":
    init_db()

    app.run(
        host="0.0.0.0",
        port=5001,
        debug=False,
        threaded=True
    )