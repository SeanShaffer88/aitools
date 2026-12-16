import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "testing"))
import ctxslice_ledger as ledger


def event(**changes):
    return dict(dict(ts="2026-12-15T00:00:00Z", mode="diff", key="a" * 64,
                     cache_hit=False, raw_bytes=400, emitted_bytes=100, raw_tokens=100,
                     emitted_tokens=25, elapsed_ms=1, model_calls=0), **changes)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_aggregate_and_filter(self):
        ledger.record(self.root, event())
        ledger.record(self.root, event(mode="symbol", cache_hit=True, ts="2026-12-16T00:00:00Z"))
        result = ledger.summarize(self.root, None, "mode")
        self.assertEqual(result["totals"]["saved_tokens"], 150)
        self.assertEqual(result["totals"]["avg_compression"], .75)
        self.assertEqual(result["groups"]["symbol"]["cache_hits"], 1)
        after = datetime(2026, 12, 16, tzinfo=timezone.utc)
        self.assertEqual(ledger.summarize(self.root, after, None)["totals"]["runs"], 1)

    def test_strict_schema_excludes_paths(self):
        with self.assertRaises(ValueError):
            ledger.record(self.root, event(file="example.txt"))
        self.assertFalse((self.root / ledger.NAME).exists())

    def test_size_limit_and_incomplete_lines(self):
        path = self.root / ledger.NAME
        path.write_bytes(b'{incomplete\n')
        ledger.record(self.root, event())
        self.assertEqual(ledger.summarize(self.root, None, None)["skipped_records"], 1)
        with path.open("wb") as stream:
            stream.truncate(ledger.LIMIT + 1)
        with self.assertRaises(ValueError):
            ledger.summarize(self.root, None, None)

    def test_no_ledger_is_empty(self):
        self.assertEqual(ledger.summarize(self.root, None, None)["totals"]["runs"], 0)


if __name__ == "__main__":
    unittest.main()
