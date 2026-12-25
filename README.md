# karyo-eval-bench v0.2.0

An offline evaluation harness for chromosome cluster splitting, whole-spread assignment, and release-gate conservation. Phase 0 measures the deterministic `karyo_studio` v2 baseline **B0** on public benchmark cohorts. Results are for research evaluation.

Prof. Guo Chen's Research Group, College of Life Sciences, Nankai University

Zhanning Zhang ([ORCID 0009-0009-8409-1109](https://orcid.org/0009-0009-8409-1109))

## Phase 0 results

| Cohort | Inputs | Pipeline error | Abstained to review | Released incorrect | Released correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Remya | 500 | 0 (0.00%) | 158 (31.60%) | 264 (52.80%) | 78 (15.60%) |
| Tseng | 200 | 0 (0.00%) | 200 (100.00%) | 0 (0.00%) | 0 (0.00%) |
| Tseng smoke | 20 | 0 (0.00%) | 20 (100.00%) | 0 (0.00%) | 0 (0.00%) |
| Remya smoke | 50 | 0 (0.00%) | 12 (24.00%) | 30 (60.00%) | 8 (16.00%) |

Remya released-pair metrics across 342 pairs were mean pair-minimum IoU **0.5612**, mean pair-mean IoU **0.6567**, mean shared-overlap Dice **0.0470**, and mean shared-region union coverage **0.9717**. Among the 342 released pairs with shared ground truth, mean shared-overlap Dice was **0.0470** and union coverage was **0.9717**. 28 released pairs had a predicted mask intersection.

Tseng raw Box-WCR@0.50 was **0/200**. Pooling all spreads gave detection F1 **0.6405** and exact class accuracy **1,177/5,816** (20.24%) among matched boxes. Hard geometry violations occurred on 199/200 spreads, with geometry assessed on 200/200. The false-normal release rate was **0/24** (95% exact CI 0.00% to 14.25%). All **200/200** Tseng conservation receipts passed the offline verifier.

Tseng smoke yielded Box-WCR@0.50 **0/20**, detection F1 **0.6791**, matched-box accuracy **141/658** (21.43%), and a false-normal release rate of **0/8** (95% exact CI 0.00% to 36.94%). The JSON summary gives exact totals, predicted object count distributions, and smoke metrics for both cohorts.

The four states account for every locked input. An execution or receipt failure is a pipeline error. A valid prediction blocked by a review or release gate counts as abstention. A released prediction is correct only when it meets the cohort's primary endpoint.

## Cohorts and scoring

| Cohort | Evaluation unit | Primary endpoint |
| --- | --- | --- |
| Remya v1 | All 500 touching or overlapping two-chromosome crops | Released pair with permutation-invariant minimum IoU ≥ 0.80 |
| Tseng / CIL:54816 | 200 Wright-stained spreads with 24-class boxes | Box-WCR@0.50 and no false-normal release |

**Remya v1.** Remya R S, Gopakumar C, Hariharan S and Hari Prasad published the images and labels under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The two original NPZ arrays are 500 × 256 × 256 × 3. The manifest hashes each little-endian float32 slice in C order. Decode RGB labels by nearest Euclidean prototype with ties resolved in the order white, red, green, blue. Red plus blue is chromosome 1, green plus blue is chromosome 2, and blue is the shared foreground. [Dataset DOI 10.17632/h5b3zbtw8v.1](https://doi.org/10.17632/h5b3zbtw8v.1)

The runner rounds grayscale to 8-bit, inverts when the border median is below 127.5, and uses the v2 engine's size-scaled component thresholds. It takes the largest active component, crops with up to 14 pixels of padding, and estimates width from the active components. Half of the selected component's area supplies the expected size of one piece. The runner tries the engine's three highest ranked split options and selects the first two-mask option with a passing engine geometry gate, at least 0.88 source coverage, and both masks inside the source. Inputs without such an option transfer to review as `Option_U`. The Remya candidate geometry violation rate counts inputs with any ranked two-mask option carrying a hard violation.

Among released pairs, evaluate both assignments of predicted masks to ground truth. Maximize the lower of the two IoUs and break a tie by maximizing mean IoU. Compute shared-overlap Dice from the **intersection** of the predicted masks and the blue ground-truth region. Joint coverage instead measures the fraction of the blue region inside the predicted **union**. When a partition outputs disjoint masks, it can cover the entire shared region with its union while scoring zero shared-overlap Dice on an actual overlap. Both-empty overlap Dice is 1, and joint coverage is 1 by convention for empty ground-truth overlap. The summary also reports both measures on the positive-overlap subset.

**Tseng / CIL:54816.** Chien-Hsing Lu, Chih-En Kuo and Jenn-Jhy Tseng published CIL:54816 under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Phase 0 uses the public 24-class JPG/XML archive and upstream cohort CSVs. The manifests publish file hashes and derived labels for the selection. [Dataset record and DOI 10.7295/W9CIL54816](https://www.cellimagelibrary.org/images/54816) · [Paper DOI 10.1038/s41597-023-02003-7](https://doi.org/10.1038/s41597-023-02003-7)

Of the 5,000 JPGs, discard the six missing from all three cohort CSVs. Physically exclude filenames starting with `103`, `104`, `105` or `unknow`. Among the `106`–`110` files, remove a trailing `_1` and the final spread digit to form an acquisition key. Require uniqueness of both this key and the original filename's first six digits. The public archive supplies no image-to-fetus mapping, so this is a conservative filename heuristic. Sort eligible JPGs by filename within each stratum. A single Python RNG seeded with `20261225` shuffles each stratum in order of numerical abnormality, structural abnormality and normal. Take up to 20 of each abnormal stratum before filling the remaining slots with normal spreads, resolving prefix conflicts in the same order. The lock contains 176 normal, 10 numerical abnormality, and 14 structural abnormality spreads. Cohort strata reflect the upstream CSVs. Raw descriptions and counts are preserved.

Convert Denver labels such as `A1` to `1`, retaining `X` and `Y`. Clamp each XML coordinate to the annotated image extent, which corrects 77 one-pixel boundary violations across the upstream 5,000-spread archive. Match Stage B source boxes to clipped ground truth with label-blind one-to-one Hungarian assignment, prioritizing the count of IoU ≥ 0.50 matches and then their IoU. Detection F1 pools all geometric TP, FP and FN, including abstentions and detections available before any later pipeline error. Matched-box accuracy is the exact class agreement among these matches. Box-WCR requires that every predicted box and ground-truth box participate in a class-correct match. Stage A rejections contribute zero predictions and all annotated boxes as missed detections. A bare `46,XX` or `46,XY` release on an abnormal spread counts as false-normal even when every annotated box matches. The false-normal rate divides those releases by all abnormal spreads and uses the two-sided 95% Clopper–Pearson interval. Report release coverage alongside it.

## B0 conservation run

The Tseng baseline uses v2's full Stage A–D pipeline with the offline deterministic adapter, heuristic pairing enabled and PSD skipped. It retains the printed ISCN morphology and band templates. Per spawned worker, the runner replaces the scorer's profile shape with NaNs and guards both entry points to the empirical envelope function. Each spread checks every scored candidate for absent empirical scores, the HR-07 evidence basis for absence of empirical axial density, and the process module registry for absence of empirical priors. Stage A rejections exercise the registry check and have zero candidate scores. The host run uses four spawned processes and deletes the work directory as soon as each spread finishes. The measured environment used Python 3.12.16 on arm64 with NumPy 2.5.5, SciPy 1.18.1, NetworkX 3.7, OpenCV 5.1.0.95, scikit-image 0.26.0, Pillow 13.0.0 and PDFium through pypdfium2 5.15.2.

The conservation receipt includes every Stage B instance and unresolved-cluster mask, including unassigned or overflow objects. Its object SHA-256 preimage is six little-endian uint32 values (canvas height and width, tight bounding-box x, y, width and height) followed by C-order tight binary mask bytes, one byte per pixel. The engine's registered mask, layer digest, area and bounds are checked before hashing. Assignment uses the winning solver model's expected class copies, with explicit missing slots and unassigned dummies. Best and second-best costs are the first two sorted Stage C hypothesis energies and near ties retain every hypothesis within `1e-6`. Stage A rejections instead emit an empty inventory and a review reason, with zero cost as the schema placeholder and no second hypothesis.

Absolute drift limits are 2.0% arc length, 3.0% median width, and 1.0 percentage point centromere index. Rigid or unmeasured views have zero recorded drift. Stage B review flags and hard geometry violations, unresolved clusters, HR-07 indeterminacy and warnings, Stage C and Stage D gate failures, and cross-stage QA failures go into the receipt. Missing slots or retained anomaly dummies also block release. The offline adapter keeps the engine's visual QA gate closed. Raw detection and class metrics capture upstream behavior under that release policy.

The verifier includes contract counterexamples for silent object dropout, count-cancelling fragments, missing near ties, excessive straightening drift, and false-normal ISCN. The two evaluation tracks use the reference schema for bounded native-resolution `VisionArbiter` crop requests and split/abstention receipts, and the whole-cell receipt schema for assignment and release. AutoKary2022 has an acquisition pointer in the manifest for later work.

## Offline verification

Python 3.10+ runs the verifiers using only the standard library. The checked-in package contains manifest entries, ledgers, and receipts. Public archives can be kept outside the checkout.

```bash
python3 -m unittest discover -s tests -v
python3 -m karyo_eval_bench --verify-all
```

Run `--selftest`, `--verify-manifests`, `--verify-ledgers`, or `--smoke` individually. The smoke set contains 20 Tseng spreads (12 normal, four numerical abnormality, four structural abnormality) and 50 Remya clusters. The two slices use independent draws seeded with `20261225`. Sort Tseng spreads by ID within each stratum, then sample in numerical, structural, normal order using one RNG. Sample 50 Remya indices from `range(500)` using a separate RNG. Smoke verifies all 20 real conservation receipts against the schema, ledger states and digest locks, plus the selected 50 cluster ledger rows. With a data root it hashes both public ZIPs, all selected JPG/XMLs and the Remya NPZ, and verifies the raw array payload hashes for the 50 clusters.

```bash
python3 scripts/fetch_and_verify_cohorts.py --data-root ./data --fetch
python3 scripts/fetch_and_verify_cohorts.py --data-root ./data --verify-only
python3 -m karyo_eval_bench --smoke --data-root ./data
```

`--fetch` uses the two official HTTPS downloads and extracts only the locked Tseng JPG/XML pairs and the Remya NPZ. An already extracted upstream tree with the official ZIPs also works. `--verify-only` checks every pinned file and slice locally. `--verify-all --data-root ./data` performs the same full data verification in addition to the bundled checks.

### Docker

The image runs the verification CLI as a non-root user with no runtime downloads. A build needs the base image in the local Docker cache or access to the registry. The data mount is optional.

```bash
docker build -t karyo-eval-bench:0.2.0 .
docker run --rm --network none karyo-eval-bench:0.2.0
docker run --rm --network none -v "${PWD}/data:/data:ro" karyo-eval-bench:0.2.0 --smoke --data-root /data
```

## Release files

- `manifests/` contains public attribution, source archive hashes, the 200-spread and 500-cluster locks, and smoke indices.
- `baselines/phase0_b0_prior_free/` contains both per-input CSVs, `ledger_summary.json` and 20 verified conservation receipts. The Tseng ledger pins each full receipt with SHA-256 over key-sorted, whitespace-free ASCII JSON.
- `karyo_eval_bench/ledger.py` re-derives metrics and exact intervals. Its AURC function integrates risk by admitting all equal-confidence rows together. The baseline summary reports the realized operating point.
- `SHA256SUMS` pins the release files and can be checked with `shasum -a 256 -c SHA256SUMS`.

## License

Benchmark code is licensed under [Apache License 2.0](LICENSE). Public source data remain under the respective CC BY licenses linked above.
