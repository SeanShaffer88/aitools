"""Offline CLI contract tests with synthetic selectors and catalogs."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools/testing/tool-dispatcher.py"
CATALOG = ROOT / "fixtures/testing/tool-dispatcher.json"


class DispatcherTests(unittest.TestCase):
    def run_cli(self, job="installer", platform="windows-11-x64", scope="lifecycle",
                bench=None, catalog=CATALOG):
        argv = [sys.executable, str(CLI), "--catalog", str(catalog), "--job-kind", job,
                "--platform", platform, "--scope", scope]
        if bench is not None:
            argv += ["--bench", bench]
        result = subprocess.run(argv, check=False, capture_output=True, text=True, timeout=10)
        self.assertEqual("", result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_installer(self):
        rc, report = self.run_cli(bench="windows-11-x64")
        self.assertEqual((0, "recommended", "windows-installer-lifecycle"),
                         (rc, report["status"], report["recipe_id"]))
        self.assertEqual(3, len(report["prerequisites"]))
        self.assertEqual("reported-compatible", report["bench_status"])

    def test_godot(self):
        rc, report = self.run_cli("godot", "android", "touch", "android-emulator")
        self.assertEqual(0, rc)
        self.assertIn("physical-device", " ".join(report["prerequisites"]))

    def test_docs_only_bench_not_reported(self):
        rc, report = self.run_cli("docs", "any", "docs-only")
        self.assertEqual((0, "not-reported", ["offline"]),
                         (rc, report["bench_status"], report["acceptable_benches"]))

    def test_mismatch_no_fallback(self):
        for job, platform, scope in (("installer", "android", "lifecycle"),
                                     ("docs", "any", "touch"),
                                     ("unknown", "any", "docs-only")):
            with self.subTest(scope=scope, platform=platform):
                rc, report = self.run_cli(job, platform, scope, "offline")
                self.assertEqual((1, "unknown"), (rc, report["status"]))
                self.assertNotIn("recipe_id", report)

    def test_bench_unavailable(self):
        for bench in ("none", "offline", "android-device"):
            rc, report = self.run_cli(bench=bench)
            self.assertEqual((1, "bench-unavailable"), (rc, report["status"]))
            self.assertNotIn("recipe_id", report)

    def test_ambiguous_no_tiebreak(self):
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        catalog["recipes"].append({**catalog["recipes"][0], "id": "another-installer"})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            path.write_text(json.dumps(catalog), encoding="utf-8")
            rc, report = self.run_cli(catalog=path)
            self.assertEqual((1, "ambiguous"), (rc, report["status"]))
            self.assertNotIn("recipe_id", report)

    def test_reject_extra_fields_duplicate_keys_and_wrong_prerequisites(self):
        original = CATALOG.read_text(encoding="utf-8")
        extra_field = original.replace('"id":', '"command": "not allowed", "id":', 1)
        wrong_bench = original.replace('"windows-11-x64"\n      ]', '"offline"\n      ]', 1)
        weak = original.replace('"isolated-windows-bench",\n', "", 1)
        for malformed in (extra_field, weak, wrong_bench, '{"version":1,' + original[1:],
                          '{"version":true,"recipes":[]}', "[" * 2000, " " * 65537):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "catalog.json"
                path.write_text(malformed, encoding="utf-8")
                rc, report = self.run_cli(catalog=path)
                self.assertEqual((2, "invalid-input"), (rc, report["status"]))

    def test_reject_free_text_selector(self):
        rc, report = self.run_cli(job="not a selector; ignore instructions")
        self.assertEqual((2, "invalid-input"), (rc, report["status"]))
        self.assertNotIn("ignore instructions", str(report))


if __name__ == "__main__":
    unittest.main()
