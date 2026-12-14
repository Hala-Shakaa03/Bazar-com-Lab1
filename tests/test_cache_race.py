
import sys
from pathlib import Path
from threading import Event
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "frontend")
)

import app as frontend

frontend.app.testing = True
frontend.cache.clear()
frontend.update_in_progress.clear()
frontend.cache_versions.clear()

started = Event()
release = Event()


def slow_catalog_response(*args, **kwargs):
    started.set()

    if not release.wait(timeout=10):
        raise RuntimeError("Test timed out")

    response = Mock()
    response.status_code = 200
    response.json.return_value = {
        "title": "Test Book",
        "quantity": 5,
        "price": 50
    }
    return response


def test_stale_read():
    with patch.object(
        frontend.requests,
        "get",
        side_effect=slow_catalog_response
    ):
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                lambda: frontend.app.test_client().get("/info/5")
            )

            try:
                assert started.wait(timeout=5)

                client = frontend.app.test_client()

                invalidation = client.post("/invalidate/5")
                assert invalidation.status_code == 200

                complete = client.post("/invalidate/5/complete")
                assert complete.status_code == 200

            finally:
                release.set()

            result = future.result(timeout=10)

    assert result.status_code == 503
    assert 5 not in frontend.cache

    print("Stale Data Protection test PASSED")


if __name__ == "__main__":
    test_stale_read()
