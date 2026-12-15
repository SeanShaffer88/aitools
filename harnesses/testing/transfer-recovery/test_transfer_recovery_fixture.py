import shutil
import unittest
from pathlib import Path

from transfer_recovery_fixture import check, init


class FixtureTest(unittest.TestCase):
    def setUp(self):
        self.root = init()
        self.addCleanup(shutil.rmtree, self.root)

    def copy(self, name):
        shutil.copyfile(self.root / "source" / name, self.root / "destination" / name)

    def assert_phase(self, phase):
        self.assertTrue(all(row["status"] == "match" for row in check(self.root, phase)))

    def test_four_checkpoints(self):
        self.assert_phase("initial")
        self.assertIn("not-regular-file", {r["status"] for r in check(self.root, "first-copy")})
        self.copy("a-clean.txt")
        self.assert_phase("first-copy")
        self.copy("b-conflict.txt")
        self.assert_phase("first-retry")
        self.copy("c-conflict.txt")
        self.assert_phase("second-retry")

    def test_wrong_bytes_and_extra_file(self):
        destination = self.root / "destination"
        (destination / "b-conflict.txt").write_bytes(b"wrong file B")
        self.assertIn("different", {r["status"] for r in check(self.root, "initial")})
        (destination / "b-conflict.txt").write_bytes(b"x" * 99)
        (destination / "extra.txt").touch()
        statuses = {r["status"] for r in check(self.root, "initial")}
        self.assertTrue({"too-large", "unexpected"} <= statuses)
