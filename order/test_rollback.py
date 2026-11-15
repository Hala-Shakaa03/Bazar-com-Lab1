
from unittest.mock import patch
import app


def test_rollback():
    app.app.testing = True
    client = app.app.test_client()

    with patch.object(app, "get_book", return_value={
        "title": "RPCs for Noobs.",
        "quantity": 5,
        "price": 50
    }), patch.object(
        app,
        "decrease_stock",
        return_value={"success": True}
    ), patch.object(
        app,
        "save_order",
        side_effect=Exception("Simulated database failure")
    ), patch.object(
        app,
        "restore_stock",
        return_value=True
    ) as restore_mock:

        response = client.post(
            "/purchase/2",
            json={"quantity": 1}
        )

        assert response.status_code == 500
        assert response.get_json() == {
            "error": "Failed to save order",
            "stock_restored": True
        }

        restore_mock.assert_called_once_with(2, 1)

    print("Rollback test PASSED")


def test_restore_failure():
    client = app.app.test_client()

    with patch.object(
        app, "get_book",
        return_value={"title": "Test Book", "quantity": 5, "price": 50}
    ), patch.object(
        app, "decrease_stock",
        return_value={"success": True}
    ), patch.object(
        app, "save_order",
        side_effect=Exception("Simulated database failure")
    ), patch.object(
        app, "restore_stock",
        return_value=False
    ) as restore_mock:

        response = client.post(
            "/purchase/2",
            json={"quantity": 1}
        )

        assert response.status_code == 500
        assert response.get_json() == {
            "error": "Failed to save order",
            "stock_restored": False
        }

        restore_mock.assert_called_once_with(2, 1)

    print("Restore failure test PASSED")

if __name__ == "__main__":
    test_rollback()
    test_restore_failure()
