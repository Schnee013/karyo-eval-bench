#!/usr/bin/env python3
"""Fetch pinned CC BY archives on request and verify the locked public entries."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from karyo_eval_bench._resources import benchmark_root
from karyo_eval_bench.manifests import (cohort_records, locked_rows, relative_path, require,
                                      verify_data, verify_file, verify_manifests)


def _copy_pinned(source, target, digest, size=None):
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            if size is None:
                shutil.copyfileobj(source, stream, length=1024 * 1024)
            else:
                written = 0
                while block := source.read(1024 * 1024):
                    written += len(block)
                    require(written <= size, f"Payload exceeds pinned size for {target.name}")
                    stream.write(block)
            stream.flush()
            verify_file(temporary, digest, size)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def _asset_present(target, digest, size=None):
    if not target.exists():
        return False
    verify_file(target, digest, size)
    return True


def _fetch_archive(data, record):
    target = data / relative_path(record["path"])
    if not _asset_present(target, record["sha256"], record["size_bytes"]):
        with urlopen(record["url"], timeout=60) as response:
            _copy_pinned(response, target, record["sha256"], record["size_bytes"])
    return target


def _extract_asset(archive, member, target, digest, size=None):
    if not _asset_present(target, digest, size):
        info = archive.getinfo(member)
        if size is not None:
            require(info.file_size == size, f"Incorrect archive member size for {member}")
        with archive.open(info) as source:
            _copy_pinned(source, target, digest, info.file_size)


def fetch(root, data):
    _, tseng, remya = cohort_records(root)
    spreads, _ = locked_rows(root)
    with ZipFile(_fetch_archive(data, tseng["archive"])) as archive:
        base = data / relative_path(tseng["extraction_root"])
        for row in spreads:
            for kind in ("jpg", "xml"):
                member = row[kind + "_path"]
                _extract_asset(archive, member, base / relative_path(member), row[kind + "_sha256"])
    record = remya["array_archive"]
    with ZipFile(_fetch_archive(data, remya["archive"])) as archive:
        _extract_asset(archive, record["zip_member"], data / relative_path(record["path"]),
                       record["sha256"], record["size_bytes"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fetch", action="store_true", help="Fetch missing archives and extract locked files.")
    mode.add_argument("--verify-only", action="store_true", help="Check local hashes without network requests (default).")
    args = parser.parse_args(argv)
    try:
        root = benchmark_root()
        verify_manifests(root)
        if args.fetch:
            require(os.getenv("KARYO_BENCH_OFFLINE") != "1", "Fetching is disabled in offline mode")
            fetch(root, args.data_root)
        verify_data(root, args.data_root)
    except (ValueError, TypeError, SyntaxError, OSError, KeyError, BadZipFile) as exc:
        print(f"Verification failed: {exc}", file=sys.stderr)
        return 1
    print("Both archives, 200 JPG/XML pairs, the NPZ and 500 image/label slices match the public locks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
