#!/usr/bin/env python3
from pathlib import Path
import subprocess
import json
import shutil
import unittest
# -I isolates environment but removes this directory from sys.path.
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixtures import generated_fixtures, MIB, _syncsafe
from compare import compare, Observation

class FixturesTest(unittest.TestCase):
    def test_default_structure_and_cleanup(self):
        with generated_fixtures() as items:
            self.assertEqual(len(items), 8)
            root = items[0].path.parent
            self.assertEqual(len(list(root.iterdir())), len(items))
            for f in items:
                self.assertTrue(f.path.is_file())
                self.assertEqual(f.path.parent, root)
                data = f.path.read_bytes()
                if f.container == "mp3":
                    self.assertEqual(data[:3], b"ID3")
                    self.assertEqual(data[6:10], _syncsafe(f.payload_bytes))
                else:
                    self.assertEqual(data[:8], b"fLaC\0\0\0\x22")
                    if f.kind in ("art","padding"):
                        pos = 4
                        while True:
                            kind = data[pos]
                            size = int.from_bytes(data[pos+1:pos+4], "big")
                            if kind & 128:
                                self.assertEqual(size, f.payload_bytes)
                                break
                            pos += 4 + size
                if f.kind == "art":
                    self.assertIn(b"\x89PNG\r\n\x1a\n", data)
                if f.expected_title is not None:
                    probe=shutil.which("ffprobe")
                    self.assertIsNotNone(probe,"ffprobe required with FFmpeg")
                    completed=subprocess.run([probe,"-v","error","-protocol_whitelist","file,pipe","-show_entries","format_tags=title,artist:stream=codec_name","-of","json",str(f.path)],
                                             capture_output=True,text=True,timeout=10)
                    self.assertEqual(completed.returncode,0,completed.stderr)
                    result=json.loads(completed.stdout)
                    tags={k.lower(): v for k,v in result["format"]["tags"].items()}
                    self.assertEqual(tags["title"],f.expected_title)
                    self.assertEqual(tags["artist"],f.expected_artist)
                    self.assertEqual(result["streams"][0]["codec_name"],f.container)
            self.assertTrue(root.exists())
        self.assertFalse(root.exists())

    @unittest.skipUnless("--boundary" in sys.argv, "explicit manual boundary suite")
    def test_large_boundary_cleanup(self):
        with generated_fixtures(boundary_suite=True) as items:
            root = items[0].path.parent
            self.assertEqual(len(items), 29)
            for fmt in ("flac", "mp3"):
                sizes = {f.payload_bytes for f in items if f.container == fmt and f.kind == "padding"}
                self.assertTrue({4*MIB-1, 4*MIB, 4*MIB+1}.issubset(sizes))
            self.assertLess(sum(f.path.stat().st_size for f in items), 150*MIB)
        self.assertFalse(root.exists())

    def test_exception_cleanup_and_invalid_selector(self):
        with self.assertRaises(ValueError):
            with generated_fixtures(boundary_suite=1):
                self.fail("non-Boolean selector accepted")
        with self.assertRaisesRegex(RuntimeError, "owned test"):
            with generated_fixtures() as items:
                root = items[0].path.parent
                raise RuntimeError("owned test")
        self.assertFalse(root.exists())

    def test_comparator_first_measured_counters_and_drift(self):
        sequence = iter([Observation("same", (0,)), Observation("same", (1,)), Observation("drift", (2,))])
        candidate = iter([Observation("same", (3,)), Observation("same", (4,)), Observation("same", (5,))])
        result = compare(lambda: next(sequence), lambda: next(candidate), trials=2)
        self.assertFalse(result.equivalent)
        self.assertEqual(result.reference_counters, (1,))
        self.assertEqual(result.candidate_counters, (4,))

    def test_comparator_exact_null_and_status(self):
        r = lambda: Observation(("ok", "Title", None), (20, 30))
        c = lambda: Observation(("ok", "Title", None), (10, 20))
        self.assertTrue(compare(r, c, trials=2).equivalent)
        self.assertFalse(compare(r, lambda: Observation(("ok", "Title", ""), (10,20))).equivalent)
        self.assertFalse(compare(r, lambda: Observation(("unavailable", None, None))).equivalent)
        with self.assertRaises(ValueError):
            compare(r, c, trials=51)
        with self.assertRaises(ValueError):
            compare(r, c, trials=True)

if __name__ == "__main__":
    if "--boundary" in sys.argv:
        # Evaluated by unittest decorator above.
        sys.argv.remove("--boundary")
    unittest.main()
