import os
import sys
import unittest
from typing import ClassVar

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import verify_receipts as v

TX = "0x" + "ab" * 32


def fake(receipt, ts=1_766_600_000):  # 2025-12-24
    def call(url, method, params):
        if method == "eth_getTransactionReceipt":
            return {"result": receipt}
        return {"result": {"timestamp": hex(ts)}}
    return call


class Receipts(unittest.TestCase):
    ok: ClassVar = {"status": "0x1", "blockNumber": "0x10"}

    def test_confirmed(self):
        self.assertEqual(v.verify_payment("base", TX, "2026-12-25", fake(self.ok))["status"], "confirmed")

    def test_not_found(self):
        self.assertEqual(v.verify_payment("base", TX, "2026-12-25", fake(None))["status"], "not-found")

    def test_failed_transaction(self):
        self.assertEqual(v.verify_payment("base", TX, "2026-12-25", fake({"status": "0x0", "blockNumber": "0x10"}))["status"], "failed-tx")

    def test_mined_after_the_review_date(self):
        self.assertEqual(v.verify_payment("base", TX, "2025-12-01", fake(self.ok))["status"], "after-review")

    def test_unsupported_network(self):
        self.assertEqual(v.verify_payment("solana", TX, "2026-12-25", fake(self.ok))["status"], "unsupported-network")

    def test_unreachable_is_never_confirmed(self):
        def boom(*a):
            raise OSError("down")
        self.assertEqual(v.verify_payment("base", TX, "2026-12-25", boom)["status"], "unreachable")


if __name__ == "__main__":
    unittest.main()
