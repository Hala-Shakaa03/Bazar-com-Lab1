
import os
import time
import threading
import requests

from flask import Flask, jsonify, request

try:
    from .database import (
        init_db,
        save_order,
        get_order_by_id,
        save_replica_order,
        get_pending_orders,
        mark_order_replicated
    )
    from .catalog_client import (
        get_book,
        decrease_stock,
        restore_stock
    )
except ImportError:
    from database import (
        init_db,
        save_order,
        get_order_by_id,
        save_replica_order,
        get_pending_orders,
        mark_order_replicated
    )
    from catalog_client import (
        get_book,
        decrease_stock,
        restore_stock
    )

app = Flask(__name__)

REPLICA_ID = os.getenv("REPLICA_ID", "order1")
PEER_ORDER_URL = os.getenv("PEER_ORDER_URL", "").rstrip("/")

init_db()


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "service": "order",
        "replica_id": REPLICA_ID,
        "status": "running"
    }), 200


def replicate_to_peer(order_data):
    if not PEER_ORDER_URL:
        app.logger.warning("PEER_ORDER_URL is not configured")
        return False

    for attempt in range(2):
        try:
            response = requests.post(
                f"{PEER_ORDER_URL}/internal/replicate-order",
                json=order_data,
                timeout=(2, 8)
            )

            response.raise_for_status()
            result = response.json()

            if result.get("replication_key") != order_data["replication_key"]:
                raise ValueError("Replication key mismatch")

            return True

        except (requests.exceptions.RequestException, ValueError) as error:
            app.logger.warning(
                "Replication attempt %s failed: %s",
                attempt + 1,
                error
            )

    return False


def confirm_replication(order_data):
    if not order_data:
        return False

    if not replicate_to_peer(order_data):
        return False

    try:
        mark_order_replicated(order_data["replication_key"])
    except Exception:
        app.logger.exception(
            "Peer confirmed replication, but pending record was not cleared"
        )

    return True


def retry_pending_orders():
    pending = get_pending_orders()
    successful = 0

    for order_data in pending:
        if confirm_replication(order_data):
            successful += 1

    return {
        "pending_checked": len(pending),
        "replicated": successful
    }


def replication_worker():
    while True:
        time.sleep(10)

        try:
            result = retry_pending_orders()

            if result["pending_checked"]:
                app.logger.info(
                    "Retry checked %s pending orders; %s confirmed",
                    result["pending_checked"],
                    result["replicated"]
                )

        except Exception:
            app.logger.exception("Background replication retry failed")


@app.route("/internal/replicate-order", methods=["POST"])
def receive_replication():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Invalid replication data"
        }), 400

    try:
        inserted = save_replica_order(data)

    except ValueError as error:
        if str(error) == "Conflicting replicated order":
            return jsonify({"error": str(error)}), 409

        return jsonify({"error": str(error)}), 400

    except Exception:
        app.logger.exception("Failed to save replicated order")
        return jsonify({
            "error": "Replication database failure"
        }), 500

    return jsonify({
        "message": (
            "Order replicated"
            if inserted
            else "Order already replicated"
        ),
        "replication_key": data["replication_key"],
        "replica_id": REPLICA_ID
    }), 201 if inserted else 200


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

    replicated = False

    try:
        order_data = get_order_by_id(order_id)
        replicated = confirm_replication(order_data)

    except Exception:
        app.logger.exception(
            "Order saved locally; replication confirmation failed"
        )

    if not replicated:
        app.logger.warning(
            "Order %s remains pending replication",
            order_id
        )

    print(f"bought book {book['title']}", flush=True)

    response_data = {
        "message": "Purchase successful",
        "order_id": order_id,
        "book_id": book_id,
        "quantity": quantity,
        "status": "success",
        "replicated": replicated
    }

    if not replicated:
        response_data["warning"] = (
            "Order saved locally; peer replication pending"
        )

    return jsonify(response_data), 201


if __name__ == "__main__":
    worker = threading.Thread(
        target=replication_worker,
        daemon=True
    )
    worker.start()

    app.run(
        host="0.0.0.0",
        port=5002,
        debug=False,
        threaded=True
    )
