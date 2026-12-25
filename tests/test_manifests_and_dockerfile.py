"""Check dataset locks, portable release paths, and the offline container setup."""

import ipaddress
import re
import unittest

from karyo_eval_bench._resources import benchmark_root
from karyo_eval_bench.manifests import relative_path, verify_manifests


class ManifestAndDockerTests(unittest.TestCase):
    def test_locked_sets_and_checksums(self):
        verify_manifests(benchmark_root())

    def test_relative_paths_reject_absolute_paths_and_traversal(self):
        for invalid in (f"{chr(47)}example", "a/../b", r"a\b", "C:/b"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                relative_path(invalid)

    def test_dockerfile_has_offline_default_and_numeric_non_root_user(self):
        root = benchmark_root()
        contents = (root / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("FROM python:3.12-slim-bookworm", contents)
        for assignment in ("PYTHONDONTWRITEBYTECODE=1", "PYTHONUNBUFFERED=1", "KARYO_BENCH_OFFLINE=1"):
            self.assertIn(assignment, contents)
        self.assertRegex(contents, r"(?m)^USER [1-9][0-9]*:[1-9][0-9]*$")
        self.assertIn('ENTRYPOINT ["python3", "-m", "karyo_eval_bench"]', contents)
        self.assertIn('CMD ["--verify-all"]', contents)
        self.assertNotRegex(contents, r"(?mi)^\s*(RUN|ADD)\b")
        self.assertTrue((root / ".dockerignore").is_file())

    def test_release_paths_and_ip_addresses_are_portable(self):
        root = benchmark_root()
        local_roots = ("Users", "home", "private", "tmp", "Volumes", "mnt", "var/folders", "opt/homebrew")
        root_pattern = "|".join(local_roots)
        absolute = re.compile(rf"(?<![\w:/])/(?:{root_pattern})/|\b[A-Za-z]:\\[^\s\"']+")
        ip_literal = re.compile(r"(?<![\w.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![\w.])")
        approved_text = {".gitignore", ".dockerignore", "Dockerfile", "LICENSE", "SHA256SUMS"}
        for path in root.rglob("*"):
            relative = path.relative_to(root)
            if not path.is_file() or any(part in {".git", "__pycache__"} for part in relative.parts):
                continue
            if path.suffix not in {".py", ".md", ".json", ".jsonl", ".csv", ".toml"} and path.name not in approved_text:
                continue
            with self.subTest(file=relative):
                content = path.read_text(encoding="utf-8")
                self.assertIsNone(absolute.search(content))
                for match in ip_literal.finditer(content):
                    try:
                        address = ipaddress.ip_address(match.group())
                    except ValueError:
                        continue
                    self.assertTrue(address.is_global)
