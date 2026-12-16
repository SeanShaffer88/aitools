import json
from pathlib import Path
import subprocess
import sys
import unittest

from move_receipt_replay import Invalid, replay

HERE = Path(__file__).parent
DATA = (HERE / "move-receipt-example.jsonl").read_bytes()
ROWS = DATA.splitlines(keepends=True)


class ReceiptReplayTests(unittest.TestCase):
    def test_cli_complete(self):
        result = subprocess.run([sys.executable, str(HERE / "move_receipt_replay.py"),
                                 str(HERE / "move-receipt-example.jsonl")],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["status"], "complete")

    def test_every_proper_record_prefix_is_incomplete(self):
        for count in range(1, len(ROWS)):
            with self.subTest(count=count):
                self.assertEqual(replay(b"".join(ROWS[:count]))["status"], "incomplete")

    def test_torn_log_never_counts_as_complete(self):
        for count in range(len(DATA) - len(ROWS[-1]) + 1, len(DATA)):
            with self.subTest(count=count):
                with self.assertRaisesRegex(Invalid, "torn"):
                    replay(DATA[:count])

    def test_changed_identity_digest_or_disposition(self):
        for index, field, value in [(3, "source", "different"), (3, "targets", ["b", "a"]),
                                     (3, "sha256", "0" * 64), (6, "source_absent", False),
                                     (6, "source_absent", 1), (6, "targets", ["a", "c"])]:
            with self.subTest(index=index, field=field, value=value):
                rows = ROWS.copy()
                rec = json.loads(rows[index])
                rec[field] = value
                rows[index] = (json.dumps(rec) + "\n").encode()
                with self.assertRaises(Invalid):
                    replay(b"".join(rows))

    def test_skipped_duplicate_and_reordered_frames(self):
        for rows in (ROWS[:2] + ROWS[3:], ROWS[:3] + ROWS[2:], ROWS[:1] + ROWS[2:3] + ROWS[1:2],
                     ROWS + ROWS[-1:]):
            with self.assertRaises(Invalid):
                replay(b"".join(rows))

    def test_duplicate_key_and_extra_untrusted_fields(self):
        with self.assertRaisesRegex(Invalid, "duplicate"):
            replay(DATA.replace(b'"seq":1', b'"seq":1,"seq":1', 1))
        with self.assertRaisesRegex(Invalid, "unexpected fields"):
            replay(DATA.replace(b'"seq":1', b'"seq":1,"command":"ignored"', 1))


if __name__ == "__main__":
    unittest.main()
