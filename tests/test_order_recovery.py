
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "order"))


def test_order_recovery():
    with tempfile.TemporaryDirectory() as temp_dir:
        test_db = str(Path(temp_dir) / "test_orders.db")

        with patch.dict(os.environ, {
            "ORDER_DB_PATH": test_db,
            "REPLICA_ID": "order1"
        }):
            import database
            import app as order_app

            # Test 1: Save an order and create pending replication
            order_id = database.save_order(2, 1)
            pending = database.get_pending_orders()

            assert len(pending) == 1
            assert pending[0]["order_id"] == order_id

            print("Persistent Queue Creation PASSED")

            # Test 2: Simulate peer replication failure
            with patch.object(
                order_app,
                "replicate_to_peer",
                return_value=False
            ):
                result = order_app.retry_pending_orders()

                assert result["pending_checked"] == 1
                assert result["replicated"] == 0
                assert len(database.get_pending_orders()) == 1

            print("Replication Failure Handling PASSED")

            # Test 3: Verify pending entry is stored in SQLite
            conn = database.get_connection()

            pending_count = conn.execute(
                "SELECT COUNT(*) FROM pending_replications"
            ).fetchone()[0]

            conn.close()

            assert pending_count == 1

            print("Persistent Queue Storage PASSED")

            # Test 4: Simulate successful retry
            with patch.object(
                order_app,
                "replicate_to_peer",
                return_value=True
            ):
                result = order_app.retry_pending_orders()

                assert result["pending_checked"] == 1
                assert result["replicated"] == 1

            assert len(database.get_pending_orders()) == 0

            print("Automatic Retry Logic PASSED")

            # Test 5: Verify the original order was preserved
            order = database.get_order_by_id(order_id)

            assert order is not None
            assert order["book_id"] == 2
            assert order["quantity"] == 1

            print("Order Data Preservation PASSED")

    print("All Order Recovery Tests PASSED")


if __name__ == "__main__":
    test_order_recovery()
