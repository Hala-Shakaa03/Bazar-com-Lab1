
from flask import Flask, jsonify, request

try:
    from .database import init_db, save_order
    from .catalog_client import get_book, decrease_stock, restore_stock
except ImportError:
    from database import init_db, save_order
    from catalog_client import get_book, decrease_stock, restore_stock

app = Flask(__name__)

init_db()


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "service": "order",
        "status": "running"
    }), 200


@app.route("/purchase/<int:book_id>", methods=["POST"])
def purchase(book_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Request body must be a JSON object"
        }), 400

    quantity = data.get("quantity", 1)

    if type(quantity) is not int or quantity <= 0:
        return jsonify({
            "error": "Quantity must be a positive integer"
        }), 400

    book = get_book(book_id)

    if book is None:
        return jsonify({
            "error": "Book not found or Catalog unavailable"
        }), 503

    result = decrease_stock(book_id, quantity)

    if not result["success"]:
        error = result["error"]

        if error == "Insufficient stock":
            return jsonify({"error": error}), 409

        return jsonify({"error": error}), 503

    try:
        order_id = save_order(book_id, quantity)

    except Exception:
        app.logger.exception("Failed to save order")

        restored = restore_stock(book_id, quantity)

        if not restored:
            app.logger.error(
                "CRITICAL: Stock restoration failed for book %s",
                book_id
            )

        return jsonify({
            "error": "Failed to save order",
            "stock_restored": restored
        }), 500
    print(f"bought book {book['title']}", flush=True)

    return jsonify({
        
        "message": "Purchase successful",
        "order_id": order_id,
        "book_id": book_id,
        "quantity": quantity,
        "status": "success"
    }), 201


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002, debug=True)
