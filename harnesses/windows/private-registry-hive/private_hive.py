"""Bounded Windows application-hive fixture; no predefined registry roots."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import stat
import tempfile
from contextlib import contextmanager

READ = 0x20019
SET_VALUE = 0x0002
CREATE_SUB_KEY = 0x0004
PROCESS_APPKEY = 0x00000001
REPARSE_POINT = 0x400


def ordinary(path, directory):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(info.st_mode) or getattr(info, "st_file_attributes", 0) & REPARSE_POINT:
        raise ValueError("Refusing nonordinary fixture path")


def checked_parent(parent):
    path = Path(os.path.abspath(parent))
    for candidate in [*reversed(path.parents), path]:
        ordinary(candidate, True)
    if path.resolve(strict=True) != path:
        raise ValueError("Refusing redirected fixture parent")
    return path


@contextmanager
def loaded_file(path, access):
    """Only called for the owned synthetic file; never accepts a hive name."""
    from ctypes import wintypes
    import winreg

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    load = advapi.RegLoadAppKeyW
    load.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.HKEY), wintypes.DWORD,
                     wintypes.DWORD, wintypes.DWORD]
    load.restype = wintypes.LONG
    result = wintypes.HKEY()
    status = load(str(path), ctypes.byref(result), access, PROCESS_APPKEY, 0)
    if status:
        raise OSError(status, "Private application hive load failed")
    if not result.value:
        raise RuntimeError("Windows returned no private hive handle")
    try:
        yield result.value
    finally:
        winreg.CloseKey(result.value)


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def clean_owned(root):
    """Only known direct hive files. Never recurse, follow links or clean a parent."""
    ordinary(root, True)
    files = list(root.iterdir())
    for item in files:
        ordinary(item, False)
        if item.name != "fixture.hiv" and not item.name.startswith("fixture.hiv."):
            raise ValueError("Unexpected fixture entry; preserving all files")
    for item in files:
        ordinary(item, False)
        item.unlink()
    root.rmdir()


def run_synthetic(parent):
    if os.name != "nt":
        raise RuntimeError("Windows is required; no fallback")
    import winreg
    parent = checked_parent(parent)
    root = Path(tempfile.mkdtemp(prefix="aitools-private-hive-", dir=parent))
    ordinary(root, True)
    path = root / "fixture.hiv"
    if os.path.lexists(path):
        raise RuntimeError("Fresh fixture unexpectedly already exists")
    # On any failure, preserve the fixture for review. All handles are closed.
    with loaded_file(path, READ | SET_VALUE | CREATE_SUB_KEY) as hive:
        check(winreg.QueryInfoKey(hive)[:2] == (0, 0), "New hive was not empty")
        winreg.SetValueEx(hive, "", 0, winreg.REG_BINARY, b"\x01\x00\x02")
        winreg.SetValueEx(hive, "Count", 0, winreg.REG_DWORD, 123)
        with winreg.CreateKeyEx(hive, "Child", 0, READ | SET_VALUE) as child:
            winreg.SetValueEx(child, "Text", 0, winreg.REG_SZ, "synthetic")
            check(winreg.QueryValueEx(child, "Text") == ("synthetic", winreg.REG_SZ),
                  "Child readback differs")
        check(winreg.QueryInfoKey(hive)[:2] == (1, 2), "Unexpected key/value inventory")
        check(winreg.EnumKey(hive, 0) == "Child", "Child enumeration differs")
        values = {winreg.EnumValue(hive, index)[0]: winreg.EnumValue(hive, index)[1:]
                  for index in range(2)}
        check(values == {"": (b"\x01\x00\x02", winreg.REG_BINARY),
                         "Count": (123, winreg.REG_DWORD)}, "Value enumeration differs")
        winreg.DeleteValue(hive, "Count")
        try:
            winreg.QueryValueEx(hive, "Count")
        except FileNotFoundError:
            pass
        else:
            raise RuntimeError("Deleted value was still present")
    ordinary(path, False)
    with loaded_file(path, READ) as hive:
        check(winreg.QueryValueEx(hive, "") == (b"\x01\x00\x02", winreg.REG_BINARY),
              "Persisted default value differs")
        check(winreg.QueryInfoKey(hive)[:2] == (1, 1), "Persisted inventory differs")
        with winreg.OpenKey(hive, "Child", 0, READ) as child:
            check(winreg.QueryValueEx(child, "Text") == ("synthetic", winreg.REG_SZ),
                  "Persisted child value differs")
    clean_owned(root)
    return {"schema": 1, "fixture": "private-application-hive",
            "status": "passed", "checks": ["empty-hive", "default-and-named-values",
                "child-readback", "inventory", "enumeration", "deletion",
                "reopen-persistence", "bounded-cleanup"],
            "scope": "only a fresh synthetic application hive file"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, required=True,
                        help="Existing ordinary directory in an authorized disposable workspace")
    parser.add_argument("--run-synthetic", action="store_true", required=True,
                        help="Explicitly permit creating a new private application-hive file")
    args = parser.parse_args()
    try:
        print(json.dumps(run_synthetic(args.parent), sort_keys=True))
    except (OSError, RuntimeError, ValueError) as exc:
        print(json.dumps({"schema": 1, "status": "failed",
                          "error": str(exc), "scope": "no fallback"}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

