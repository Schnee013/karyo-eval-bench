"""Four-state accounting and full-denominator Phase 0 metrics."""

from __future__ import annotations

from collections import Counter
from itertools import groupby
import hashlib
import json
import math
from statistics import fmean

from .manifests import (CLUSTER_COUNT, SPREAD_COUNT, locked_rows, read_csv, read_json,
                        require, smoke_rows)
from .verify_gates import SCOPED_NORMAL_ISCN_RE, SHA256_RE, verify_receipt

STATES = ("pipeline_error", "abstained_to_review", "released_incorrect", "released_correct")
RELEASED = frozenset(STATES[2:])
BASELINE_DIR = "baselines/phase0_b0_prior_free"
TSENG_LEDGER = "tseng_cil54816_b0_ledger.csv"
REMYA_LEDGER = "remya_v1_b0_ledger.csv"
RECEIPTS = "smoke_20_conservation_receipts.jsonl"


def _binomial_range(n, p, lower, upper):
    if p in (0.0, 1.0):
        return float(lower <= n * p <= upper)
    log_p, log_q = math.log(p), math.log1p(-p)
    scale = math.lgamma(n + 1)
    return math.fsum(math.exp(scale - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                              + i * log_p + (n - i) * log_q) for i in range(lower, upper + 1))


def clopper_pearson(successes, trials, confidence=0.95):
    """Calculate two-sided exact binomial bounds by inverting binomial tails."""
    if (type(trials) is not int or type(successes) is not int or not 0 <= successes <= trials
            or not 0 < confidence < 1):
        raise ValueError("Invalid binomial count or confidence level")
    if trials == 0:
        return None
    alpha = (1 - confidence) / 2

    def invert(lower, upper, increasing):
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            if (_binomial_range(trials, mid, lower, upper) < alpha) == increasing:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    return (invert(successes, trials, True) if successes else 0.0,
            invert(0, successes, False) if successes < trials else 1.0)


def risk_coverage_aurc(predictions):
    """Integrate cumulative risk over coverage, including tied scores together.

    Each pair contains a finite confidence score and a Boolean correctness flag.
    Coverage runs from zero to one over this input, with risk computed after
    admitting the entire score group. The function returns None for an empty input.
    """
    rows = list(predictions)
    if not rows:
        return None
    if not all(math.isfinite(score) and type(correct) is bool for score, correct in rows):
        raise ValueError("Expected finite scores and Boolean correctness flags")
    count = mistakes = 0
    areas = []
    for _, group in groupby(sorted(rows, key=lambda row: -row[0]), key=lambda row: row[0]):
        batch = [correct for _, correct in group]
        count += len(batch)
        mistakes += batch.count(False)
        areas.append(len(batch) / len(rows) * mistakes / count)
    return math.fsum(areas)


def state_counts(rows, expected):
    """Enforce the four-state denominator and return counts in release order."""
    tally = Counter(row["state"] for row in rows)
    require(set(tally) <= set(STATES) and sum(tally.values()) == expected,
            "Unexpected ledger state or denominator")
    return {state: tally[state] for state in STATES}


def _bool(row, field):
    value = row[field]
    require(value in ("True", "False"), f"Invalid Boolean {field}")
    return value == "True"


def _counts(row, *fields):
    counts = [int(row[field]) for field in fields]
    require(all(value >= 0 for value in counts), f"Negative count in {fields}")
    return counts


def _rate(n, d):
    return n / d if d else None


def _state_block(rows):
    counts = state_counts(rows, len(rows))
    admitted = sum(counts[state] for state in RELEASED)
    return {
        "denominator": len(rows), "state_counts": counts,
        "state_proportions": {state: count / len(rows) for state, count in counts.items()},
        "release_coverage": admitted / len(rows),
        "released_error_risk": _rate(counts["released_incorrect"], admitted),
    }


def _check_remya(row, lock):
    key = row["cluster_id"]
    state = row["state"]
    _check_error_code(row, key)
    metrics = ("coverage", "pair_min_iou", "pair_mean_iou", "shared_overlap_dice", "shared_union_coverage")
    source, candidates = _counts(row, "source_components", "two_mask_candidates")
    _bool(row, "hard_geometry_violation")
    require(_bool(row, "unresolved") == (state == "abstained_to_review"), f"Wrong unresolved flag for {key}")
    if state in RELEASED:
        coverage, pair_min, pair_mean, shared_dice, union_coverage = (float(row[field]) for field in metrics)
        require(all(0.0 <= val <= 1.0 for val in (coverage, pair_min, pair_mean, shared_dice, union_coverage)),
                f"Invalid overlap metric for {key}")
        require(source and candidates and row["strategy"] and coverage >= 0.88 and pair_min <= pair_mean,
                f"Invalid released geometry for {key}")
        predicted, = _counts(row, "predicted_shared_area_px")
        gt_shared = int(lock["shared_overlap_area_px"])
        if predicted == 0:
            require(shared_dice == float(gt_shared == 0), f"Empty shared-mask Dice mismatch for {key}")
        require((pair_min >= 0.8) == (state == "released_correct"), f"Incorrect Remya release state for {key}")
    else:
        require(not any(row[field] for field in (*metrics, "predicted_shared_area_px", "strategy")),
                f"Unexpected prediction metrics for {key}")


def _check_error_code(row, key):
    error = row["error_code"]
    require(bool(error) == (row["state"] == "pipeline_error") and
            (not error or (error.isascii() and error.isidentifier())),
            f"Unexpected pipeline error code for {key}")


def _check_tseng(row, lock):
    state, key = row["state"], row["spread_id"]
    _check_error_code(row, key)
    require(row["stratum"] == lock["stratum"], f"Unexpected stratum for {key}")
    fields = ("n_gt", "n_pred", "det_tp", "det_fp", "det_fn", "class_tp", "class_fp", "class_fn")
    n_gt, n_pred, tp, fp, fn, ctp, cfp, cfn = _counts(row, *fields)
    require((tp + fp, tp + fn, ctp + cfp, ctp + cfn) == (n_pred, n_gt, n_pred, n_gt) and ctp <= tp,
            f"Unconserved box counts for {key}")
    wcr = n_gt > 0 and ctp == n_pred == n_gt
    require(_bool(row, "box_wcr") == wcr, f"Box-WCR mismatch for {key}")
    n_hard, flagged, unresolved, checked, flags, missing, anomalies, objects, clipped = _counts(
        row, "hard_geometry_violations", "flagged_review_count", "unresolved_clusters", "candidate_checks",
        "review_flags", "missing_dummies", "anomaly_dummies", "upstream_objects", "clipped_boxes")
    geometry = _bool(row, "geometry_assessed")
    halt = _bool(row, "stage_a_halt")
    prior_free = _bool(row, "prior_free_asserted")
    verified = _bool(row, "receipt_verified")
    qa = _bool(row, "qa_gate_pass")
    cross = _bool(row, "cross_stage_gate_pass")
    require(geometry or not (n_pred or n_hard or flagged or unresolved), f"Missing Stage B geometry for {key}")
    require(anomalies <= objects, f"Invalid anomaly count for {key}")
    if state != "pipeline_error":
        require(n_gt > 0 and prior_free and verified and SHA256_RE.fullmatch(row["receipt_sha256"]),
                f"Unverified receipt or prior guard for {key}")
        require(objects == n_pred + unresolved and ((halt and not geometry and checked == 0) or
                                                     (not halt and geometry and checked > 0)),
                f"Stage accounting mismatch for {key}")
        blocked = bool(halt or flags or missing or anomalies or "?" in row["iscn"] or not qa or not cross)
        require(blocked == (state == "abstained_to_review"), f"Wrong QA disposition for {key}")
    else:
        require(not verified and not row["receipt_sha256"], f"Unexpected receipt validation for {key}")
    false_normal = (state in RELEASED and row["stratum"] != "normal"
                    and SCOPED_NORMAL_ISCN_RE.fullmatch(row["iscn"].strip()) is not None)
    require(_bool(row, "false_normal_release") == false_normal, f"False-normal accounting mismatch for {key}")
    if state in RELEASED:
        require((wcr and not false_normal) == (state == "released_correct"), f"Incorrect Tseng release state for {key}")


def summarize_remya(rows, locks):
    released = [row for row in rows if row["state"] in RELEASED]
    positive_overlap = [row for row in released if int(locks[row["cluster_id"]]["shared_overlap_area_px"]) > 0]
    averages = {}
    for metric in ("pair_min_iou", "pair_mean_iou", "shared_overlap_dice", "shared_union_coverage"):
        averages["mean_" + metric] = fmean(float(row[metric]) for row in released) if released else None
    for metric in ("shared_overlap_dice", "shared_union_coverage"):
        averages["mean_" + metric + "_positive_gt"] = (
            fmean(float(row[metric]) for row in positive_overlap) if positive_overlap else None)
    flagged = sum(_bool(row, "hard_geometry_violation") for row in rows)
    return {**_state_block(rows), "pair_metric_denominator": len(released),
            "positive_shared_gt_released": len(positive_overlap),
            "released_with_nonempty_prediction_intersection": sum(int(r["predicted_shared_area_px"]) > 0 for r in released),
            "inputs_with_hard_violation_in_ranked_two_mask_candidates": flagged,
            "hard_candidate_input_rate": flagged / len(rows), **averages}


def summarize_tseng(rows):
    abnormal = [row for row in rows if row["stratum"] != "normal"]
    false_normal = sum(_bool(row, "false_normal_release") for row in abnormal)
    totals = {field: sum(int(row[field]) for row in rows)
              for field in ("n_gt", "n_pred", "det_tp", "det_fp", "det_fn", "class_tp", "class_fp", "class_fn")}
    hard = sum(int(row["hard_geometry_violations"]) > 0 for row in rows)
    assessed = sum(_bool(row, "geometry_assessed") for row in rows)
    raw_wcr = sum(_bool(row, "box_wcr") for row in rows)
    exact_interval = clopper_pearson(false_normal, len(abnormal))
    detection = 2 * totals["det_tp"]
    return {**_state_block(rows),
            "stratum_counts": dict(sorted(Counter(row["stratum"] for row in rows).items())),
            **totals,
            "det_f1_at_0_50": _rate(detection, detection + totals["det_fp"] + totals["det_fn"]),
            "matched_box_24class_accuracy": _rate(totals["class_tp"], totals["det_tp"]),
            "raw_box_wcr_count": raw_wcr, "raw_box_wcr_rate": raw_wcr / len(rows),
            "predicted_object_count_distribution": dict(sorted(Counter(row["n_pred"] for row in rows).items(), key=lambda pair: int(pair[0]))),
            "geometry_assessed_count": assessed, "spreads_with_hard_violation": hard,
            "spread_hard_geometry_violation_rate": hard / len(rows),
            "assessed_spread_hard_geometry_violation_rate": _rate(hard, assessed),
            "stage_a_halt_count": sum(_bool(row, "stage_a_halt") for row in rows),
            "receipt_verified_count": sum(_bool(row, "receipt_verified") for row in rows),
            "prior_free_asserted_count": sum(_bool(row, "prior_free_asserted") for row in rows),
            "candidate_checks": sum(int(row["candidate_checks"]) for row in rows),
            "clipped_box_count": sum(int(row["clipped_boxes"]) for row in rows),
            "abnormal_count": len(abnormal), "false_normal_releases": false_normal,
            "false_normal_release_rate": _rate(false_normal, len(abnormal)),
            "false_normal_release_clopper_pearson_95": list(exact_interval) if exact_interval is not None else None}


def _join_rows(rows, locks, key, expected, check):
    state_counts(rows, expected)
    by_id = {row[key]: row for row in rows}
    require(len(by_id) == len(rows) and set(by_id) == {row[key] for row in locks}, f"A missing or repeated {key}")
    for lock in locks:
        check(by_id[lock[key]], lock)
    return by_id


def ledger_tables(root):
    directory = root / BASELINE_DIR
    spreads, clusters = locked_rows(root)
    tseng = _join_rows(read_csv(directory / TSENG_LEDGER), spreads, "spread_id", SPREAD_COUNT, _check_tseng)
    remya = _join_rows(read_csv(directory / REMYA_LEDGER), clusters, "cluster_id", CLUSTER_COUNT, _check_remya)
    return spreads, clusters, tseng, remya


def build_summary(root):
    spreads, clusters, tseng, remya = ledger_tables(root)
    locked_clusters = {row["cluster_id"]: row for row in clusters}
    smoke_spreads, smoke_clusters = smoke_rows(spreads, clusters)
    return {"benchmark_version": "0.2.0", "baseline": "B0",
            "tseng": summarize_tseng(list(tseng.values())),
            "remya": summarize_remya(list(remya.values()), locked_clusters),
            "smoke_20": summarize_tseng([tseng[row["spread_id"]] for row in smoke_spreads]),
            "smoke_50": summarize_remya([remya[row["cluster_id"]] for row in smoke_clusters], locked_clusters)}


def _same_metrics(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(_same_metrics(actual[k], v) for k, v in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(_same_metrics(a, b) for a, b in zip(actual, expected))
    if isinstance(expected, float):
        return math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-12)
    return actual == expected


def verify_ledgers(root):
    expected = build_summary(root)
    actual = read_json(root / BASELINE_DIR / "ledger_summary.json")
    require(_same_metrics(actual, expected), "Ledger summary does not reproduce from rows")
    return expected


def receipt_digest(receipt):
    serialized = json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(serialized.encode("ascii")).hexdigest()


def build_smoke_index(root, summary):
    spreads, clusters, tseng, _ = ledger_tables(root)
    ts, rem = smoke_rows(spreads, clusters)
    return {"benchmark_version": "0.2.0", "baseline": "B0",
            "tseng_spreads": [{"spread_id": row["spread_id"], "stratum": row["stratum"],
                               "receipt_sha256": tseng[row["spread_id"]]["receipt_sha256"]} for row in ts],
            "remya_clusters": [{"cluster_id": row["cluster_id"], "index": int(row["index"])} for row in rem],
            "summary": {"tseng": summary["smoke_20"], "remya": summary["smoke_50"]}}


def verify_smoke(root):
    summary = verify_ledgers(root)
    index = build_smoke_index(root, summary)
    require(_same_metrics(read_json(root / "manifests/smoke_slice_v020.json"), index),
            "Smoke index differs from phase lock")
    with (root / BASELINE_DIR / RECEIPTS).open(encoding="utf-8") as stream:
        receipts = [json.loads(line) for line in stream]
    expected = index["tseng_spreads"]
    require(len(receipts) == len(expected), "Wrong number of smoke receipts")
    directory = root / BASELINE_DIR
    ledger = {row["spread_id"]: row for row in read_csv(directory / TSENG_LEDGER)}
    for lock, receipt in zip(expected, receipts):
        key = lock["spread_id"]
        require(isinstance(receipt, dict) and receipt.get("spread_id") == key, f"Smoke receipt ID mismatch for {key}")
        gate = verify_receipt(receipt)
        require(gate.passed, f"Smoke receipt {key} failed gates: {gate.violations}")
        require(receipt_digest(receipt) == lock["receipt_sha256"], f"Smoke receipt digest mismatch for {key}")
        row = ledger[key]
        require(receipt["release_outcome"] == row["state"] and receipt["iscn_2024_string"] == row["iscn"],
                f"Smoke receipt disposition mismatch for {key}")
        for field, array in (("review_flags", "unresolved_review_flags"), ("upstream_objects", "upstream_object_sha256"),
                             ("anomaly_dummies", "unassigned_anomaly_dummies"), ("missing_dummies", "missing_slot_dummies")):
            require(int(row[field]) == len(receipt[array]), f"Smoke receipt {field} mismatch for {key}")
    return index
