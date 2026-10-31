
import unittest
from unittest.mock import patch
from order.app import app


class TestPurchase(unittest.TestCase):

    def setUp(self):
        self.client = app.test_client()

    def test_successful_purchase(self):
        with patch("order.app.get_book", return_value={"id": 1, "stock": 5}), \
             patch("order.app.decrease_stock", return_value={"success": True}), \
             patch("order.app.save_order", return_value=123):

            response = self.client.post(
                "/purchase/1",
                json={"quantity": 2}
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json["order_id"], 123)
        self.assertEqual(response.json["quantity"], 2)

    def test_invalid_quantity(self):
        response = self.client.post(
            "/purchase/1",
            json={"quantity": 0}
        )

        self.assertEqual(response.status_code, 400)

    def test_insufficient_stock(self):
        with patch("order.app.get_book", return_value={"id": 1, "stock": 1}), \
             patch("order.app.decrease_stock", return_value={
                 "success": False,
                 "error": "Insufficient stock"
             }):

            response = self.client.post(
                "/purchase/1",
                json={"quantity": 5}
            )

        self.assertEqual(response.status_code, 409)

    def test_catalog_unavailable(self):
        with patch("order.app.get_book", return_value=None):

            response = self.client.post(
                "/purchase/1",
                json={"quantity": 1}
            )

        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
