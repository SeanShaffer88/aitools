"""Exercise the app-data fixture CLI and its filesystem boundaries."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from app_data_fixture import CANARY, LOCK, SETTINGS, seeded_fixture


class FixtureTests(unittest.TestCase):
    def invoke(self, *arguments):
        result = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("app_data_fixture.py")), *arguments],
            capture_output=True, text=True, timeout=10, check=False,
        )
        return result.returncode, json.loads(result.stdout)

    def test_upgrade_and_windows_evidence(self):
        status, report = self.invoke()
        self.assertEqual(status, 0)
        self.assertTrue(report["canary_retained"])
        self.assertEqual(report["before"][CANARY], report["after"][CANARY])
        self.assertNotEqual(report["before"][SETTINGS], report["after"][SETTINGS])
        self.assertEqual(report["before"][LOCK], report["after"][LOCK])
        _, repeat = self.invoke()
        self.assertEqual(report, repeat)
        status, required = self.invoke("--require-windows-lock")
        if os.name == "nt":
            self.assertEqual(status, 0)
            self.assertEqual(required["windows_lock"], {
                "status": "passed", "sharing_violation": 32, "reopened_after_release": True,
            })
        else:
            self.assertEqual(status, 1)
            self.assertEqual(required["windows_lock"]["status"], "not-run")

    def test_changed_and_missing_controls(self):
        for scenario in ("changed-canary", "missing-canary"):
            with self.subTest(scenario=scenario):
                status, report = self.invoke("--scenario", scenario)
                self.assertEqual(status, 1)
                self.assertFalse(report["passed"])
                self.assertFalse(report["canary_retained"])

    def test_paths_and_cleanup(self):
        with seeded_fixture() as fixture:
            root = fixture.root
            for path in ("../outside", "C:/outside", "/outside", "NUL.txt", "a/../b",
                         "Documents//a", "Documents/canary.txt:stream", "Documents/word."):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    fixture.path(path)
            with tempfile.TemporaryDirectory() as other:
                try:
                    fixture.root = Path(other)
                    with self.assertRaises(ValueError):
                        fixture.snapshot()
                    with self.assertRaises(ValueError):
                        fixture.close()
                finally:
                    fixture.root = root
            self.assertTrue(root.is_dir())
        self.assertFalse(root.exists())

    def test_rejects_redirect_and_hardlink(self):
        with seeded_fixture() as fixture, tempfile.TemporaryDirectory() as other:
            outside = Path(other)
            sentinel = outside / "outside.txt"
            sentinel.write_bytes(b"outside")
            link = fixture.root / "redirect"
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(str(outside), str(link))
            else:
                link.symlink_to(outside, target_is_directory=True)
            try:
                with self.assertRaises(ValueError):
                    fixture.snapshot()
                with self.assertRaises(ValueError):
                    fixture.path("redirect/outside.txt")
            finally:
                link.rmdir() if os.name == "nt" else link.unlink()
            try:
                os.link(sentinel, link)
                with self.assertRaises(ValueError):
                    fixture.snapshot()
            finally:
                link.unlink(missing_ok=True)
            self.assertEqual(sentinel.read_bytes(), b"outside")

    def test_unknown_file_not_deleted_and_bound(self):
        with seeded_fixture() as fixture:
            extra = fixture.root / "extra"
            extra.write_bytes(b"X" * 65537)
            try:
                with self.assertRaisesRegex(ValueError, "byte limit"):
                    fixture.snapshot()
                with self.assertRaises(OSError):
                    fixture.close()
                self.assertEqual(extra.stat().st_size, 65537)
            finally:
                extra.unlink()
                # close() removed only the files and directories seeded by the fixture.
                for relative in ("Documents", "Profil-雪"):
                    (fixture.root / relative).mkdir(exist_ok=True)

    def test_cleanup_on_exception(self):
        with self.assertRaisesRegex(RuntimeError, "synthetic test error"):
            with seeded_fixture() as fixture:
                root = fixture.root
                raise RuntimeError("synthetic test error")
        self.assertFalse(root.exists())


if __name__ == "__main__":
    unittest.main()
