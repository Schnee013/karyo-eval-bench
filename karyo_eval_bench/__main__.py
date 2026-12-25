"""Offline command-line checks for the packaged benchmark."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from zipfile import BadZipFile

from . import __version__
from ._resources import benchmark_root
from .ledger import verify_ledgers, verify_smoke
from .manifests import require, verify_data, verify_manifests
from .verify_gates import build_valid_46xy_fixture, verify_receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verify the deterministic Phase 0 benchmark release.")
    parser.add_argument("--version", action="version", version=__version__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--selftest", action="store_true", help="Exercise conservation and release counterexamples.")
    mode.add_argument("--verify-manifests", action="store_true", help="Check cohort metadata and all locked entries.")
    mode.add_argument("--verify-ledgers", action="store_true", help="Check state and metric accounting.")
    mode.add_argument("--smoke", action="store_true", help="Verify the 20-spread receipts and 50-cluster slice.")
    mode.add_argument("--verify-all", action="store_true", help="Run all verification modes.")
    parser.add_argument("--data-root", type=Path, help="Verify hashes against archives and extracted public data.")
    args = parser.parse_args(argv)
    if not any((args.selftest, args.verify_manifests, args.verify_ledgers, args.smoke, args.verify_all)):
        if args.data_root:
            parser.error("--data-root requires --verify-manifests, --smoke or --verify-all")
        parser.print_help()
        return 0
    if args.data_root and (args.selftest or args.verify_ledgers):
        parser.error("--data-root requires --verify-manifests, --smoke or --verify-all")

    try:
        root = benchmark_root()
        if args.selftest or args.verify_all:
            receipt = build_valid_46xy_fixture()
            require(verify_receipt(receipt).passed, "Valid 46,XY fixture was rejected")
            receipt["unresolved_review_flags"].append("synthetic_ambiguous_split")
            require(not verify_receipt(receipt).passed, "Unresolved 46,XY fixture passed")
            print("Self-test passed.")
        if args.verify_manifests or args.smoke or args.verify_all:
            verify_manifests(root)
            print("Cohort manifest checks passed.")
        if args.verify_ledgers or args.verify_all:
            verify_ledgers(root)
            print("Four-state ledger checks passed.")
        if args.smoke or args.verify_all:
            smoke = verify_smoke(root)
            print(f"Smoke checks passed for {len(smoke['tseng_spreads'])} spreads and {len(smoke['remya_clusters'])} clusters.")
        if args.data_root:
            verify_data(root, args.data_root, smoke_only=args.smoke)
            print("Public data SHA-256 checks passed.")
    except (ValueError, TypeError, SyntaxError, OSError, KeyError, BadZipFile) as exc:
        print(f"Verification failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
