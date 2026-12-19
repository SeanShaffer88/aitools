"""Launch known synthetic Win32 children on an off-screen Windows desktop.

Use --self-test for two invented dialog fixtures. Not a security sandbox.
"""
import argparse
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

# Permit documentation and --help on hosts without user32.
if sys.platform != "win32":
    if __name__ == "__main__":
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--self-test", action="store_true", help="requires Windows 11 x64")
        parser.parse_args()
        parser.exit(1, "Windows 11 x64 is required for this native check.\n")
    raise ImportError("Windows 11 x64 is required for this native harness.")

U = C.WinDLL("user32", use_last_error=True)
K = C.WinDLL("kernel32", use_last_error=True)
LRESULT = C.c_ssize_t
WPA, LPA = C.c_size_t, C.c_ssize_t
P = C.c_void_p
ENUM = C.WINFUNCTYPE(W.BOOL, W.HWND, LPA)

def api(dll, name, result, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = result, args
    return f

create_desktop = api(U, "CreateDesktopW", W.HANDLE, W.LPCWSTR, W.LPCWSTR,
                     P, W.DWORD, W.DWORD, P)
set_desktop = api(U, "SetThreadDesktop", W.BOOL, W.HANDLE)
get_desktop = api(U, "GetThreadDesktop", W.HANDLE, W.DWORD)
close_desktop = api(U, "CloseDesktop", W.BOOL, W.HANDLE)
get_tid = api(K, "GetCurrentThreadId", W.DWORD)
enum = api(U, "EnumWindows", W.BOOL, ENUM, LPA)
get_pid = api(U, "GetWindowThreadProcessId", W.DWORD, W.HWND, C.POINTER(W.DWORD))
get_class = api(U, "GetClassNameW", C.c_int, W.HWND, W.LPWSTR, C.c_int)
send = api(U, "SendMessageTimeoutW", LRESULT, W.HWND, W.UINT, WPA, LPA, W.UINT,
           W.UINT, C.POINTER(WPA))
wait = api(K, "WaitForSingleObject", W.DWORD, W.HANDLE, W.DWORD)
terminate = api(K, "TerminateProcess", W.BOOL, W.HANDLE, W.UINT)
close = api(K, "CloseHandle", W.BOOL, W.HANDLE)
exit_code = api(K, "GetExitCodeProcess", W.BOOL, W.HANDLE, C.POINTER(W.DWORD))

class Startup(C.Structure):
    _fields_ = [("size", W.DWORD), ("reserved", W.LPWSTR), ("desktop", W.LPWSTR),
                ("title", W.LPWSTR)] + [(name, W.DWORD) for name in
                ("x", "y", "width", "height", "charsX", "charsY", "fill", "flags")] + [
                ("show", W.WORD), ("cbReserved", W.WORD), ("reserved2", P),
                ("stdin", W.HANDLE), ("stdout", W.HANDLE), ("stderr", W.HANDLE)]

class Process(C.Structure):
    _fields_ = [("handle", W.HANDLE), ("thread", W.HANDLE), ("pid", W.DWORD),
                ("tid", W.DWORD)]

create_process = api(K, "CreateProcessW", W.BOOL, W.LPCWSTR, W.LPWSTR, P, P, W.BOOL,
                     W.DWORD, P, W.LPCWSTR, C.POINTER(Startup), C.POINTER(Process))

def windows(pid, cls):
    found = []
    @ENUM
    def visit(hwnd, _):
        owner = W.DWORD()
        name = C.create_unicode_buffer(128)
        get_pid(hwnd, C.byref(owner))
        if owner.value == pid and get_class(hwnd, name, len(name)) and name.value == cls:
            found.append(hwnd)
        return True
    enum(visit, 0)
    return found[0] if found else None

def _message(hwnd, code, w=0, l=0):
    result = WPA()
    if not send(hwnd, code, w, l, 2, 3000, C.byref(result)):
        raise C.WinError(C.get_last_error())
    return result.value


class TestDesktop:
    """Test-only, process-scoped desktop. Do not run unknown executables."""
    __test__ = False

    def __enter__(self):
        self.children = []
        self.name = "aitools-test-" + uuid.uuid4().hex
        self.original = get_desktop(get_tid())
        self.desktop = create_desktop(self.name, None, None, 0, 0x01FF, None)
        if not self.desktop:
            raise C.WinError(C.get_last_error())
        if not set_desktop(self.desktop):
            error = C.get_last_error()
            close_desktop(self.desktop)
            raise C.WinError(error)
        return self

    def __exit__(self, exc_type, exc, traceback):
        errors = []
        for child in self.children:
            try:
                self.stop(child)
            except OSError as error:
                errors.append(str(error))
            finally:
                close(child.handle)
                child.handle = None
        if not set_desktop(self.original):
            errors.append(str(C.WinError(C.get_last_error())))
        if not close_desktop(self.desktop):
            errors.append(str(C.WinError(C.get_last_error())))
        if errors:
            if exc:
                exc.add_note(f"Test desktop cleanup failed: {errors}")
            else:
                raise RuntimeError(f"Test desktop cleanup failed: {errors}")

    def start(self, exe, *args, cwd):
        """Start an explicitly selected test program without a shell."""
        exe = Path(exe).resolve(strict=True)
        cwd = Path(cwd).resolve(strict=True)
        if not exe.is_file() or not cwd.is_dir():
            raise ValueError("Pass an executable and a scratch directory.")
        si = Startup(size=C.sizeof(Startup), desktop=self.name)
        proc = Process()
        argv = C.create_unicode_buffer(subprocess.list2cmdline([str(exe), *map(str, args)]))
        if not create_process(str(exe), argv, None, None, False, 0, None,
                              str(cwd), C.byref(si), C.byref(proc)):
            raise C.WinError(C.get_last_error())
        close(proc.thread)
        self.children.append(proc)
        return proc

    def _owned(self, proc):
        if not proc.handle or not any(child is proc for child in self.children):
            raise ValueError("The process is not an active test child of this desktop.")

    def window(self, proc, cls, seconds=5.0):
        self._owned(proc)
        deadline = time.monotonic() + seconds
        while True:
            hwnd = windows(proc.pid, cls)
            if hwnd:
                return hwnd
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Class {cls!r} not found in owned test children.")
            time.sleep(0.03)

    def message(self, proc, cls, code, wparam=0, lparam=0):
        return _message(self.window(proc, cls), code, wparam, lparam)

    def wait(self, proc, milliseconds=5000):
        self._owned(proc)
        result = wait(proc.handle, milliseconds)
        if result == 0x102:
            raise TimeoutError("Test child has not finished.")
        code = W.DWORD()
        if result != 0 or not exit_code(proc.handle, C.byref(code)):
            raise C.WinError(C.get_last_error())
        return code.value

    def stop(self, proc, code=1):
        try:
            return self.wait(proc, 0)
        except TimeoutError:
            if not terminate(proc.handle, code):
                return self.wait(proc, 0)
            return self.wait(proc)

def self_test():
    fixture = Path(__file__).resolve().with_name("offscreen_win32_fixture.py")
    original = get_desktop(get_tid())
    with tempfile.TemporaryDirectory(prefix="win32-native-fixture-") as scratch:
        with TestDesktop() as desk:
            first = desk.start(sys.executable, "-I", fixture, "Synthetic first window", cwd=scratch)
            second = desk.start(sys.executable, "-I", fixture, "Synthetic second window", cwd=scratch)
            # WM_CLOSE to the owned Windows message box.
            if desk.window(first, "#32770") == desk.window(second, "#32770"):
                raise AssertionError("The two windows must be distinct.")
            desk.message(first, "#32770", 0x0010)
            if desk.wait(first) != 0 or not desk.window(second, "#32770"):
                raise AssertionError("Closing the first fixture must leave the second running.")
            if desk.stop(second, 42) != 42:
                raise AssertionError("The known test process did not stop with the requested code.")
    if get_desktop(get_tid()) != original:
        raise AssertionError("The runner thread did not return to its original desktop.")
    print("PASS: isolated native dialogues, owner matching, targeted close and stop, desktop restored.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="run the two synthetic Windows dialogues")
    options = parser.parse_args()
    if not options.self_test:
        parser.error("use --self-test, or import TestDesktop in a project test")
    try:
        self_test()
    except (RuntimeError, OSError, AssertionError) as error:
        parser.exit(1, f"FAIL: {error}\n")
