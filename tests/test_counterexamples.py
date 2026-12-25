"""Counterexample regression tests for karyo-eval-bench conservation gates."""

from __future__ import annotations

import copy
import unittest

from karyo_eval_bench.verify_gates import (
    build_valid_46xy_fixture,
    make_synthetic_sha256,
    verify_crop_contract,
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


    def test_non_finite_or_negative_drift_fails_structure(self) -> None:
        for invalid in (float("nan"), float("inf"), -1.0, True, "2"):
            with self.subTest(invalid=invalid):
                receipt = build_valid_46xy_fixture()
                receipt["assigned_slots"][0]["arc_len_drift_pct"] = invalid
                self.assertFalse(verify_receipt(receipt).passed)

    def test_missing_field_and_extra_property_cannot_pass(self) -> None:
        receipt = build_valid_46xy_fixture()
        receipt.pop("upstream_object_sha256")
        receipt["upstream_objects"] = []
        self.assertFalse(verify_receipt(receipt).passed)

    def test_wrong_released_normal_still_requires_copy_vector(self) -> None:
        receipt = build_valid_46xy_fixture()
        receipt["assigned_slots"][-1]["homolog_class"] = "X"
        receipt["release_outcome"] = "released_incorrect"
        self.assertTrue(any(v.startswith("iscn_copy_vector_mismatch") for v in verify_receipt(receipt).violations))

    def test_indeterminate_non_normal_release_is_rejected(self) -> None:
        receipt = build_valid_46xy_fixture()
        receipt["iscn_2024_string"] = "46,?"
        receipt["release_outcome"] = "released_incorrect"
        self.assertIn("release_over_unresolved_evidence", verify_receipt(receipt).violations)


class CropCounterexampleTests(unittest.TestCase):
    def test_native_crop_budget_and_decision_requirements(self) -> None:
        crop = {"x": 0, "y": 0, "width": 20, "height": 25, "native_scale": True}
        contract = {
            "image_id": "public_fixture", "cluster_id": "cluster_01",
            "source_mask_sha256": make_synthetic_sha256("synthetic_crop"),
            "crop_calls": [crop] * 6,
            "decision": {"action": "Option_U", "review_flag_reason": "ambiguous overlap",
                         "pixel_anchor_bbox": [0, 0, 20, 25]},
        }
        self.assertTrue(verify_crop_contract(contract).passed)
        enlarged = {**contract, "crop_calls": [crop] * 7}
        self.assertFalse(verify_crop_contract(enlarged).passed)
        scaled = {**contract, "crop_calls": [{**crop, "native_scale": False}]}
        self.assertFalse(verify_crop_contract(scaled).passed)
        missing = {**contract, "decision": {"action": "validated_split"}}
        self.assertFalse(verify_crop_contract(missing).passed)


if __name__ == "__main__":
    unittest.main()
