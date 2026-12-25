"""Reference deterministic release-gate verifier for karyo-eval-bench."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import math
import re
from functools import lru_cache
from typing import Any, Mapping, Sequence

from ._resources import benchmark_root
from ._schema import schema_violations

AUTOSOMES: tuple[str, ...] = tuple(str(i) for i in range(1, 23))
VALID_CLASSES: frozenset[str] = frozenset((*AUTOSOMES, "X", "Y"))
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
SCOPED_NORMAL_ISCN_RE = re.compile(r"^46,(XX|XY)$")

MAX_ARC_LEN_DRIFT_PCT = 2.0
MAX_MEDIAN_WIDTH_DRIFT_PCT = 3.0
MAX_CENTROMERE_INDEX_DRIFT_PP = 1.0


@dataclass(frozen=True)
class GateCheckResult:
    passed: bool
    violations: tuple[str, ...]


def make_synthetic_sha256(seed_token: str) -> str:
    return hashlib.sha256(seed_token.encode("utf-8")).hexdigest()


def verify_sha256_bijection(
    upstream_ids: Sequence[str],
    assigned_ids: Sequence[str],
    unassigned_anomaly_ids: Sequence[str],
) -> GateCheckResult:
    """Enforce strict 1-to-1 SHA-256 object bijection from upstream masks to solver outputs."""
    violations: list[str] = []

    for label, seq in (
        ("upstream", upstream_ids),
        ("assigned", assigned_ids),
        ("unassigned_anomaly", unassigned_anomaly_ids),
    ):
        for oid in seq:
            if not isinstance(oid, str) or not SHA256_RE.fullmatch(oid):
                violations.append(f"invalid_sha256_format:{label}:{oid}")

    if len(set(upstream_ids)) != len(upstream_ids):
        violations.append("duplicate_upstream_object_sha256")

    downstream_all = list(assigned_ids) + list(unassigned_anomaly_ids)
    downstream_counts = Counter(downstream_all)
    duplicates = sorted(k for k, v in downstream_counts.items() if v > 1)
    if duplicates:
        violations.append(f"duplicate_downstream_object_sha256:{','.join(duplicates)}")

    upstream_set = set(upstream_ids)
    downstream_set = set(downstream_all)

    dropped = sorted(upstream_set - downstream_set)
    if dropped:
        violations.append(f"dropped_upstream_objects:{len(dropped)}")

    phantom = sorted(downstream_set - upstream_set)
    if phantom:
        violations.append(f"phantom_downstream_objects:{len(phantom)}")

    return GateCheckResult(passed=not violations, violations=tuple(violations))


def verify_centerline_geometry(assigned_slots: Sequence[Mapping[str, Any]]) -> GateCheckResult:
    """Require rigid-view fallback whenever centerline straightening exceeds geometric drift bounds."""
    violations: list[str] = []
    for slot in assigned_slots:
        oid = str(slot.get("object_sha256", "<unknown>"))[:12]
        view_mode = slot.get("view_mode")
        arc_drift = float(slot.get("arc_len_drift_pct", 0.0))
        width_drift = float(slot.get("median_width_drift_pct", 0.0))
        ci_drift = float(slot.get("ci_drift_pp", 0.0))

        exceeded = (
            arc_drift > MAX_ARC_LEN_DRIFT_PCT
            or width_drift > MAX_MEDIAN_WIDTH_DRIFT_PCT
            or ci_drift > MAX_CENTROMERE_INDEX_DRIFT_PP
        )
        if exceeded and view_mode != "rigid_fallback":
            violations.append(
                f"unreverted_centerline_drift:{oid}:arc={arc_drift:.2f}%,width={width_drift:.2f}%,ci={ci_drift:.2f}pp"
            )
    return GateCheckResult(passed=not violations, violations=tuple(violations))


def _expected_normal_copy_vector(sex_chromosomes: str) -> dict[str, int]:
    vec = {chrom: 2 for chrom in AUTOSOMES}
    if sex_chromosomes == "XX":
        vec["X"] = 2
        vec["Y"] = 0
    elif sex_chromosomes == "XY":
        vec["X"] = 1
        vec["Y"] = 1
    else:
        raise ValueError(f"Unsupported normal sex complement: {sex_chromosomes}")
    return vec


def verify_augmented_conservation_and_iscn(
    receipt: Mapping[str, Any],
    near_tie_epsilon: float = 1e-6,
) -> GateCheckResult:
    """Block false-normal releases and enforce near-tie hypothesis retention."""
    violations: list[str] = []

    assigned_slots = receipt.get("assigned_slots", [])
    missing_dummies = receipt.get("missing_slot_dummies", [])
    anomaly_dummies = receipt.get("unassigned_anomaly_dummies", [])
    review_flags = receipt.get("unresolved_review_flags", [])
    iscn_str = str(receipt.get("iscn_2024_string", "")).strip()
    outcome = str(receipt.get("release_outcome", "")).strip()

    best_cost = float(receipt.get("best_cost", 0.0))
    second_best = receipt.get("second_best_cost")
    near_ties = receipt.get("near_tied_hypotheses", [])

    if second_best is not None:
        delta = float(second_best) - best_cost
        if delta < -1e-12:
            violations.append("invalid_cost_ordering:second_best_below_best")
        elif delta <= near_tie_epsilon and len(near_ties) < 2:
            violations.append(f"dropped_near_tied_hypothesis:delta={delta:.3e}")

    observed_counts: dict[str, int] = {c: 0 for c in VALID_CLASSES}
    for slot in assigned_slots:
        h_cls = str(slot.get("homolog_class", ""))
        if h_cls not in VALID_CLASSES:
            violations.append(f"invalid_homolog_class:{h_cls}")
        else:
            observed_counts[h_cls] += 1

    if len(set(near_ties)) != len(near_ties):
        violations.append("duplicate_near_tied_hypotheses")
    if len(set(missing_dummies)) != len(missing_dummies):
        violations.append("duplicate_missing_slot_dummies")
    if outcome == "abstained_to_review" and not (missing_dummies or anomaly_dummies or review_flags or "?" in iscn_str):
        violations.append("abstention_without_review_evidence")
    releases = {"released_unqualified_normal", "released_correct", "released_incorrect"}
    if outcome in releases and (missing_dummies or anomaly_dummies or review_flags or "?" in iscn_str):
        violations.append("release_over_unresolved_evidence")

    normal_match = SCOPED_NORMAL_ISCN_RE.fullmatch(iscn_str)
    is_unqualified_normal_release = outcome == "released_unqualified_normal" or (
        outcome in releases and normal_match is not None
    )

    if is_unqualified_normal_release:
        if normal_match is None:
            violations.append(f"unqualified_normal_with_non_normal_iscn:{iscn_str}")
        else:
            expected_vec = _expected_normal_copy_vector(normal_match.group(1))
            mismatched = [
                f"chr{c}:{observed_counts[c]}!={expected_vec[c]}"
                for c in (*AUTOSOMES, "X", "Y")
                if observed_counts[c] != expected_vec[c]
            ]
            if mismatched:
                violations.append(f"iscn_copy_vector_mismatch:{','.join(mismatched[:5])}")

        if missing_dummies:
            violations.append(f"false_normal_over_missing_slots:{len(missing_dummies)}")
        if anomaly_dummies:
            violations.append(f"false_normal_over_unassigned_anomalies:{len(anomaly_dummies)}")
        if review_flags:
            violations.append(f"false_normal_over_unresolved_review_flags:{len(review_flags)}")

    return GateCheckResult(passed=not violations, violations=tuple(violations))


@lru_cache(maxsize=2)
def _load_schema(name):
    path = benchmark_root() / "schemas" / name
    return json.loads(path.read_text(encoding="utf-8"))


def _structure(document, schema):
    if not isinstance(document, Mapping):
        return ("schema_type:$:object",)
    return tuple(schema_violations(dict(document), _load_schema(schema)))


def verify_crop_contract(document: Mapping[str, Any]) -> GateCheckResult:
    """Validate the native crop budget and decision-specific required fields."""
    violations = _structure(document, "vision_arbiter_contract.schema.json")
    return GateCheckResult(not violations, violations)


def verify_receipt(
    receipt: Mapping[str, Any],
    near_tie_epsilon: float = 1e-6,
) -> GateCheckResult:
    """Run all deterministic conservation, geometry, and ISCN release gates on one spread receipt."""
    if not math.isfinite(near_tie_epsilon) or near_tie_epsilon < 0:
        return GateCheckResult(False, ("invalid_near_tie_epsilon",))
    structural = _structure(receipt, "conservation_receipt.schema.json")
    if structural:
        return GateCheckResult(False, structural)
    upstream_ids = [str(x) for x in receipt.get("upstream_object_sha256", [])]
    assigned_slots = list(receipt.get("assigned_slots", []))
    assigned_ids = [str(s.get("object_sha256", "")) for s in assigned_slots]
    anomaly_ids = [
        str(a.get("object_sha256", ""))
        for a in receipt.get("unassigned_anomaly_dummies", [])
    ]

    r_bij = verify_sha256_bijection(upstream_ids, assigned_ids, anomaly_ids)
    r_geo = verify_centerline_geometry(assigned_slots)
    r_con = verify_augmented_conservation_and_iscn(receipt, near_tie_epsilon=near_tie_epsilon)

    all_violations = (*r_bij.violations, *r_geo.violations, *r_con.violations)
    return GateCheckResult(passed=not all_violations, violations=all_violations)


def build_valid_46xy_fixture() -> dict[str, Any]:
    classes = [*(c for c in AUTOSOMES for _ in range(2)), "X", "Y"]
    upstream_ids = [make_synthetic_sha256(f"cell01_obj_{idx:02d}") for idx in range(len(classes))]
    assigned = [
        {
            "object_sha256": oid,
            "homolog_class": cls,
            "view_mode": "straightened_centerline",
            "arc_len_drift_pct": 0.8,
            "median_width_drift_pct": 1.4,
            "ci_drift_pp": 0.3,
        }
        for oid, cls in zip(upstream_ids, classes)
    ]
    return {
        "spread_id": "synthetic_valid_46xy",
        "upstream_object_sha256": upstream_ids,
        "assigned_slots": assigned,
        "missing_slot_dummies": [],
        "unassigned_anomaly_dummies": [],
        "unresolved_review_flags": [],
        "best_cost": 12.40,
        "second_best_cost": 14.05,
        "near_tied_hypotheses": ["H0_46XY"],
        "iscn_2024_string": "46,XY",
        "release_outcome": "released_unqualified_normal",
    }


def main(argv: Sequence[str] | None = None) -> int:
    from .__main__ import main as cli_main

    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
