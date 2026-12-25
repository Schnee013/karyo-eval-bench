"""Regression coverage for denominators, confidence bounds and ranking."""

import math
import unittest

from karyo_eval_bench._resources import benchmark_root
from karyo_eval_bench.ledger import (STATES, clopper_pearson, risk_coverage_aurc,
                                    state_counts, verify_ledgers)


class LedgerInvariantTests(unittest.TestCase):
    def test_counts_include_absent_states(self):
        self.assertEqual(state_counts([{"state": "abstained_to_review"}], 1), dict(zip(STATES, (0, 1, 0, 0))))

    def test_invalid_state_and_wrong_denominator_fail(self):
        for rows, total in (([{"state": "skipped"}], 1), ([{"state": STATES[0]}], 2)):
            with self.subTest(rows=rows, total=total), self.assertRaises(ValueError):
                state_counts(rows, total)

    def test_exact_clopper_pearson_edges_and_midpoint(self):
        self.assertIsNone(clopper_pearson(0, 0))
        lower, upper = clopper_pearson(0, 24)
        self.assertEqual(lower, 0)
        self.assertAlmostEqual(upper, 1 - 0.025 ** (1 / 24), places=13)
        lower, upper = clopper_pearson(24, 24)
        self.assertAlmostEqual(lower, 0.025 ** (1 / 24), places=13)
        self.assertEqual(upper, 1)
        lo, hi = clopper_pearson(5, 10)
        self.assertAlmostEqual(lo, 0.187086028447, places=11)
        self.assertAlmostEqual(hi, 0.812913971553, places=11)
        with self.assertRaises(ValueError):
            clopper_pearson(11, 10)

    def test_risk_coverage_ties_are_order_invariant(self):
        first = [(0.9, True), (0.9, False), (0.5, True)]
        self.assertAlmostEqual(risk_coverage_aurc(first), 4 / 9)
        self.assertEqual(risk_coverage_aurc(first), risk_coverage_aurc(first[::-1]))
        self.assertIsNone(risk_coverage_aurc([]))
        self.assertEqual(risk_coverage_aurc([(0.5, False)]), 1)
        with self.assertRaises(ValueError):
            risk_coverage_aurc([(math.inf, True)])

    def test_published_ledgers_reproduce_full_denominators(self):
        summary = verify_ledgers(benchmark_root())
        self.assertEqual(sum(summary["tseng"]["state_counts"].values()), 200)
        self.assertEqual(sum(summary["remya"]["state_counts"].values()), 500)
        self.assertEqual(summary["tseng"]["receipt_verified_count"], 200)
