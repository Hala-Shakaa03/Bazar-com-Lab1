
import os
import requests
from threading import Lock
from flask import Flask, jsonify, request

app = Flask(__name__)


def get_urls(env_name, fallback):
    value = os.getenv(env_name, fallback)

    urls = [
        url.strip().rstrip("/")
        for url in value.split(",")
        if url.strip()
    ]

    return urls if urls else [fallback.rstrip("/")]


CATALOG_URL = os.getenv(
    "CATALOG_URL", "http://127.0.0.1:5001"
)

ORDER_URL = os.getenv(
    "ORDER_URL", "http://127.0.0.1:5002"
)

CATALOG_URLS = get_urls("CATALOG_URLS", CATALOG_URL)
ORDER_URLS = get_urls("ORDER_URLS", ORDER_URL)

# In-memory cache
cache = {}
cache_lock = Lock()

# Prevent caching stale information during updates
update_in_progress = set()
cache_versions = {}

# Round Robin load balancing
balance_lock = Lock()
catalog_index = 0
order_index = 0


def choose_backend(service):
    global catalog_index, order_index

    with balance_lock:
        if service == "catalog":
            url = CATALOG_URLS[
                catalog_index % len(CATALOG_URLS)
            ]
            catalog_index += 1
            return url

        if service == "order":
            url = ORDER_URLS[
                order_index % len(ORDER_URLS)
            ]
            order_index += 1
            return url

    raise ValueError("Unknown service")


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "service": "frontend",
        "status": "running",
        "catalog_replicas": len(CATALOG_URLS),
        "order_replicas": len(ORDER_URLS)
    }), 200


@app.route("/invalidate/<int:book_id>", methods=["POST"])
def invalidate_cache(book_id):
    with cache_lock:
        removed = book_id in cache
        cache.pop(book_id, None)

        update_in_progress.add(book_id)

        cache_versions[book_id] = (
            cache_versions.get(book_id, 0) + 1
        )

    return jsonify({
        "message": "Cache invalidated",
        "book_id": book_id,
        "removed": removed,
        "update_in_progress": True
    }), 200


@app.route(
    "/invalidate/<int:book_id>/complete",
    methods=["POST"]
)
def complete_invalidation(book_id):
    with cache_lock:
        cache.pop(book_id, None)

        cache_versions[book_id] = (
            cache_versions.get(book_id, 0) + 1
        )

        update_in_progress.discard(book_id)

    return jsonify({
        "message": "Cache invalidation completed",
        "book_id": book_id
    }), 200


def forward_request(service_url, path, method="GET", data=None):
    timeout = (3, 30) if method == "POST" else (3, 10)

    try:
        response = requests.request(
            method,
            f"{service_url}{path}",
            json=data,
            timeout=timeout
        )

        return (
            response.content,
            response.status_code,
            {
                "Content-Type": response.headers.get(
                    "Content-Type", "application/json"
                ),
                "X-Backend-Replica": service_url
            }
        )

    except requests.exceptions.RequestException:
        return jsonify({
            "error": "Backend service unavailable"
        }), 503


@app.route("/search/<path:topic>", methods=["GET"])
def search(topic):
    backend = choose_backend("catalog")

    return forward_request(
        backend,
        f"/search/{requests.utils.quote(topic, safe='')}"
    )


@app.route("/info/<int:book_id>", methods=["GET"])
def info(book_id):

    # Check cache first
    with cache_lock:
        if book_id in update_in_progress:
            return jsonify({
                "error": "Book update in progress"
            }), 503

        if book_id in cache:
            return jsonify(cache[book_id]), 200, {
                "X-Cache": "HIT"
            }

        version = cache_versions.get(book_id, 0)

    # Cache MISS: choose a Catalog replica
    backend = choose_backend("catalog")

    try:
        response = requests.get(
            f"{backend}/info/{book_id}",
            timeout=(3, 10)
        )

    except requests.exceptions.RequestException:
        return jsonify({
            "error": "Catalog service unavailable"
        }), 503

    if response.status_code != 200:
        return (
            response.content,
            response.status_code,
            {
                "Content-Type": response.headers.get(
                    "Content-Type", "application/json"
                ),
                "X-Cache": "MISS"
            }
        )

    try:
        book_data = response.json()

        if not isinstance(book_data, dict):
            raise ValueError("Invalid book data")

    except ValueError:
        return jsonify({
            "error": "Invalid Catalog response"
        }), 502

    with cache_lock:

        # Invalidation may have happened during the GET
        if (
            book_id in update_in_progress
            or cache_versions.get(book_id, 0) != version
        ):
            return jsonify({
                "error": "Book data changed; retry request"
            }), 503

        cache[book_id] = book_data

    return jsonify(book_data), 200, {
        "X-Cache": "MISS",
        "X-Backend-Replica": backend
    }


@app.route("/purchase/<int:book_id>", methods=["POST"])
def purchase(book_id):
    data = request.get_json(silent=True)

    if data is None:
        data = {}

    backend = choose_backend("order")

    return forward_request(
        backend,
        f"/purchase/{book_id}",
        method="POST",
        data=data
    )


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False,
        threaded=True
    )
