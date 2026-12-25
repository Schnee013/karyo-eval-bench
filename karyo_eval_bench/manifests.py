"""Check public cohort manifests and content hashes using the standard library."""

from __future__ import annotations

import ast
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile

from .verify_gates import SHA256_RE

STRATA = {"normal", "numerical_abnormality", "structural_abnormality"}
TSENG_ID = "tseng_cil_54816"
REMYA_ID = "remya_overlap_v1"
SPREAD_COUNT = 200
CLUSTER_COUNT = 500
SMOKE_SPREADS = 20
SMOKE_CLUSTERS = 50
TSENG_MANIFEST = "tseng_phase0_200_manifest.csv"
REMYA_MANIFEST = "remya_phase0_500_manifest.csv"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames and len(reader.fieldnames) == len(set(reader.fieldnames)), f"Invalid CSV header in {path.name}")
        rows = list(reader)
        require(rows and all(None not in row and None not in row.values() for row in rows), f"Malformed CSV rows in {path.name}")
        return rows


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_file(path, digest, size=None):
    if size is not None:
        require(path.stat().st_size == size, f"Incorrect byte count for {path.name}")
    require(sha256_file(path) == digest, f"SHA-256 mismatch for {path.name}")


def relative_path(value):
    path = PurePosixPath(value)
    require(path.parts and not path.is_absolute() and ".." not in path.parts
            and not re.search(r"[\\:\x00-\x1f]", value), f"Invalid relative path: {value!r}")
    return path


def locked_rows(root):
    directory = root / "manifests"
    return read_csv(directory / TSENG_MANIFEST), read_csv(directory / REMYA_MANIFEST)


def smoke_rows(spreads, clusters):
    return ([row for row in spreads if row["in_smoke_20"] == "true"],
            [row for row in clusters if row["in_smoke_50"] == "true"])


def cohort_records(root):
    document = read_json(root / "manifests/public_cohorts.json")
    cohorts = {cohort["cohort_id"]: cohort for cohort in document["cohorts"]}
    require(len(cohorts) == len(document["cohorts"]), "Duplicate cohort identifiers")
    return document, cohorts[TSENG_ID], cohorts[REMYA_ID]


def _valid_artifact(record):
    require(bool(SHA256_RE.fullmatch(record["sha256"])), "Invalid pinned SHA-256")
    require(type(record["size_bytes"]) is int and record["size_bytes"] > 0, "Invalid pinned byte count")
    relative_path(record["path"])


def verify_manifests(root):
    document, tseng, remya = cohort_records(root)
    require(document["benchmark_version"] == "0.2.0" and document["schema_version"] == "2.0.0"
            and document["sampling_seed"] == 20261225 and document["baseline"] == "B0", "Unexpected manifest version or baseline")
    for cohort, lock, license_version in ((tseng, TSENG_MANIFEST, "3.0"), (remya, REMYA_MANIFEST, "4.0")):
        require(cohort["phase0_evaluated"] is True and cohort["selection_file"] == lock, "Missing selection lock")
        require(cohort["license"] == f"CC BY {license_version}" and cohort["license_url"] ==
                f"https://creativecommons.org/licenses/by/{license_version}/" and bool(cohort["attribution"]),
                "Invalid public cohort attribution or license")
        require(cohort["archive"]["url"].startswith("https://"), "Archive URL must use HTTPS")
        _valid_artifact(cohort["archive"])
        verify_file(root / "manifests" / lock, cohort["selection_sha256"])
    relative_path(tseng["extraction_root"])
    _valid_artifact(remya["array_archive"])
    relative_path(remya["array_archive"]["zip_member"])
    rules = tseng["hygiene_rules"]
    require(rules["excluded_filename_prefixes"] == ["103", "104", "105", "unknow"]
            and rules["eligible_filename_prefixes"] == ["106", "107", "108", "109", "110"]
            and rules["excluded_unlisted_count"] == 6 and rules["disable_cil_empirical_priors"] is True,
            "Invalid Tseng inclusion rules")
    require(remya["array_archive"]["shape"] == [500, 256, 256, 3]
            and remya["array_archive"]["slice_dtype"] == "<f4"
            and remya["array_archive"]["slice_order"] == "C", "Unexpected NPZ array contract")
    require(remya["hygiene_rules"]["label_decoding"] == {
        "distance": "squared Euclidean RGB",
        "prototype_order": [["white", [255, 255, 255]], ["red", [255, 0, 0]],
                            ["green", [0, 255, 0]], ["blue", [0, 0, 255]]],
        "ties": "first prototype in order", "chrom1": ["red", "blue"],
        "chrom2": ["green", "blue"], "shared_overlap": ["blue"],
    }, "Unexpected label decoding rules")
    spreads, clusters = locked_rows(root)
    require(len(spreads) == tseng["spread_count"] == SPREAD_COUNT, "Incorrect Tseng denominator")
    require(len(clusters) == remya["cluster_count"] == CLUSTER_COUNT, "Incorrect Remya denominator")
    for field in ("spread_id", "acquisition_prefix", "first_six", "jpg_sha256", "xml_sha256"):
        require(len({row[field] for row in spreads}) == len(spreads), f"Duplicate Tseng {field}")
    for row in spreads:
        sid = row["spread_id"]
        require(re.fullmatch(r"(?:106|107|108|109|110)[0-9]+(?:_1)?", sid), f"Excluded or invalid Tseng spread: {sid}")
        require(row["acquisition_prefix"] == sid.removesuffix("_1")[:-1] and row["first_six"] == sid[:6],
                f"Invalid acquisition key for {sid}")
        require(row["stratum"] in STRATA and int(row["upstream_count"]) > 0, f"Invalid stratum or source count for {sid}")
        for kind, directory, suffix in (("jpg", "JEPG", "jpg"), ("xml", "annotations", "xml")):
            require(row[kind + "_path"] == f"24_chromosomes_object/{directory}/{sid}.{suffix}"
                    and SHA256_RE.fullmatch(row[kind + "_sha256"]), f"Bad {kind} reference for {sid}")
        require(row["in_smoke_20"] in {"true", "false"}, f"Invalid smoke flag for {sid}")
    for index, row in enumerate(clusters):
        require(row["index"] == str(index) and row["cluster_id"] == f"remya_{index:03d}", "Remya index mismatch")
        for field in ("image_sha256", "label_sha256"):
            require(SHA256_RE.fullmatch(row[field]), f"Bad {field} for {row['cluster_id']}")
        c1, c2, shared = (int(row[field]) for field in ("chrom1_area_px", "chrom2_area_px", "shared_overlap_area_px"))
        require(0 <= shared <= min(c1, c2) and min(c1, c2) > 0 and c1 + c2 - shared <= 256**2,
                f"Inconsistent label areas for {row['cluster_id']}")
        require(row["in_smoke_50"] in {"true", "false"}, f"Invalid smoke flag for {row['cluster_id']}")
    smoke_spreads, smoke_clusters = smoke_rows(spreads, clusters)
    require(len(smoke_spreads) == tseng["smoke_count"] == SMOKE_SPREADS
            and len(smoke_clusters) == remya["smoke_count"] == SMOKE_CLUSTERS, "Incorrect smoke denominator")
    require(Counter(row["stratum"] for row in spreads) == rules["stratum_counts"]
            and Counter(row["stratum"] for row in smoke_spreads) == rules["smoke_stratum_counts"],
            "Stratum counts do not match the phase lock")


def _verify_npy_slices(archive, member, rows, digest_field, shape):
    with archive.open(member) as stream:
        prefix = stream.read(8)
        require(prefix[:6] == b"\x93NUMPY" and prefix[6:] in (b"\x01\x00", b"\x02\x00", b"\x03\x00"),
                f"Unsupported NPY format in {member}")
        width = 2 if prefix[6] == 1 else 4
        size_bytes = stream.read(width)
        header_size = int.from_bytes(size_bytes, "little")
        require(len(size_bytes) == width and 0 < header_size <= 16384, f"Invalid NPY header size in {member}")
        header = ast.literal_eval(stream.read(header_size).decode("utf-8" if prefix[6] == 3 else "latin1").strip())
        require(header == {"descr": "<f4", "fortran_order": False, "shape": tuple(shape)}, f"NPY header differs in {member}")
        frame_size = 256 * 256 * 3 * 4
        wanted = {int(row["index"]): row for row in rows}
        for index in range(shape[0]):
            block = stream.read(frame_size)
            require(len(block) == frame_size, f"Truncated NPY array in {member}")
            if index in wanted:
                require(hashlib.sha256(block).hexdigest() == wanted[index][digest_field],
                        f"Slice SHA-256 mismatch for {member}[{index}]")
        require(not stream.read(1), f"Unexpected trailing bytes in {member}")


def verify_data(root, data_root, *, smoke_only=False):
    """Validate archive pins and process locked entries without loading an array into memory."""
    _, tseng, remya = cohort_records(root)
    spreads, clusters = locked_rows(root)
    if smoke_only:
        spreads, clusters = smoke_rows(spreads, clusters)
    for cohort in (tseng, remya):
        archive = cohort["archive"]
        verify_file(data_root / relative_path(archive["path"]), archive["sha256"], archive["size_bytes"])
    extraction = data_root / relative_path(tseng["extraction_root"])
    for row in spreads:
        for kind in ("jpg", "xml"):
            verify_file(extraction / relative_path(row[kind + "_path"]), row[kind + "_sha256"])
    array = remya["array_archive"]
    array_path = data_root / relative_path(array["path"])
    verify_file(array_path, array["sha256"], array["size_bytes"])
    with ZipFile(array_path) as archive:
        _verify_npy_slices(archive, array["image_member"], clusters, "image_sha256", array["shape"])
        _verify_npy_slices(archive, array["label_member"], clusters, "label_sha256", array["shape"])
