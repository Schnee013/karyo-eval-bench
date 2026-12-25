"""Locate the source checkout or installed benchmark resources."""

from pathlib import Path
import site
import sys


def benchmark_root():
    source = Path(__file__).resolve().parent.parent
    if (source / "manifests/public_cohorts.json").is_file():
        return source
    for prefix in (Path(sys.prefix), Path(site.getuserbase())):
        installed = prefix / "share/karyo-eval-bench"
        if (installed / "manifests/public_cohorts.json").is_file():
            return installed
    raise FileNotFoundError("Benchmark resources are missing")
