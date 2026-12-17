
import os
import requests

CATALOG_URL = os.getenv(
    "CATALOG_URL",
    "http://127.0.0.1:5001"
)


def get_book(book_id):
    try:
        response = requests.get(
            f"{CATALOG_URL}/info/{book_id}",
            timeout=5
        )
        response.raise_for_status()
        return response.json()

    except requests.exceptions.RequestException as error:
        print(f"Catalog request failed: {error}")
        return None

    except ValueError:
        print("Catalog returned invalid JSON")
        return None


def decrease_stock(book_id, quantity=1):
    if type(quantity) is not int or quantity <= 0:
        raise ValueError("Quantity must be positive")

    try:
        response = requests.put(
            f"{CATALOG_URL}/update/{book_id}",
            json={"quantity_delta": -quantity},
            timeout=(3, 30)
        )

        if response.status_code == 409:
            return {
                "success": False,
                "error": "Insufficient stock"
            }

        response.raise_for_status()

        return {
            "success": True,
            "data": response.json()
        }

    except requests.exceptions.RequestException as error:
        print(f"Stock update failed: {error}")
        return {
            "success": False,
            "error": "Catalog service unavailable or update failed"
        }

    except ValueError:
        return {
            "success": False,
            "error": "Invalid response from Catalog"
        }


def restore_stock(book_id, quantity=1):
    if type(quantity) is not int or quantity <= 0:
        raise ValueError("Quantity must be positive")

    try:
        response = requests.put(
            f"{CATALOG_URL}/update/{book_id}",
            json={"quantity_delta": quantity},
            timeout=(3, 30)
        )

        response.raise_for_status()
        return True

    except requests.exceptions.RequestException as error:
        print(f"Stock restoration failed: {error}")
        return False
