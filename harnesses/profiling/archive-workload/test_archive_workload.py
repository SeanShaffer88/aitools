#!/usr/bin/env python3
"""Tiny synthetic workload/verification tests; no target executable."""
import io
import json
from pathlib import Path
import subprocess
import struct
import sys
import tempfile
import unittest
import warnings
import zipfile

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "archive_workload.py"


class ArchiveWorkload(unittest.TestCase):
    def run_tool(self, root, operation, *args, code=0):
        p = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), operation,
                            "--root", str(root), *args],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        self.assertEqual(p.stderr, "")
        report = json.loads(p.stdout)
        self.assertEqual(report["ok"], code == 0)
        return report

    def test_reference_tiny_timing_and_integrity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "work"
            report = self.run_tool(root, "reference", "--trials", "2")
            self.assertEqual(report["classification"], "python-stdlib-reference-only")
            self.assertEqual(len(report["runs"]), 2)
            self.assertEqual(report["peak_memory"], "not measured")
            manifest = json.loads((root / "manifest.json").read_text("ascii"))
            self.assertEqual(len(manifest["files"]), 21)
            self.assertEqual(manifest["payload_bytes"], 74752)
            for t in report["runs"]:
                self.assertEqual(t["proof"]["zip"]["files_verified"], 21)
                self.assertTrue(t["proof"]["zip"]["empty_directory_present"])
                self.assertTrue(t["proof"]["tree"]["empty_directory_present"])
                self.assertIn("wall_ms", t["compression"])
            for group in ("compression", "extraction", "verification"):
                self.assertIn("median_ms", report["summary"][group])
            trial = root / "trial-01"
            # Independent known file contents and exact archive/tree verification.
            self.assertEqual((root / "source" / "empty.txt").read_bytes(), b"")
            self.assertTrue((trial / "extracted" / "empty-dir").is_dir())
            with zipfile.ZipFile(trial / "result.zip") as z:
                self.assertIsNone(z.testzip())
                self.assertIn("unicode/naïve-日本語.txt", z.namelist())
                self.assertEqual(z.read("empty.txt"), b"")
            self.assertEqual((trial / "result.zip").read_bytes(),
                             (root / "trial-02" / "result.zip").read_bytes())

    def test_fixed_fixture_independent_checks_and_refusals(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "work"
            self.run_tool(root, "create")
            manifest = json.loads((root / "manifest.json").read_text("ascii"))
            original = (root / "manifest.json").read_bytes()
            self.run_tool(root, "create", code=2)
            self.assertEqual((root / "manifest.json").read_bytes(), original)
            archive = root / "result.zip"

            def write_archive(*, empty=True, bad_hash=False, unsafe=False):
                with zipfile.ZipFile(archive, "w") as z:
                    for f in manifest["files"]:
                        data = (root / "source" / f["name"]).read_bytes()
                        if bad_hash and f["name"] == "payload/large-text.txt":
                            data = bytes([data[0] ^ 1]) + data[1:]
                        z.writestr(f["name"], data, compress_type=zipfile.ZIP_DEFLATED)
                    if empty:
                        z.writestr("empty-dir/", b"")
                    if unsafe:
                        z.writestr("../escaped.txt", b"inert rejected input")

            write_archive()
            self.assertEqual(self.run_tool(root, "check-zip")["proof"]["files_verified"], 21)
            write_archive(empty=False)
            self.assertEqual(self.run_tool(root, "check-zip", code=1)["finding"], "ZIP_MISSING_EMPTY_DIRECTORY")
            weak = self.run_tool(root, "check-zip", "--directory-policy", "files-only")
            self.assertFalse(weak["proof"]["empty_directory_present"])
            # A folder-drop layout is an explicit contract, not automatic name stripping.
            with zipfile.ZipFile(archive, "w") as z:
                for f in manifest["files"]:
                    z.writestr("source/" + f["name"], (root / "source" / f["name"]).read_bytes())
                z.writestr("source/empty-dir/", b"")
            self.run_tool(root, "check-zip", code=1)
            self.assertTrue(self.run_tool(root, "check-zip", "--name-layout", "source-folder")["proof"]["empty_directory_present"])
            write_archive(bad_hash=True)
            self.assertEqual(self.run_tool(root, "check-zip", code=1)["finding"], "ZIP_MEMBER_HASH")
            write_archive(unsafe=True)
            self.assertEqual(self.run_tool(root, "check-zip", code=1)["finding"], "ZIP_UNEXPECTED_NAME")
            self.assertFalse((Path(temp) / "escaped.txt").exists())
            # A forged EOCD count must not allow zipfile to parse more records.
            write_archive()
            corrupt = bytearray(archive.read_bytes())
            struct.pack_into("<HH", corrupt, len(corrupt) - 22 + 8, 1, 1)
            archive.write_bytes(corrupt)
            self.assertEqual(self.run_tool(root, "check-zip", code=1)["finding"],
                             "ZIP_CENTRAL_DIRECTORY_LIMIT")


            output = root / "extracted"
            output.mkdir()
            for d in sorted(manifest["directories"], key=lambda n: (n.count("/"), n)):
                (output / d).mkdir()
            for f in manifest["files"]:
                (output / f["name"]).write_bytes((root / "source" / f["name"]).read_bytes())
            self.assertEqual(self.run_tool(root, "check-tree")["proof"]["files_verified"], 21)
            (output / "empty-dir").rmdir()
            self.run_tool(root, "check-tree", code=1)
            self.assertFalse(self.run_tool(root, "check-tree", "--directory-policy", "files-only")
                             ["proof"]["empty_directory_present"])
            (output / "empty.txt").write_bytes(b"changed")
            self.run_tool(root, "check-tree", "--directory-policy", "files-only", code=1)
            write_archive()
            (root / "source" / "empty.txt").write_bytes(b"changed")
            self.run_tool(root, "check-zip", code=1)

    def test_duplicate_and_link_metadata_are_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "work"
            self.run_tool(root, "create")
            manifest = json.loads((root / "manifest.json").read_text("ascii"))
            archive = root / "result.zip"
            with zipfile.ZipFile(archive, "w") as z:
                for f in manifest["files"]:
                    z.writestr(f["name"], (root / "source" / f["name"]).read_bytes())
                z.writestr("empty-dir/", b"")
                # A case-conflicting name is outside the fixed roster and refused.
                z.writestr("EMPTY.TXT", b"")
            self.run_tool(root, "check-zip", code=1)
            with zipfile.ZipFile(archive, "w") as z:
                for f in manifest["files"]:
                    z.writestr(f["name"], (root / "source" / f["name"]).read_bytes())
                z.writestr("empty-dir/", b"")
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    z.writestr("empty.txt", b"")
            self.assertEqual(self.run_tool(root, "check-zip", code=1)["finding"], "ZIP_DUPLICATE_NAME")
            with zipfile.ZipFile(archive, "w") as z:
                for f in manifest["files"]:
                    info = zipfile.ZipInfo(f["name"])
                    info.create_system = 3
                    info.external_attr = (0o120777 if f["name"] == "empty.txt" else 0o100644) << 16
                    z.writestr(info, (root / "source" / f["name"]).read_bytes())
                z.writestr("empty-dir/", b"")
            self.assertEqual(self.run_tool(root, "check-zip", code=1)["finding"], "ZIP_FILE_METADATA")

    def test_bad_options_do_not_create(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "work"
            self.run_tool(root, "reference", "--trials", "6", code=2)
            self.run_tool(root, "create", "--directory-policy", "files-only", code=2)
            self.assertFalse(root.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
