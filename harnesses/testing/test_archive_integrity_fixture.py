#!/usr/bin/env python3
"""Exercise the actual bounded archive fixture CLI with synthetic trees only."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from types import SimpleNamespace
import zipfile
import zlib

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/archive-integrity-fixture.py"


class ArchiveFixtureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="archive-integrity-tests-")
        self.addCleanup(self.temp.cleanup)
        self.parent = Path(self.temp.name).resolve()
        self.root = self.parent / "fixture"

    def run_tool(self, operation, profile="zip", root=None, code=0):
        target = self.root if root is None else root
        run = subprocess.run([sys.executable, "-I", "-B", str(TOOL), operation,
                              "--root", str(target), "--profile", profile, "--json"],
                             capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, code, run.stdout + run.stderr)
        self.assertFalse(run.stderr, run.stderr)
        self.assertNotIn(str(target), run.stdout)
        result = json.loads(run.stdout)
        self.assertEqual(result["ok"], code == 0)
        self.assertEqual(result["counts"]["findings"], len(result["findings"]))
        return result

    def create(self, profile="zip"):
        self.run_tool("create", profile)
        return json.loads((self.root / "manifest.json").read_bytes())

    @staticmethod
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def stage(self, profile="zip"):
        """Simulate reported outcomes; no real target application is executed."""
        manifest = self.create(profile)
        rows = []
        for case in manifest["cases"]:
            rows.append({"id": case["id"], "status": case["expected_status"]})
            if case["expected_status"] == "done":
                folder = self.root / case["output"] / "published"
                folder.mkdir()
                # Only the built-in valid, fixed, tiny fixtures are read here.
                with zipfile.ZipFile(self.root / case["archive"]) as archive:
                    for member in case["expected_members"]:
                        (folder / member["name"]).write_bytes(archive.read(member["name"]))
        receipt = {"schema": 1, "cases": rows}
        (self.root / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
        return manifest, receipt

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): (self.digest(p), p.stat().st_mtime_ns)
                for p in self.root.rglob("*") if p.is_file()}

    def assert_finding(self, result, code, case=None):
        self.assertIn({"code": code, "case": case}, result["findings"])

    def test_valid_profiles_and_independent_zip_reader(self):
        for profile in ("zip", "cbz"):
            with self.subTest(profile=profile):
                self.root = self.parent / profile
                manifest = self.create(profile)
                self.assertEqual(len(manifest["cases"]), 7 if profile == "zip" else 6)
                for case in manifest["cases"]:
                    src = self.root / case["archive"]
                    self.assertLess(src.stat().st_size, 4096)
                    self.assertEqual(self.digest(src), case["archive_sha256"])
                    with zipfile.ZipFile(src) as archive:
                        self.assertEqual(len(archive.infolist()), 2)
                        first, last = archive.infolist()
                        self.assertFalse(first.flag_bits & 1)
                        self.assertLess(last.file_size, 128)
                        archive.read(first)
                        if case["id"].startswith("valid"):
                            self.assertIsNone(archive.testzip())
                            for member in case["expected_members"]:
                                actual = archive.read(member["name"])
                                self.assertEqual(hashlib.sha256(actual).hexdigest(), member["sha256"])
                                if profile == "cbz":
                                    self.assertEqual(actual[:8], b"\x89PNG\r\n\x1a\n")
                                    # Fixed IHDR and single IDAT contain one scanline.
                                    self.assertEqual(actual[37:41], b"IDAT")
                                    length = int.from_bytes(actual[33:37], "big")
                                    self.assertEqual(len(zlib.decompress(actual[41:41+length])), 5)
                        elif case["id"].startswith("crc"):
                            with self.assertRaises(zipfile.BadZipFile):
                                archive.read(last)
                        elif case["id"] == "short-store":
                            self.assertEqual(last.file_size + 2, last.compress_size)
                        elif case["id"] == "long-store":
                            self.assertEqual(last.file_size - 2, last.compress_size)
                        else:
                            self.assertTrue(last.is_dir())
                            self.assertGreater(last.file_size, 0)

    def test_deterministic_bytes_and_no_existing_root_overwrite(self):
        manifest = self.create()
        before = self.snapshot()
        second = self.parent / "second"
        self.run_tool("create", root=second)
        self.assertEqual((self.root / "manifest.json").read_bytes(),
                         (second / "manifest.json").read_bytes())
        for case in manifest["cases"]:
            self.assertEqual((self.root / case["archive"]).read_bytes(),
                             (second / case["archive"]).read_bytes())
        self.run_tool("create", code=2)
        self.assertEqual(before, self.snapshot())

    def test_valid_simulated_receipts_and_read_only_check_both_profiles(self):
        for profile in ("zip", "cbz"):
            with self.subTest(profile=profile):
                self.root = self.parent / profile
                self.stage(profile)
                before = self.snapshot()
                result = self.run_tool("check", profile)
                self.assertEqual(result, self.run_tool("check", profile))
                self.assertEqual(before, self.snapshot())
                self.assertTrue(all(c["reported_status_matches"] for c in result["cases"]))
                self.assertEqual({c["filesystem"] for c in result["cases"]}, {"verified", "unchanged"})

    def test_wrong_receipt_is_distinct_from_observed_filesystem(self):
        _, receipt = self.stage()
        receipt["cases"][0]["status"] = "canceled"
        (self.root / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
        checked = self.run_tool("check", code=1)
        case = receipt["cases"][0]["id"]
        self.assert_finding(checked, "REPORTED_STATUS", case)
        self.assertEqual(next(c["filesystem"] for c in checked["cases"] if c["id"] == case), "unchanged")

    def test_missing_receipt_and_malformed_receipts(self):
        _, receipt = self.stage()
        file = self.root / "receipt.json"
        file.unlink()
        self.assert_finding(self.run_tool("check", code=1), "ROOT_LAYOUT")
        for raw in (b"{", b'{"schema":1,"schema":1,"cases":[]}',
                    json.dumps({"schema": True, "cases": receipt["cases"]}).encode(),
                    json.dumps({"schema": 1, "cases": receipt["cases"][:-1]}).encode(),
                    json.dumps({"schema": 1, "cases": receipt["cases"] + [receipt["cases"][0]]}).encode(),
                    json.dumps({"schema": 1, "cases": receipt["cases"][:-1] + [receipt["cases"][0]]}).encode(),
                    json.dumps({"schema": 1, "cases": receipt["cases"][:-1] + [{"id": "unknown", "status": "done"}]}).encode(),
                    json.dumps({"schema": 1, "cases": receipt["cases"][:-1] + [{"id": receipt["cases"][-1]["id"], "status": ["done"]}]}).encode()):
            with self.subTest(raw=raw[:20]):
                file.write_bytes(raw)
                self.run_tool("check", code=2)
        receipt["cases"][0]["path"] = "not-allowed"
        file.write_text(json.dumps(receipt), encoding="utf-8")
        self.assert_finding(self.run_tool("check", code=2), "RECEIPT_CASE")

    def test_modified_manifest_never_supplies_paths(self):
        self.stage()
        file = self.root / "manifest.json"
        manifest = json.loads(file.read_bytes())
        manifest["cases"][0]["archive"] = "other-input.zip"
        file.write_text(json.dumps(manifest), encoding="utf-8")
        self.assert_finding(self.run_tool("check", code=1), "MANIFEST_CHANGED")

    def test_archive_change_and_missing_member(self):
        self.stage()
        archive = self.root / "crc-store/input.zip"
        archive.write_bytes(b"unrelated")
        self.assert_finding(self.run_tool("check", code=1), "SOURCE_CHANGED", "crc-store")
        archive.unlink()
        self.assert_finding(self.run_tool("check", code=1), "CASE_LAYOUT", "crc-store")

    def test_negative_residual_and_extra_root_child(self):
        self.stage()
        partial = self.root / "long-store/out/partial"
        partial.mkdir()
        self.assert_finding(self.run_tool("check", code=1), "FAILED_CASE_RESIDUAL", "long-store")
        partial.rmdir()
        (self.root / "extra").mkdir()
        self.assert_finding(self.run_tool("check", code=1), "ROOT_LAYOUT")

    def test_nonoverwrite_sentinel_check(self):
        self.stage()
        path = self.root / "short-store/out/occupied/keep.txt"
        path.write_bytes(b"changed")
        self.assert_finding(self.run_tool("check", code=1), "SENTINEL_CHANGED", "short-store")

    def test_wrong_output_bytes_and_bounded_file_size(self):
        self.stage()
        path = self.root / "valid-store/out/published/first.txt"
        path.write_bytes(b"wrong")
        self.assert_finding(self.run_tool("check", code=1), "RESULT_CONTENT", "valid-store")
        path.write_bytes(b"x" * 4097)
        self.assert_finding(self.run_tool("check", code=1), "OVERSIZE_FILE", "valid-store")

    def test_missing_extra_result_entry_and_result_folder(self):
        self.stage()
        folder = self.root / "valid-store/out/published"
        path = folder / "first.txt"
        original = path.read_bytes()
        path.unlink()
        self.assert_finding(self.run_tool("check", code=1), "RESULT_LAYOUT", "valid-store")
        path.write_bytes(original)
        extra = folder / "unexpected.bin"
        extra.write_bytes(b"synthetic")
        self.assert_finding(self.run_tool("check", code=1), "RESULT_LAYOUT", "valid-store")
        extra.unlink()
        (self.root / "valid-store/out/second").mkdir()
        self.assert_finding(self.run_tool("check", code=1), "SUCCESS_RESULT_COUNT", "valid-store")

    def test_many_children_bounded(self):
        self.stage()
        folder = self.root / "long-store/out"
        for index in range(17):
            (folder / f"tiny-{index}").mkdir()
        self.assert_finding(self.run_tool("check", code=1), "TOO_MANY_CHILDREN", "long-store")

    def test_hardlinked_input_refused_even_with_matching_bytes(self):
        self.stage()
        original = self.root / "crc-store/input.zip"
        outside = self.parent / "same-bytes.zip"
        outside.write_bytes(original.read_bytes())
        original.unlink()
        try:
            os.link(outside, original)
        except OSError:
            self.skipTest("Hardlinks are unavailable on this filesystem")
        self.assert_finding(self.run_tool("check", code=1), "UNSAFE_FILE", "crc-store")

    def test_linked_result_folder_and_linked_create_parent_refused(self):
        self.stage()
        original = self.root / "valid-store/out/published"
        outside = self.parent / "outside"
        original.rename(outside)
        try:
            original.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("Directory symlinks are unavailable")
        self.assert_finding(self.run_tool("check", code=1), "UNSAFE_DIRECTORY", "valid-store")
        linked_parent = self.parent / "linked-parent"
        linked_parent.symlink_to(outside, target_is_directory=True)
        self.run_tool("create", root=linked_parent / "must-not-create", code=2)
        self.assertFalse((outside / "must-not-create").exists())

    def test_symlinked_source_refused(self):
        self.stage()
        original = self.root / "crc-store/input.zip"
        target = self.parent / "same-bytes.zip"
        original.rename(target)
        try:
            original.symlink_to(target)
        except OSError:
            self.skipTest("File symlinks are unavailable")
        self.assert_finding(self.run_tool("check", code=1), "UNSAFE_FILE", "crc-store")

    def test_linked_root_refused_and_reparse_attribute_detected(self):
        # Synthetic attribute proves the classifier, not native junction traversal.
        spec = importlib.util.spec_from_file_location("archive_fixture", TOOL)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertTrue(module.linked(SimpleNamespace(st_mode=stat.S_IFDIR,
                            st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)))
        self.stage()
        linked_root = self.parent / "linked-root"
        try:
            linked_root.symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("Directory symlinks are unavailable")
        self.assert_finding(self.run_tool("check", root=linked_root, code=1), "UNSAFE_DIRECTORY")

    @staticmethod
    def tool_module():
        spec = importlib.util.spec_from_file_location("archive_fixture_stat", TOOL)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    @staticmethod
    def synthetic_stat(**changes):
        fields = dict(st_mode=stat.S_IFREG | 0o666, st_dev=42, st_ino=123,
                      st_size=23, st_nlink=1, st_mtime_ns=100,
                      st_birthtime_ns=50, st_ctime_ns=50, st_file_attributes=0x20)
        fields.update(changes)
        return SimpleNamespace(**fields)

    def test_windows_cross_api_identity_uses_birthtime_not_unlike_ctime(self):
        module = self.tool_module()
        path_stat = self.synthetic_stat(st_mode=stat.S_IFREG | 0o777)
        handle_stat = self.synthetic_stat(st_ctime_ns=80)
        path_id, path_snapshot = module.regular_snapshot(path_stat, True)
        handle_id, handle_snapshot = module.regular_snapshot(handle_stat, True)
        self.assertEqual(path_id, handle_id)
        self.assertNotEqual(path_snapshot, handle_snapshot)
        for changed in (dict(st_dev=43), dict(st_ino=124), dict(st_size=24),
                        dict(st_mtime_ns=101), dict(st_birthtime_ns=51),
                        dict(st_mode=stat.S_IFREG | 0o444), dict(st_file_attributes=0x21)):
            with self.subTest(changed=changed):
                self.assertNotEqual(path_id, module.regular_snapshot(
                    self.synthetic_stat(**changed), True)[0])
        # Same-API metadata changes still invalidate the read.
        self.assertNotEqual(handle_snapshot, module.regular_snapshot(
            self.synthetic_stat(st_ctime_ns=81), True)[1])
        self.assertNotEqual(path_snapshot, module.regular_snapshot(
            self.synthetic_stat(st_mode=stat.S_IFREG | 0o666), True)[1])

    def test_windows_unavailable_identity_and_unsafe_stat_fail_closed(self):
        module = self.tool_module()
        for field in ("st_dev", "st_ino", "st_birthtime_ns", "st_file_attributes"):
            with self.subTest(field=field):
                info = self.synthetic_stat()
                delattr(info, field)
                with self.assertRaises(module.Finding) as raised:
                    module.regular_snapshot(info, True)
                self.assertEqual(raised.exception.code, "FILE_IDENTITY_UNAVAILABLE")
        for changes in (dict(st_dev=0), dict(st_ino=0)):
            with self.assertRaises(module.Finding) as raised:
                module.regular_snapshot(self.synthetic_stat(**changes), True)
            self.assertEqual(raised.exception.code, "FILE_IDENTITY_UNAVAILABLE")
        for changes in (dict(st_nlink=2), dict(st_mode=stat.S_IFLNK),
                        dict(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)):
            with self.assertRaises(module.Finding) as raised:
                module.regular_snapshot(self.synthetic_stat(**changes), True)
            self.assertEqual(raised.exception.code, "UNSAFE_FILE")

    def test_posix_cross_api_mode_and_ctime_remain_required(self):
        module = self.tool_module()
        before = module.regular_snapshot(self.synthetic_stat(), False)
        for changes in (dict(st_mode=stat.S_IFREG | 0o777), dict(st_ctime_ns=80)):
            self.assertNotEqual(before[0], module.regular_snapshot(
                self.synthetic_stat(**changes), False)[0])

    def test_actual_rewritten_file_and_same_handle_metadata_change(self):
        module = self.tool_module()
        path = self.parent / "edited.txt"
        path.write_bytes(b"first version")
        path.write_bytes(b"current version")
        os.utime(path, ns=(1_700_000_000_000_000_000, 1_700_000_002_000_000_000))
        self.assertEqual(module.regular_bytes(path, 64), b"current version")
        # Simulate a metadata change only in the second handle snapshot;
        # the real file, path and read remain exactly the owned fixture.
        actual_fstat = os.fstat
        count = 0

        def changed_fstat(fd):
            nonlocal count
            value = actual_fstat(fd)
            count += 1
            if count != 2:
                return value
            fields = {name: getattr(value, name) for name in (
                "st_mode", "st_dev", "st_ino", "st_size", "st_nlink", "st_mtime_ns", "st_ctime_ns")}
            for name in ("st_file_attributes", "st_birthtime_ns"):
                if hasattr(value, name):
                    fields[name] = getattr(value, name)
            fields["st_ctime_ns"] += 100
            return SimpleNamespace(**fields)

        with mock.patch.object(module.os, "fstat", side_effect=changed_fstat):
            with self.assertRaises(module.Finding) as raised:
                module.regular_bytes(path, 64)
        self.assertEqual(raised.exception.code, "FILE_CHANGED")
        self.assertEqual(count, 2)
        self.assertEqual(path.read_bytes(), b"current version")

    def test_relative_root_refused_without_path_disclosure(self):
        result = self.run_tool("create", root=Path("relative-fixture"), code=2)
        self.assert_finding(result, "ABSOLUTE_LOCAL_ROOT_REQUIRED")


if __name__ == "__main__":
    unittest.main()
