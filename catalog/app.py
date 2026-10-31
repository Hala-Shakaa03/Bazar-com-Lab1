from flask import Flask, jsonify, request
from database import init_db, DB_PATH
import sqlite3

app = Flask(__name__)


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "service": "catalog",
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

        if type(new_price) not in (int, float) or not (0 <= new_price < float("inf")):
            return jsonify({"error": "Invalid price"}), 400

    else:
        return jsonify({"error": "Unknown update field"}), 400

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

            conn.execute(
                "UPDATE books SET quantity = ? WHERE id = ?",
                (quantity, item_id)
            )

        else:
            price = new_price

            conn.execute(
                "UPDATE books SET price = ? WHERE id = ?",
                (price, item_id)
            )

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
    app.run(host="0.0.0.0", port=5001, debug=True)
