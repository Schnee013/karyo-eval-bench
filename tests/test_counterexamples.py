"""Counterexample regression tests for karyo-eval-bench conservation gates."""

from __future__ import annotations

import copy
import unittest

from karyo_eval_bench.verify_gates import (
    build_valid_46xy_fixture,
    make_synthetic_sha256,
    verify_receipt,
)


class ConservationCounterexampleTests(unittest.TestCase):
    def test_valid_normal_46xy_passes_all_gates(self) -> None:
        receipt = build_valid_46xy_fixture()
        result = verify_receipt(receipt)
        self.assertTrue(result.passed, msg=f"Unexpected violations: {result.violations}")

    def test_silent_object_dropout_fails_sha256_bijection(self) -> None:
        receipt = build_valid_46xy_fixture()
        receipt["upstream_object_sha256"].append(make_synthetic_sha256("unattributed_grey_obj_47"))
        result = verify_receipt(receipt)
        self.assertFalse(result.passed)
        self.assertTrue(any(v.startswith("dropped_upstream_objects:") for v in result.violations))

    def test_miss_plus_fragment_count_cancellation_blocks_false_normal(self) -> None:
        """45 assigned normal chromosomes + 1 unassigned extra fragment = 46 total objects must NEVER release as 46,XY."""
        receipt = build_valid_46xy_fixture()
        dropped_slot = receipt["assigned_slots"].pop()
        receipt["missing_slot_dummies"].append(f"missing_chr{dropped_slot['homolog_class']}")
        receipt["unassigned_anomaly_dummies"].append(
            {
                "object_sha256": dropped_slot["object_sha256"],
                "reason": "unassigned_acentric_fragment",
            }
        )
        result = verify_receipt(receipt)
        self.assertFalse(result.passed)
        self.assertTrue(any("iscn_copy_vector_mismatch" in v for v in result.violations))
        self.assertTrue(any("false_normal_over_missing_slots" in v for v in result.violations))
        self.assertTrue(any("false_normal_over_unassigned_anomalies" in v for v in result.violations))

    def test_unresolved_option_u_review_flag_blocks_unqualified_normal(self) -> None:
        receipt = build_valid_46xy_fixture()
        receipt["unresolved_review_flags"].append("cluster_04:Option_U_ambiguous_crossing")
        result = verify_receipt(receipt)
        self.assertFalse(result.passed)
        self.assertTrue(any("false_normal_over_unresolved_review_flags" in v for v in result.violations))

    def test_unreverted_centerline_straightening_drift_fails_geometry_gate(self) -> None:
        receipt = copy.deepcopy(build_valid_46xy_fixture())
        receipt["assigned_slots"][0]["arc_len_drift_pct"] = 2.45
        receipt["assigned_slots"][0]["view_mode"] = "straightened_centerline"
        result = verify_receipt(receipt)
        self.assertFalse(result.passed)
        self.assertTrue(any("unreverted_centerline_drift" in v for v in result.violations))

        receipt["assigned_slots"][0]["view_mode"] = "rigid_fallback"
        reverted_result = verify_receipt(receipt)
        self.assertTrue(reverted_result.passed)

    def test_near_tied_bipartite_costs_require_retained_secondary_hypothesis(self) -> None:
        receipt = build_valid_46xy_fixture()
        receipt["best_cost"] = 12.4000000
        receipt["second_best_cost"] = 12.4000004
        receipt["near_tied_hypotheses"] = ["H0_only"]
        result = verify_receipt(receipt, near_tie_epsilon=1e-6)
        self.assertFalse(result.passed)
        self.assertTrue(any("dropped_near_tied_hypothesis" in v for v in result.violations))


if __name__ == "__main__":
    unittest.main()
