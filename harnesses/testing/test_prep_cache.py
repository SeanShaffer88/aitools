"""CLI tests for Prep Cache. All fixtures are synthetic."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TOOL = Path(__file__).resolve().parents[2] / "tools" / "testing" / "prep-cache.py"
SPEC = importlib.util.spec_from_file_location("prep_cache", TOOL)
pc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pc)


class PrepCacheTests(unittest.TestCase):
    def setUp(self):
        context = tempfile.TemporaryDirectory()
        self.addCleanup(context.cleanup)
        self.root = Path(context.name).resolve()
        self.a = self.root / "a.txt"
        self.a.write_bytes(b" beta\r\nAlpha\nAlpha\n\n")

    def cli(self, *args, success=True):
        result = subprocess.run([sys.executable, str(TOOL), "--root", str(self.root), *args],
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        if success:
            return json.loads(result.stdout)
        self.assertEqual(result.stdout, "")

    def test_reuse_rebuild_and_data_arguments(self):
        first = self.cli("--source", "a.txt")
        self.assertEqual(first["cache"], "miss")
        self.assertEqual(first["fixture_index"], {"a.txt": ["Alpha", "beta"]})
        self.assertEqual(self.cli("--source", "a.txt"), dict(first, cache="hit"))
        self.assertEqual(self.cli("--source", "a.txt", "--rebuild"), dict(first, cache="rebuilt"))
        lower = self.cli("--source", "a.txt", "--case", "lower")
        self.assertNotEqual(lower["key"], first["key"])
        self.assertEqual(lower["fixture_index"]["a.txt"], ["alpha", "beta"])

    def test_source_version_platform_and_order(self):
        (self.root / "b.txt").write_bytes(b"Gamma\n")
        first = self.cli("--source", "a.txt", "--source", "b.txt")
        reverse = self.cli("--source", "b.txt", "--source", "a.txt")
        self.assertEqual(reverse, dict(first, cache="hit"))
        self.a.write_bytes(b"delta\n")
        changed = self.cli("--source", "a.txt", "--source", "b.txt")
        self.assertNotEqual(changed["key"], first["key"])
        with patch.object(pc, "GENERATOR_VERSION", "next"):
            self.assertNotEqual(pc.run(self.root, ["a.txt", "b.txt"], "preserve", False)["key"],
                                changed["key"])
        with patch.object(pc.sys, "platform", "alternate"):
            self.assertNotEqual(pc.run(self.root, ["a.txt", "b.txt"], "preserve", False)["key"],
                                changed["key"])

    def test_repairs_bad_schema_key_digest_and_json(self):
        first = self.cli("--source", "a.txt")
        entry = self.root / pc.CACHE / (first["key"] + ".json")
        good = json.loads(entry.read_bytes())
        for change in ({"schema": True}, {"key": "stale"}, {"sha256": "wrong"},
                       {"index": {"a.txt": ["modified"]}}, {"index": "unexpected"}):
            entry.write_bytes(pc.json_bytes(dict(good, **change)))
            self.assertEqual(self.cli("--source", "a.txt"), first)
        for damaged in (b"{", b"[" * 1500, b"x" * (pc.MAX_ENTRY_BYTES + 1)):
            entry.write_bytes(damaged)
            self.assertEqual(self.cli("--source", "a.txt"), first)
        self.assertEqual(json.loads(entry.read_bytes()), good)

    def test_invalid_and_oversized_sources(self):
        for name in ("../a.txt", "a.txt/../a.txt", "/a.txt", "C:/a.txt", r"..\a.txt",
                     "CON.txt", "a.txt:other", "README.md", "absent.txt"):
            with self.subTest(name=name):
                self.cli("--source", name, success=False)
        self.cli("--source", "a.txt", "--source", "A.txt", success=False)
        self.a.write_bytes(b"x" * (pc.MAX_SOURCE_BYTES + 1))
        self.cli("--source", "a.txt", success=False)
        for content in (b"cat file", b"/etc/settings", b"cafe\xff",
                        b"\n".join(str(i).encode() for i in range(513))):
            self.a.write_bytes(content)
            self.cli("--source", "a.txt", success=False)

    def test_hardlinks_are_rejected(self):
        link = self.root / "link.txt"
        os.link(self.a, link)
        self.cli("--source", "link.txt", success=False)

    def test_cache_capacity_returns_uncached_without_eviction(self):
        cache = self.root / pc.CACHE
        cache.mkdir()
        for i in range(pc.MAX_ENTRIES):
            (cache / f"placeholder-{i}").touch()
        result = self.cli("--source", "a.txt")
        self.assertEqual(result["cache"], "uncached")
        self.assertEqual(len(list(cache.iterdir())), pc.MAX_ENTRIES)
        self.assertEqual(result["fixture_index"]["a.txt"], ["Alpha", "beta"])

    def test_symlinks_rejected_when_supported(self):
        link = self.root / "link.txt"
        try:
            link.symlink_to(self.a)
        except OSError as exc:
            self.skipTest(f"test machine cannot create symlinks: {exc}")
        self.cli("--source", "link.txt", success=False)
        first = self.cli("--source", "a.txt")
        entry = self.root / pc.CACHE / (first["key"] + ".json")
        entry.unlink()
        entry.symlink_to(self.a)
        before = self.a.read_bytes()
        self.cli("--source", "a.txt", success=False)
        self.cli("--source", "a.txt", "--rebuild", success=False)
        self.assertEqual(self.a.read_bytes(), before)

    @unittest.skipUnless(sys.platform == "win32", "Windows junction fixture")
    def test_windows_junctions_are_rejected(self):
        target = self.root / "target"
        target.mkdir()
        (target / "fixture.txt").write_bytes(b"fixture")
        link = self.root / pc.CACHE
        result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(target)],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        try:
            self.cli("--source", f"{pc.CACHE}/fixture.txt", success=False)
            self.cli("--source", "a.txt", success=False)
        finally:
            link.rmdir()
        self.assertEqual((target / "fixture.txt").read_bytes(), b"fixture")


if __name__ == "__main__":
    unittest.main()
