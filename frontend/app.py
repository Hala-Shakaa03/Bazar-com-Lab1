
import os
import requests
from flask import Flask, jsonify, request

app = Flask(__name__)

CATALOG_URL = os.getenv("CATALOG_URL", "http://127.0.0.1:5001")
ORDER_URL = os.getenv("ORDER_URL", "http://127.0.0.1:5002")


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "service": "frontend",
        "status": "running"
    }), 200


def forward_request(service_url, path, method="GET", data=None):
    try:
        response = requests.request(
            method,
            f"{service_url}{path}",
            json=data,
            timeout=5
        )
        return (
            response.content,
            response.status_code,
            {"Content-Type": response.headers.get(
                "Content-Type", "application/json"
            )}
        )
    except requests.exceptions.RequestException:
        return jsonify({
            "error": "Backend service unavailable"
        }), 503


@app.route("/search/<path:topic>", methods=["GET"])
def search(topic):
    return forward_request(
        CATALOG_URL,
        f"/search/{requests.utils.quote(topic, safe='')}"
    )


@app.route("/info/<int:book_id>", methods=["GET"])
def info(book_id):
    return forward_request(
        CATALOG_URL,
        f"/info/{book_id}"
    )


@app.route("/purchase/<int:book_id>", methods=["POST"])
def purchase(book_id):
    data = request.get_json(silent=True)

    if data is None:
        data = {}

    return forward_request(
        ORDER_URL,
        f"/purchase/{book_id}",
        method="POST",
        data=data
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
