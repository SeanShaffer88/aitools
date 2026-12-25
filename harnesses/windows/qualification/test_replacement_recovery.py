"""Fixed synthetic same-directory replacement/recovery checks; never a live executor."""
import ctypes
from hashlib import sha256
from pathlib import Path
import stat
import struct
import sys
import tempfile
import unittest


OLD = b"old synthetic pointer"
NEW = b"new synthetic pointer"
OTHER = b"unrelated synthetic pointer"
OLD_SHA = sha256(OLD).hexdigest()
NEW_SHA = sha256(NEW).hexdigest()
MISSING = "missing"
UNKNOWN = "unknown"


def classify(live, staged, backup):
    """Return a hold classification, never permission to perform a recovery."""
    if live == OLD_SHA and staged == NEW_SHA and backup in (MISSING, OLD_SHA):
        return "old-live-stop-unchanged"
    if live == NEW_SHA and staged == MISSING and backup == OLD_SHA:
        return "new-live-postcheck-hold-reviewed-rollback"
    if live == MISSING and staged == NEW_SHA and backup == OLD_SHA:
        return "partial-move-hold-retain-both-no-retry"
    return "unknown-or-mismatch-hard-stop"


def identity(path):
    """Read only the small fixture member; unavailable is not absence."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return MISSING
    except OSError:
        return UNKNOWN
    try:
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or getattr(info, "st_file_attributes", 0) & 0x400
                or info.st_size > 64):
            return UNKNOWN
        with path.open("rb") as stream:
            data = stream.read(65)
        return sha256(data).hexdigest() if len(data) <= 64 else UNKNOWN
    except OSError:
        return UNKNOWN


def create(path, payload):
    with path.open("xb") as stream:
        stream.write(payload)


class ReplacementRecovery(unittest.TestCase):
    def setUp(self):
        # No caller-supplied directory or files. Require an ordinary local
        # temp ancestor before opening any synthetic member.
        parent = Path(tempfile.gettempdir()).absolute()
        for ancestor in (parent, *parent.parents):
            info = ancestor.lstat()
            self.assertFalse(stat.S_ISLNK(info.st_mode))
            self.assertFalse(getattr(info, "st_file_attributes", 0) & 0x400)
        if sys.platform == "win32":
            from ctypes import wintypes
            drive_type = ctypes.WinDLL("kernel32", use_last_error=True).GetDriveTypeW
            drive_type.argtypes = [wintypes.LPCWSTR]
            drive_type.restype = wintypes.UINT
            self.assertEqual(drive_type(parent.anchor), 3, "temp must be on fixed drive")
        self.temp = tempfile.TemporaryDirectory(prefix="aitools-replace-fixture-", dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).absolute()
        for ancestor in (self.root, *self.root.parents):
            info = ancestor.lstat()
            self.assertFalse(stat.S_ISLNK(info.st_mode))
            self.assertFalse(getattr(info, "st_file_attributes", 0) & 0x400)
        self.live = self.root / "live.txt"
        self.staged = self.root / "staged.txt"
        self.backup = self.root / "backup.txt"

    def observe(self):
        return classify(*(identity(p) for p in (self.live, self.staged, self.backup)))

    def arrange(self, live, staged, backup):
        for path, payload in zip((self.live, self.staged, self.backup),
                                 (live, staged, backup)):
            if payload is not None:
                create(path, payload)

    def test_old_live_unchanged(self):
        self.arrange(OLD, NEW, None)
        self.assertEqual(self.observe(), "old-live-stop-unchanged")
        self.assertEqual((self.live.read_bytes(), self.staged.read_bytes()), (OLD, NEW))

    def test_new_live_interrupted_is_not_ready(self):
        self.arrange(NEW, None, OLD)
        self.assertEqual(self.observe(), "new-live-postcheck-hold-reviewed-rollback")

    def test_partial_move_synthetic_retains_both(self):
        # Model the documented ERROR_UNABLE_TO_MOVE_REPLACEMENT_2 (1177)
        # layout. Do not provoke a native failure or attempt a repair.
        self.arrange(None, NEW, OLD)
        self.assertEqual(self.observe(), "partial-move-hold-retain-both-no-retry")
        self.assertFalse(self.live.exists())
        self.assertEqual((self.staged.read_bytes(), self.backup.read_bytes()), (NEW, OLD))

    def test_unknown_live_hard_stop(self):
        self.arrange(OTHER, NEW, OLD)
        self.assertEqual(self.observe(), "unknown-or-mismatch-hard-stop")

    def test_wrong_backup_hard_stop(self):
        self.arrange(NEW, None, OTHER)
        self.assertEqual(self.observe(), "unknown-or-mismatch-hard-stop")

    def test_missing_unverified_backup_hard_stop(self):
        self.arrange(None, NEW, None)
        self.assertEqual(self.observe(), "unknown-or-mismatch-hard-stop")

    def test_nonfile_and_oversized_identity_not_missing(self):
        self.live.mkdir()
        create(self.staged, b"x" * 65)
        self.assertEqual(identity(self.live), UNKNOWN)
        self.assertEqual(identity(self.staged), UNKNOWN)
        self.assertEqual(self.observe(), "unknown-or-mismatch-hard-stop")

    @unittest.skipUnless(sys.platform == "win32" and struct.calcsize("P") == 8,
                         "real replacement requires Windows x64")
    def test_real_windows_replace_and_separate_fixture_rollback(self):
        # The only native mutation in this suite is confined to this fresh
        # directory, on its single fixed-volume drive.
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        from ctypes import wintypes
        replace = kernel.ReplaceFileW
        replace.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
                            wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID]
        replace.restype = wintypes.BOOL
        self.arrange(OLD, NEW, None)
        self.assertEqual(self.observe(), "old-live-stop-unchanged")
        if not replace(str(self.live), str(self.staged), str(self.backup), 0, None, None):
            self.fail(f"ReplaceFileW failed: {ctypes.get_last_error()}; "
                      f"observed {self.observe()}; no retry")
        self.assertEqual(self.observe(), "new-live-postcheck-hold-reviewed-rollback")
        self.assertEqual(identity(self.backup), OLD_SHA)

        # Separately exercise a preselected, synthetic rollback, preserving
        # the old backup. A classifier result is not a real-world approval.
        restore = self.root / "restore.txt"
        displaced = self.root / "displaced-new.txt"
        create(restore, self.backup.read_bytes())
        self.assertEqual(identity(restore), OLD_SHA)
        self.assertEqual(self.observe(), "new-live-postcheck-hold-reviewed-rollback")
        if not replace(str(self.live), str(restore), str(displaced), 0, None, None):
            self.fail(f"Synthetic rollback failed: {ctypes.get_last_error()}; no retry")
        self.assertEqual(identity(self.live), OLD_SHA)
        self.assertEqual(identity(self.backup), OLD_SHA)
        self.assertEqual(identity(displaced), NEW_SHA)
        self.assertEqual(identity(restore), MISSING)


if __name__ == "__main__":
    unittest.main(verbosity=2)
