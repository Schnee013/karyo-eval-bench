"""Check the actual locked conservation receipts and smoke ledger slices."""

from collections import Counter
import json
import unittest

from karyo_eval_bench._resources import benchmark_root
from karyo_eval_bench.ledger import BASELINE_DIR, RECEIPTS, receipt_digest, verify_smoke
from karyo_eval_bench.verify_gates import verify_receipt


class SmokeSliceTests(unittest.TestCase):
    def test_smoke_index_reconciles_ledgers_and_real_receipts(self):
        index = verify_smoke(benchmark_root())
        self.assertEqual(len(index["tseng_spreads"]), 20)
        self.assertEqual(len(index["remya_clusters"]), 50)
        self.assertEqual(Counter(row["stratum"] for row in index["tseng_spreads"]),
                         {"normal": 12, "numerical_abnormality": 4, "structural_abnormality": 4})

    def test_duplicate_real_object_cannot_pass(self):
        path = benchmark_root() / BASELINE_DIR / RECEIPTS
        with path.open(encoding="utf-8") as stream:
            receipt = next(r for r in map(json.loads, stream) if r["upstream_object_sha256"])
        original_hash = receipt_digest(receipt)
        receipt["upstream_object_sha256"].append(receipt["upstream_object_sha256"][0])
        self.assertNotEqual(receipt_digest(receipt), original_hash)
        self.assertIn("duplicate_upstream_object_sha256", verify_receipt(receipt).violations)
