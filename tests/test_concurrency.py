
import json
import threading
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor

URL = "http://127.0.0.1:5000/purchase/3"
REQUESTS = 8

barrier = threading.Barrier(REQUESTS)


def buy_book(_):
    data = json.dumps({"quantity": 1}).encode()

    req = urllib.request.Request(
        URL,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    barrier.wait(timeout=10)

    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return response.status

    except urllib.error.HTTPError as error:
        return error.code


with ThreadPoolExecutor(max_workers=REQUESTS) as pool:
    results = list(pool.map(buy_book, range(REQUESTS)))

print("HTTP statuses:", results)
print("Successful purchases:", results.count(201))
print("Rejected purchases:", results.count(409))
