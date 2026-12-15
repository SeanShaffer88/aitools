import shutil
import unittest

from move_recovery_fixture import CHANGED, NAME, ORIGINAL, expected, init
from transfer_recovery_fixture import check_layout


class MoveFixtureTest(unittest.TestCase):
    def make(self, case):
        root = init(case)
        self.addCleanup(shutil.rmtree, root)
        return root

    def statuses(self, root, case):
        return [row["status"] for row in check_layout(root, expected(case))]

    def test_partial_requires_source_and_conflict_retention(self):
        root = self.make("initial")
        self.assertEqual(self.statuses(root, "initial"), ["match", "match"])
        (root / "first" / NAME).write_bytes(ORIGINAL)
        self.assertEqual(self.statuses(root, "partial"), ["match", "match", "match"])
        (root / "source" / NAME).unlink()
        self.assertIn("not-regular-file", self.statuses(root, "partial"))
        self.assertIn("different", self.statuses(root, "complete"))

    def test_complete_requires_both_targets_and_no_source(self):
        root = self.make("ready")
        self.assertIn("unexpected", self.statuses(root, "complete"))
        (root / "source" / NAME).unlink()
        self.assertEqual(self.statuses(root, "complete"), ["match", "match"])
        (root / "second" / NAME).write_bytes(CHANGED)
        self.assertIn("different", self.statuses(root, "complete"))

    def test_same_size_changes_do_not_pass_ready(self):
        for seed in ("changed-source", "changed-destination"):
            with self.subTest(seed=seed):
                root = self.make(seed)
                self.assertEqual(self.statuses(root, seed), ["match", "match", "match"])
                self.assertIn("different", self.statuses(root, "ready"))
