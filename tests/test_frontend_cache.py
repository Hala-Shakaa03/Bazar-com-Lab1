
import sys
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "frontend")
)

import app as frontend


def make_response(quantity):
    response = Mock()
    response.status_code = 200
    response.json.return_value = {
        "title": "Test Book",
        "quantity": quantity,
        "price": 50
    }
    return response


def test_cache():
    frontend.app.testing = True

    frontend.cache.clear()
    frontend.update_in_progress.clear()
    frontend.cache_versions.clear()

    client = frontend.app.test_client()

    with patch.object(
        frontend.requests,
        "get",
        return_value=make_response(5)
    ) as catalog_request:

        # Test 1: Cache MISS
        first = client.get("/info/5")

        assert first.status_code == 200
        assert first.headers["X-Cache"] == "MISS"
        assert first.get_json()["quantity"] == 5

        print("Cache MISS test PASSED")

        # Test 2: Cache HIT
        second = client.get("/info/5")

        assert second.status_code == 200
        assert second.headers["X-Cache"] == "HIT"
        assert catalog_request.call_count == 1

        print("Cache HIT test PASSED")

        # Test 3: Invalidation
        invalidation = client.post("/invalidate/5")

        assert invalidation.status_code == 200
        assert 5 not in frontend.cache
        assert 5 in frontend.update_in_progress

        blocked = client.get("/info/5")
        assert blocked.status_code == 503

        print("Cache Invalidation test PASSED")

        # Test 4: Complete update and refresh
        complete = client.post("/invalidate/5/complete")

        assert complete.status_code == 200

        catalog_request.return_value = make_response(4)

        refreshed = client.get("/info/5")

        assert refreshed.status_code == 200
        assert refreshed.headers["X-Cache"] == "MISS"
        assert refreshed.get_json()["quantity"] == 4
        assert catalog_request.call_count == 2

        print("Cache Refresh test PASSED")

    print("All frontend cache tests PASSED")


if __name__ == "__main__":
    test_cache()
