"""Synthetic application state and a bounded native Windows sharing probe."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile

SETTINGS = "Profil-雪/settings.json"
CANARY = "Documents/keep-me.txt"
LOCK = "Profil-雪/in-use.dat"
SEED = {
    SETTINGS: b'{"version":1,"theme":"night"}\n',
    CANARY: b"Synthetic document. Preserve these bytes.\n",
    LOCK: b"Synthetic file for sharing checks.\n",
}
MAX_ENTRIES = 64
MAX_DEPTH = 4
MAX_BYTES = 64 * 1024
MAX_TOTAL_BYTES = 256 * 1024


def inspect(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("links and reparse points are not allowed")
    if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        raise ValueError("only ordinary files and directories are allowed")
    if stat.S_ISREG(info.st_mode) and info.st_nlink != 1:
        raise ValueError("hard links are not allowed")
    return info


def identity(info):
    return info.st_dev, info.st_ino


class Fixture:
    """Own a newly created temporary tree. Never adopt a supplied directory."""

    def __init__(self):
        base = Path(tempfile.gettempdir())
        if not base.is_absolute() or (os.name == "nt" and len(base.drive) != 2):
            raise ValueError("the temporary directory must be a local absolute path")
        for ancestor in (*reversed(base.parents), base):
            if not stat.S_ISDIR(inspect(ancestor).st_mode):
                raise ValueError("invalid temporary directory")
        self.root = Path(tempfile.mkdtemp(prefix="aitools-app-data-", dir=base))
        self._identity = identity(inspect(self.root))
        self._owned_files = []
        self._owned_dirs = []

    def _validate_root(self):
        for ancestor in reversed(self.root.parents):
            if not stat.S_ISDIR(inspect(ancestor).st_mode):
                raise ValueError("invalid fixture ancestor")
        info = inspect(self.root)
        if not info.st_ino or not stat.S_ISDIR(info.st_mode) or identity(info) != self._identity:
            raise ValueError("not the fixture created by this run")

    def path(self, relative):
        self._validate_root()
        parts = relative.split("/")
        if any(part in {"", ".", ".."} or part[-1:] in {" ", "."}
               or any(c in part for c in '\\:') for part in parts):
            raise ValueError("expected an unambiguous fixture-relative path")
        devices = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
        devices |= {kind + n for kind in ("COM", "LPT") for n in "123456789¹²³"}
        if any(part.split(".", 1)[0].rstrip().upper() in devices for part in parts):
            raise ValueError("reserved file name")
        current = self.root
        for part in parts[:-1]:
            current = current / part
            if not stat.S_ISDIR(inspect(current).st_mode):
                raise ValueError("expected a fixture directory")
        path = current / parts[-1]
        try:
            inspect(path)
        except FileNotFoundError:
            pass
        return path

    def seed(self):
        for name in ("Profil-雪", "Documents"):
            path = self.path(name)
            path.mkdir()
            self._owned_dirs.append(path)
        for relative, data in SEED.items():
            path = self.path(relative)
            with path.open("xb") as stream:
                self._owned_files.append(path)
                stream.write(data)

    def snapshot(self):
        self._validate_root()
        result = {}
        entries = total = 0

        def scan(directory, depth):
            nonlocal entries, total
            with os.scandir(directory) as iterator:
                for entry in iterator:
                    entries += 1
                    if entries > MAX_ENTRIES or depth > MAX_DEPTH:
                        raise ValueError("fixture entry or depth limit exceeded")
                    path = Path(entry.path)
                    metadata = inspect(path)
                    if stat.S_ISDIR(metadata.st_mode):
                        scan(path, depth + 1)
                        continue
                    if metadata.st_size > MAX_BYTES or metadata.st_size > MAX_TOTAL_BYTES - total:
                        raise ValueError("fixture byte limit exceeded")
                    with path.open("rb") as stream:
                        data = stream.read(min(MAX_BYTES, MAX_TOTAL_BYTES - total) + 1)
                    if len(data) != metadata.st_size:
                        raise ValueError("fixture file changed or exceeded a byte limit")
                    total += len(data)
                    result[path.relative_to(self.root).as_posix()] = {
                        "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                    }

        scan(self.root, 1)
        return dict(sorted(result.items()))

    def close(self):
        self._validate_root()
        # No recursive deletion, even if a caller leaves additional entries.
        for original in self._owned_files:
            self.path(original.relative_to(self.root).as_posix()).unlink(missing_ok=True)
        for original in reversed(self._owned_dirs):
            self.path(original.relative_to(self.root).as_posix()).rmdir()
        self.root.rmdir()


@contextmanager
def seeded_fixture():
    fixture = Fixture()
    try:
        fixture.seed()
        yield fixture
    finally:
        fixture.close()


def probe_lock(fixture):
    if os.name != "nt":
        return {"status": "not-run", "reason": "Windows sharing requires Windows"}
    import ctypes
    from ctypes import wintypes

    path = fixture.path(LOCK)
    if not stat.S_ISREG(inspect(path).st_mode):
        raise ValueError("expected the synthetic lock file")
    win = ctypes.WinDLL("kernel32", use_last_error=True)
    open_file = win.CreateFileW
    open_file.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                          wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    open_file.restype = wintypes.HANDLE
    close = win.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL

    # GENERIC_READ, no sharing, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT.
    handle = open_file(str(path), 0x80000000, 0, None, 3, 0x00200000, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        second = open_file(str(path), 0x80000000, 0, None, 3, 0x00200000, None)
        error = ctypes.get_last_error()
        if second != ctypes.c_void_p(-1).value:
            if not close(second):
                raise ctypes.WinError(ctypes.get_last_error())
            raise ValueError("a second open unexpectedly succeeded")
        if error != 32:
            raise ctypes.WinError(error)
    finally:
        if not close(handle):
            raise ctypes.WinError(ctypes.get_last_error())
    if path.read_bytes() != SEED[LOCK]:
        raise ValueError("lock file did not reopen with the expected data")
    return {"status": "passed", "sharing_violation": 32, "reopened_after_release": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=("upgrade", "changed-canary", "missing-canary"),
                        default="upgrade", help="choose the synthetic mutation (default: upgrade)")
    parser.add_argument("--require-windows-lock", action="store_true",
                        help="fail instead of skipping the sharing check outside Windows")
    args = parser.parse_args()
    try:
        with seeded_fixture() as fixture:
            before = fixture.snapshot()
            lock = probe_lock(fixture)
            fixture.path(SETTINGS).write_bytes(b'{"version":2,"theme":"night"}\n')
            if args.scenario == "changed-canary":
                fixture.path(CANARY).write_bytes(b"Incorrect overwrite\n")
            elif args.scenario == "missing-canary":
                fixture.path(CANARY).unlink()
            after = fixture.snapshot()
        retained = before[CANARY] == after.get(CANARY)
        passed = retained and (not args.require_windows_lock or lock["status"] == "passed")
        print(json.dumps({"schema": 1, "scenario": args.scenario, "passed": passed,
                          "canary_retained": retained, "windows_lock": lock,
                          "before": before, "after": after}, sort_keys=True))
        return 0 if passed else 1
    except (OSError, ValueError):
        # OS errors may contain absolute local paths. Keep the public receipt generic.
        print(json.dumps({"schema": 1, "passed": False, "error": "fixture operation failed"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
