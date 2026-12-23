# karyo-eval-bench: Deterministic Conservation & Multimodal Arbitration Benchmark

Non-clinical, deterministic visual-symbolic verification benchmark for whole-cell chromosome topological disentanglement, augmented `(N + K_h) x (N + K_h)` bipartite conservation, and scoped `ISCN 2024` copy-vector consistency checking.

- **Affiliation**: Prof. Guo Chen's Research Group, College of Life Sciences, Nankai University ([Faculty Profile](https://sklmcb-en.nankai.edu.cn/info/1926/1188.htm))
- **Lead Systems Architect**: Zhanning Zhang ([ORCID 0009-0009-8409-1109](https://orcid.org/0009-0009-8409-1109))
- **Boundary & Scope**: Pure 2D optical micrograph geometry, combinatorial optimization, and context-free grammar verification over public de-identified benchmark cohorts and synthetic contract fixtures. Zero patient PHI, zero clinical diagnostic claims, and zero molecular sequence generation or wet-lab protocols.

---

## Motivation & Frontier Evaluation Hypothesis

Whole-cell chromosome assignment (~46 curved, crossing banded objects per optical spread) exposes a sharp gap between local visual recognition and global physical conservation:

1. **Perception-to-Conservation Cliff**: Even high per-crop classifiers break at whole-cell assembly—e.g., `CHROMA` (304M ViT-L pretrained on ~4M crops at `224x224`, [doi:10.1038/s41698-026-01383-4](https://doi.org/10.1038/s41698-026-01383-4)) misclassifies bent chromosome 15 as Y without whole-cell constraints, while `KaryoXpert` ([doi:10.1016/j.compbiomed.2024.108601](https://doi.org/10.1016/j.compbiomed.2024.108601)) drops from `62.0%` to `33.5%` whole-spread box accuracy across staining domains (`Tseng / CIL:54816`).
2. **Silent Specification Gaming ("False-Normal Masking")**: Unconstrained multimodal or coding agents can mask dropped objects, count-canceling fragments (`45 normal + 1 fragment = 46`), or unresolved cluster splits behind syntactically valid normal `46,XX` or `46,XY` strings.
3. **Isolating Capability vs. Steerability**: Derived from the five-layer deterministic verification engine `karyo-studio v2`, this benchmark separates raw visual/coding synthesis capability from specification gaming under hard negative release gates (pairing false-normal release rate against valid-case risk-coverage, AURC).

---

## Two Decoupled Evaluation Tracks

### Track 1 — Bounded Native-Resolution Visual Arbitration (`VisionArbiter` + `get_crop`)
Evaluates fixed full-spread views against model-directed `get_crop(image_id, bbox)` native-resolution ROI callbacks behind a frozen assignment solver and strict geometry invariants:
- **Centerline Straightening Invariant**: Arc-length drift `> 2.0%`, median-width drift `> 3.0%`, or mapped centromere-index drift `> 1.0` percentage point requires deterministic fallback to a rigidly oriented native crop.
- **Cryptographic Object Provenance**: SHA-256 pixel-to-ID bijection from upstream detections through release gates.
- **Calibrated Selective Abstention**: On each flagged multi-object cluster, the arbiter must either select a geometry-validated split or emit a pixel-linked review receipt (`Option_U`).

### Track 2 — Spec-Constrained Solver & Grammar Verifier Synthesis
Evaluates compute-matched, multi-seed coding agent patches extending baseline linear assignment and numerical copy-count checks to:
- `(N + K_h) x (N + K_h)` augmented bipartite matching recording explicit `missing_slot_dummies` and `unassigned_anomaly_dummies` while retaining near-tied world hypotheses (`delta_cost <= epsilon`);
- Scoped `ISCN 2024` sex/autosome copy-vector verification blocking unqualified normal `46,XX`/`46,XY` releases whenever unmatched objects, empty homologous slots, or unresolved review flags remain;
- Graded outside the agent workspace via deterministic contract checks and randomized property-based counterexample fuzzers.

---

## Supported Public Cohorts & Non-Gameable Endpoints

Every evaluated input maps to exactly one of four mutually exclusive ledger states: `pipeline_error`, `abstained_to_review`, `released_incorrect`, or `released_correct`.

| Public Cohort | License / Canonical Source | Verified Ground-Truth Unit | Primary Endpoint |
| :--- | :--- | :--- | :--- |
| **AutoKary2022** | You et al. ([arXiv:2303.15839](https://arxiv.org/abs/2303.15839); upstream acquisition manifest) | Donor-grouped spreads; instance polygon masks + 24-class IDs (`-1`/`119` error labels masked) | Whole-spread Exact-Class-Multiset WCR (`1-to-1 mask IoU >= 0.80`, `FP = FN = 0`) |
| **Tseng / CIL:54816** | CC BY 3.0 ([doi:10.1038/s41597-023-02003-7](https://doi.org/10.1038/s41597-023-02003-7); empirical priors disabled) | 200 distinct-source Wright-stained spreads; 24-class boxes + image-level abnormality flags | Cross-stain `Box-WCR@0.50` (`FP = FN = 0`) & audited anomaly deferral recall |
| **Remya v1** | CC BY 4.0 ([doi:10.17632/h5b3zbtw8v.1](https://doi.org/10.17632/h5b3zbtw8v.1)) | 500 two-object touching/overlapping crops + shared-overlap mask | Permutation-invariant pairwise mask recovery (`min IoU >= 0.80`) & shared-overlap Dice |
| **Synthetic Counterexamples** | Bundled CC0 JSON contract fixtures (`tests/test_counterexamples.py`) | Dropped/duplicated IDs, miss+fragment count cancellation, near-tied costs, mismatched copy vectors | False-Normal Release Rate paired with Valid-Case Coverage & AURC |

---

## Quickstart (Zero External Dependencies, Python >= 3.10)

Run the reference deterministic conservation gate verifier and counterexample test suite:

```bash
python3 -m unittest discover -s tests -v
python3 -m karyo_eval_bench --selftest
```

## Repository Layout

- `karyo_eval_bench/verify_gates.py` — Reference pure-Python deterministic verifier for SHA-256 object bijection, centerline straightening bounds, `(N + K_h) x (N + K_h)` dummy-receipt conservation, near-tie retention, and scoped `ISCN 2024` false-normal blocking.
- `schemas/vision_arbiter_contract.schema.json` — JSON Schema for Track 1 `get_crop(image_id, bbox)` requests and `VisionArbiter` split/abstention receipts.
- `schemas/conservation_receipt.schema.json` — JSON Schema for Track 2 whole-cell conservation and release receipts.
- `manifests/public_cohorts.json` — Upstream dataset acquisition pointers, license metadata, error-label mask rules, and verified endpoint definitions.
- `tests/test_counterexamples.py` — Property and counterexample regression tests verifying deterministic rejection of silent dropout and false-normal specification gaming.

## License

Released under the Apache License 2.0 (see `LICENSE`). Public micrograph cohorts remain governed by their respective upstream academic licenses (`CC BY 3.0`, `CC BY 4.0`, and upstream author terms).
