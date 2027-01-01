"""Optional Windows evidence-file tests using a fresh owned local directory.
Never invokes a UI provider or creates a remote/reparse/mapped-drive fixture.
Cleanup is limited to exact synthetic leaves; uncertain state is preserved.
"""
import hashlib
import os
from pathlib import Path
import stat
import tempfile
import unittest
from classify_uia import (validate_windows_path, local_drive_mapping, ancestor_state,
                          volume_root_check, ordinary, read_pinned_json)


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def dir_identity(path):
    s = path.lstat()
    require(ordinary(s) and stat.S_ISDIR(s.st_mode) and s.st_ino != 0,
            "directory ownership/type uncertain")
    return (s.st_dev, s.st_ino, getattr(s, "st_file_attributes", 0))


def file_identity(s):
    require(ordinary(s) and stat.S_ISREG(s.st_mode) and s.st_ino != 0,
            "file ownership/type uncertain")
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_nlink)


@unittest.skipUnless(os.name == "nt", "native Windows file admission not exercised")
class LocalFileAdmission(unittest.TestCase):
    def setUp(self):
        # Avoid tempfile.gettempdir() probing an unreviewed default path.
        raw = os.environ.get("TEMP", "")
        self.parent = Path(raw)
        try:
            validate_windows_path(raw + "\\uia-reducer-check.json")
            self.mapping = local_drive_mapping(self.parent)
            self.parent_ancestors = ancestor_state(self.parent)
            self.parent_id = dir_identity(self.parent)
            self.volume = volume_root_check(self.parent)
            self.check_parent()
        except (ValueError, OSError, RuntimeError):
            self.skipTest("TEMP ordinary fixed local admission not established")
        # mkdtemp creates a unique new directory; unlike TemporaryDirectory,
        # no implicit recursive removal is registered.
        self.root = Path(tempfile.mkdtemp(prefix="uia-reducer-synthetic-", dir=self.parent))
        require(self.root.parent == self.parent, "unexpected owned root location")
        self.root_id = dir_identity(self.root)
        self.root_ancestors = ancestor_state(self.root)
        self.known = {}
        self.check_root()
        require(not list(self.root.iterdir()), "new owned directory not empty")
        self.addCleanup(self.cleanup_owned)
        self.file = self.root / "fixture.json"
        self.raw = b'{"synthetic":true}'
        self.sha = hashlib.sha256(self.raw).hexdigest()
        self.create_leaf(self.file, self.raw)

    def check_parent(self):
        require(local_drive_mapping(self.parent) == self.mapping
                and ancestor_state(self.parent) == self.parent_ancestors
                and dir_identity(self.parent) == self.parent_id,
                "parent identity/mapping changed; preserve fixture")
        require(volume_root_check(self.parent) == self.volume,
                "parent volume changed; preserve fixture")

    def check_root(self):
        self.check_parent()
        require(self.root.parent == self.parent and ancestor_state(self.root) == self.root_ancestors
                and dir_identity(self.root) == self.root_id,
                "owned root identity changed; preserve fixture")
        require(volume_root_check(self.root) == self.volume,
                "owned root volume changed; preserve fixture")

    def exact_leaf(self, path, expected=None):
        self.check_root()
        require(path.parent == self.root and path.name in {"fixture.json", "malformed.json", "fixture-alias.json"},
                "unrecognized fixture path")
        before = file_identity(path.lstat())
        require(0 < before[2] <= 4096, "unexpected synthetic size")
        if expected is not None:
            require(before == expected[0], "leaf identity changed; preserve fixture")
        with path.open("rb") as f:
            require(file_identity(os.fstat(f.fileno())) == before, "held leaf differs")
            data = f.read(4097)
            require(len(data) == before[2] and file_identity(os.fstat(f.fileno())) == before,
                    "held leaf changed")
        self.check_root()
        require(file_identity(path.lstat()) == before, "leaf changed after read")
        item = (before, hashlib.sha256(data).hexdigest())
        if expected is not None:
            require(item == expected, "leaf bytes changed; preserve fixture")
        return item

    def create_leaf(self, path, data):
        self.check_root()
        require(path.parent == self.root and path.name in {"fixture.json", "malformed.json"}
                and path.name not in self.known, "unexpected create request")
        with path.open("xb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
            created = file_identity(os.fstat(f.fileno()))
        entry = self.exact_leaf(path)
        require(entry[0][:3] == created[:3] and entry[0][-1] == created[-1] == 1 and entry[1] == hashlib.sha256(data).hexdigest(),
                "new leaf identity/bytes uncertain; preserve fixture")
        self.known[path.name] = entry

    def inspect_roster(self):
        self.check_root()
        names = {p.name for p in self.root.iterdir()}
        require(names == set(self.known), "foreign or missing fixture member; preserve root")
        for name, expected in self.known.items():
            self.exact_leaf(self.root / name, expected)
        self.check_root()
        require({p.name for p in self.root.iterdir()} == names,
                "fixture roster changed; preserve root")

    def cleanup_owned(self):
        # Whole-roster verification before deleting anything. If an unknown
        # file, missing leaf, reparse, changed identity or bytes occurs, fail
        # and preserve the root. No recursive delete or path glob unlink.
        self.inspect_roster()
        while self.known:
            self.inspect_roster()
            name = sorted(self.known)[0]
            path = self.root / name
            expected = self.known[name]
            self.exact_leaf(path, expected)
            self.check_root()
            require(file_identity(path.lstat()) == expected[0], "leaf changed before unlink")
            # A hardlink is allowed ONLY when every link is one of our known
            # leaves. Deleting one changes link count of the remaining alias.
            aliases = [n for n, v in self.known.items() if v[0][:2] == expected[0][:2]]
            require(len(aliases) == expected[0][-1], "unaccounted hardlink; preserve root")
            path.unlink()  # one exact verified leaf; never recursive
            del self.known[name]
            self.check_root()
            try:
                path.lstat()
            except FileNotFoundError:
                pass
            else:
                raise RuntimeError("unlinked name still present; preserve root")
            for other in aliases:
                if other == name:
                    continue
                prior = self.known[other]
                old_id = prior[0]
                new_id = (*old_id[:-1], old_id[-1] - 1)
                new_item = (new_id, prior[1])
                self.exact_leaf(self.root / other, new_item)
                self.known[other] = new_item
        self.check_root()
        require(not list(self.root.iterdir()), "foreign member present; preserve root")
        self.root.rmdir()  # only the exact previously created empty directory

    def test_actual_ordinary_file(self):
        self.assertEqual(read_pinned_json(str(self.file), self.sha), {"synthetic": True})

    def test_actual_wrong_hash_and_malformed(self):
        with self.assertRaises(ValueError):
            read_pinned_json(str(self.file), "0" * 64)
        malformed = self.root / "malformed.json"
        data = b'{"synthetic":1,"synthetic":2}'
        self.create_leaf(malformed, data)
        with self.assertRaises(ValueError):
            read_pinned_json(str(malformed), hashlib.sha256(data).hexdigest())

    def test_actual_hardlink_rejected(self):
        alias = self.root / "fixture-alias.json"
        self.inspect_roster()
        prior = self.known[self.file.name]
        require(prior[0][-1] == 1 and alias.name not in self.known, "hardlink setup uncertain")
        try:
            os.link(self.file, alias)
        except OSError:
            # No assumed rollback. Cleanup later detects any unexpected alias.
            self.skipTest("actual hardlink creation unavailable; denial not exercised")
        expected = ((*prior[0][:-1], 2), prior[1])
        self.exact_leaf(self.file, expected)
        self.exact_leaf(alias, expected)
        self.known[self.file.name] = expected
        self.known[alias.name] = expected
        self.inspect_roster()
        for path in (self.file, alias):
            with self.assertRaises(ValueError):
                read_pinned_json(str(path), self.sha)


if __name__ == "__main__":
    unittest.main()
