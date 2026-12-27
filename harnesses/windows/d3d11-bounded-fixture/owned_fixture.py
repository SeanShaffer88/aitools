"""Windows outer watchdog for one authorized bounded D3D11 fixture.

Starts the fixture suspended, assigns it to a private kill-on-close native
job, then resumes. No process listing or persistence of child identities.
Only a strictly validated anonymized result can enter the receipt. A job
assignment failure ends the still-suspended process without GPU work.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import argparse
import re
import time
import os
if os.name == "nt":
    import msvcrt
from pathlib import Path, PureWindowsPath
import subprocess
import sys
import threading
from ctypes import wintypes

TIMEOUT_MS = 30_000
CLEANUP_MS = 5000
STDOUT_LIMIT = 32 * 1024
STDERR_LIMIT = 8 * 1024
MAX_EXE_BYTES = 16 * 1024 * 1024
CREATE_SUSPENDED = 0x00000004
CREATE_NO_WINDOW = 0x08000000
CREATE_UNICODE_ENVIRONMENT = 0x00000400
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
PROC_THREAD_ATTRIBUTE_HANDLE_LIST = 0x00020002
STARTF_USESTDHANDLES = 0x100
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
HANDLE_FLAG_INHERIT = 1
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 258
STILL_ACTIVE = 259
INVALID_HANDLE = ctypes.c_void_p(-1).value


class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", wintypes.LPVOID),
                ("bInheritHandle", wintypes.BOOL)]


class STARTUPINFO(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD), ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD), ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD), ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
        ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class STARTUPINFOEX(ctypes.Structure):
    _fields_ = [("StartupInfo", STARTUPINFO), ("lpAttributeList", wintypes.LPVOID)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class BASIC_LIMIT(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class EXTENDED_LIMIT(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", BASIC_LIMIT), ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


class ACCOUNTING(ctypes.Structure):
    _fields_ = [
        ("TotalUserTime", ctypes.c_int64), ("TotalKernelTime", ctypes.c_int64),
        ("ThisPeriodTotalUserTime", ctypes.c_int64), ("ThisPeriodTotalKernelTime", ctypes.c_int64),
        ("TotalPageFaultCount", wintypes.DWORD), ("TotalProcesses", wintypes.DWORD),
        ("ActiveProcesses", wintypes.DWORD), ("TotalTerminatedProcesses", wintypes.DWORD),
    ]


def kernel_api():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    signatures = {
        "GetDriveTypeW": ([wintypes.LPCWSTR], wintypes.UINT),
        "QueryDosDeviceW": ([wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD], wintypes.DWORD),
        "GetFileAttributesW": ([wintypes.LPCWSTR], wintypes.DWORD),
        "GetWindowsDirectoryW": ([wintypes.LPWSTR, wintypes.UINT], wintypes.UINT),
        "InitializeProcThreadAttributeList": ([wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                                              ctypes.POINTER(ctypes.c_size_t)], wintypes.BOOL),
        "UpdateProcThreadAttribute": ([wintypes.LPVOID, wintypes.DWORD, ctypes.c_size_t, wintypes.LPVOID,
                                       ctypes.c_size_t, wintypes.LPVOID, wintypes.LPVOID], wintypes.BOOL),
        "DeleteProcThreadAttributeList": ([wintypes.LPVOID], None),
        "CreateJobObjectW": ([wintypes.LPVOID, wintypes.LPCWSTR], wintypes.HANDLE),
        "SetInformationJobObject": ([wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD], wintypes.BOOL),
        "QueryInformationJobObject": ([wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID], wintypes.BOOL),
        "AssignProcessToJobObject": ([wintypes.HANDLE, wintypes.HANDLE], wintypes.BOOL),
        "TerminateJobObject": ([wintypes.HANDLE, wintypes.UINT], wintypes.BOOL),
        "CreatePipe": ([ctypes.POINTER(wintypes.HANDLE), ctypes.POINTER(wintypes.HANDLE),
                        ctypes.POINTER(SECURITY_ATTRIBUTES), wintypes.DWORD], wintypes.BOOL),
        "SetHandleInformation": ([wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD], wintypes.BOOL),
        "CreateFileW": ([wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                         ctypes.POINTER(SECURITY_ATTRIBUTES), wintypes.DWORD, wintypes.DWORD,
                         wintypes.HANDLE], wintypes.HANDLE),
        "CreateProcessW": ([wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.LPVOID, wintypes.LPVOID,
                            wintypes.BOOL, wintypes.DWORD, wintypes.LPVOID, wintypes.LPCWSTR,
                            ctypes.POINTER(STARTUPINFO), ctypes.POINTER(PROCESS_INFORMATION)], wintypes.BOOL),
        "ResumeThread": ([wintypes.HANDLE], wintypes.DWORD),
        "WaitForSingleObject": ([wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
        "GetExitCodeProcess": ([wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)], wintypes.BOOL),
        "TerminateProcess": ([wintypes.HANDLE, wintypes.UINT], wintypes.BOOL),
        "CloseHandle": ([wintypes.HANDLE], wintypes.BOOL),
    }
    for name, (arguments, result) in signatures.items():
        fn = getattr(k, name)
        fn.argtypes = arguments
        fn.restype = result
    return k


import stat
from contextlib import contextmanager

READY = re.compile(r"READY [0-9a-fA-F]{8} [0-9a-fA-F]{8}")
DONE = re.compile(r"DONE ([0-9]{1,3})")
PHASES = {
    "owned_pipe_required", "hardware_device", "adapter_identity", "bounded_target",
    "synthetic_shaders", "completion_query", "rasterizer", "reserve_completion",
    "frame_completion", "no_frames",
}
MAX_FRAMES = 360
REPARSE = 0x400
DIRECTORY = 0x10
INVALID_ATTRIBUTES = 0xFFFFFFFF


class Refusal(ValueError):
    """An explicit local admission or artifact check failed."""


def protocol_summary(raw: bytes) -> dict:
    """Parse the tiny fixture protocol without retaining transient adapter IDs."""
    safe = {"hardware_ready": False, "completed_frames": 0, "protocol": "invalid"}
    if not isinstance(raw, bytes) or len(raw) > 256:
        return safe
    try:
        text = raw.decode("ascii", "strict")
    except UnicodeDecodeError:
        return safe
    if not text.endswith("\n"):
        return safe
    lines = text.replace("\r\n", "\n").split("\n")[:-1]
    if not 1 <= len(lines) <= 2:
        return safe
    if len(lines) == 1 and lines[0].startswith("UNAVAILABLE "):
        phase = lines[0].removeprefix("UNAVAILABLE ")
        if phase in PHASES:
            safe["protocol"] = phase
        return safe
    if len(lines) != 2 or not READY.fullmatch(lines[0]):
        return safe
    safe["hardware_ready"] = True
    if lines[1].startswith("UNAVAILABLE "):
        phase = lines[1].removeprefix("UNAVAILABLE ")
        if phase in PHASES:
            safe["protocol"] = phase
        return safe
    match = DONE.fullmatch(lines[1])
    if not match:
        return safe
    frames = int(match.group(1))
    if 1 <= frames <= MAX_FRAMES:
        safe["completed_frames"] = frames
        safe["protocol"] = "completed"
    return safe


def ordinary_windows_path(raw: str) -> bool:
    """Lexical admission before any filesystem probe; no UNC/device paths."""
    path = PureWindowsPath(raw)
    if not re.fullmatch(r"[A-Za-z]:", path.drive) or path.root != "\\":
        return False
    for part in path.parts[1:]:
        if (part in (".", "..") or part.endswith((" ", "."))
                or re.search(r'[:<>|"\x00-\x1f?*]', part)
                or re.match(r"(?i)^(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|"
                            r"COM[1-9\u00b9\u00b2\u00b3]|LPT[1-9\u00b9\u00b2\u00b3])(?:\.|$)", part)):
            return False
    return True


def local_volume(k, root: str) -> bool:
    if k.GetDriveTypeW(root) not in (2, 3):
        return False
    buf = ctypes.create_unicode_buffer(4096)
    if not k.QueryDosDeviceW(root[:2], buf, len(buf)):
        return False
    return bool(re.fullmatch(r"\\Device\\HarddiskVolume[0-9]+", buf.value, re.I))


def admit_path(k, raw: str, *, new_file: bool = False) -> Path:
    if not ordinary_windows_path(raw):
        raise Refusal("ordinary local disk path required")
    path = Path(raw)
    if not local_volume(k, path.anchor):
        raise Refusal("local physical disk-volume drive required")
    current = Path(path.anchor)
    for part in path.parts[1:]:
        attributes = k.GetFileAttributesW(str(current))
        if attributes == INVALID_ATTRIBUTES or attributes & REPARSE or not attributes & DIRECTORY:
            raise Refusal("reparse or invalid ancestor refused")
        current /= part
    attributes = k.GetFileAttributesW(str(path))
    if new_file:
        if attributes != INVALID_ATTRIBUTES or ctypes.get_last_error() != 2:
            raise Refusal("receipt must be a new file in an existing local directory")
    elif attributes == INVALID_ATTRIBUTES or attributes & (REPARSE | DIRECTORY):
        raise Refusal("fixture must be a local non-reparse file")
    return path


def validate_config(k, fixture: str, sha: str, receipt: str) -> tuple[Path, Path]:
    if not re.fullmatch(r"[0-9a-fA-F]{64}", sha):
        raise Refusal("reviewed SHA-256 required")
    exe = admit_path(k, fixture)
    if exe.name.casefold() != "gpud3d11fixture.exe":
        raise Refusal("only the reviewed fixture executable name is admitted")
    out = admit_path(k, receipt, new_file=True)
    return exe, out


def x64_pe_header(data: bytes) -> bool:
    # A minimal architecture/framing check, not a signature or PE validator.
    if len(data) < 64 or data[:2] != b"MZ":
        return False
    offset = int.from_bytes(data[60:64], "little")
    return 64 <= offset <= len(data) - 6 and data[offset:offset+6] == b"PE\0\0\x64\x86"


@contextmanager
def locked_fixture(k, path: Path, expected: str):
    """Hold a read-only/no-write/no-delete handle across suspended creation."""
    handle = k.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x00200000, None)
    if not handle or handle == INVALID_HANDLE:
        raise Refusal("fixture could not be locked")
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        k.CloseHandle(handle)
        raise Refusal("fixture handle could not be opened") from None
    with os.fdopen(fd, "rb") as file:
        metadata = os.fstat(file.fileno())
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_size > MAX_EXE_BYTES
                or getattr(metadata, "st_file_attributes", 0) & REPARSE):
            raise Refusal("fixture is not a bounded regular file")
        data = file.read(MAX_EXE_BYTES + 1)
        if (len(data) > MAX_EXE_BYTES or hashlib.sha256(data).hexdigest() != expected.lower()
                or not x64_pe_header(data)):
            raise Refusal("fixture hash, architecture or size mismatch")
        if admit_path(k, str(path)) != path:
            raise Refusal("fixture admission changed")
        yield


def outcome(receipt: dict) -> str:
    """Only a complete owned run with a validated transcript can pass."""
    observed = receipt["fixture_summary"]
    if (receipt["job_assignment_verified"] and receipt["job_active_after_cleanup"] == 0
            and not receipt["watchdog_timeout"] and receipt["reason"] == "process_finished"
            and receipt["process_exit"] == 0 and observed is not None
            and observed["hardware_ready"] and observed["protocol"] == "completed"
            and 1 <= observed["completed_frames"] <= MAX_FRAMES):
        return "pass"
    if (receipt["job_assignment_verified"] and receipt["job_active_after_cleanup"] == 0
            and not receipt["watchdog_timeout"] and receipt["reason"] == "process_finished"
            and receipt["process_exit"] == 1 and observed is not None
            and observed["protocol"] in PHASES):
        return "unavailable"
    return "inconclusive"


def run_owned(k, exe: Path, expected: str, receipt_path: Path) -> int:
    receipt = {"schema": 1, "status": "inconclusive", "reason": "not_started",
               "process_exit": None, "watchdog_timeout": False,
               "job_assignment_verified": False, "job_active_after_cleanup": None,
               "fixture_summary": None, "stderr_byte_count": 0}
    job = None
    pi = PROCESS_INFORMATION()
    handles = set()
    output = bytearray()
    error_count = [0]
    exceeded = threading.Event()
    threads = []
    launched = assigned = False
    attribute_list = None
    attribute_initialized = False

    def close(h):
        if h and h != INVALID_HANDLE:
            k.CloseHandle(h)
            handles.discard(h)

    def pipe():
        read, write = wintypes.HANDLE(), wintypes.HANDLE()
        sa = SECURITY_ATTRIBUTES(ctypes.sizeof(SECURITY_ATTRIBUTES), None, True)
        if not k.CreatePipe(ctypes.byref(read), ctypes.byref(write), ctypes.byref(sa), 0):
            raise OSError("pipe_create_failed")
        handles.update((read.value, write.value))
        if not k.SetHandleInformation(read.value, HANDLE_FLAG_INHERIT, 0):
            raise OSError("pipe_inheritance_failed")
        return read.value, write.value

    def drain(handle, limit, keep):
        try:
            fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
            handles.discard(handle)
            seen = 0
            with os.fdopen(fd, "rb") as stream:
                while chunk := stream.read1(4096):
                    seen += len(chunk)
                    if keep and len(output) < limit:
                        output.extend(chunk[:limit-len(output)])
                    if seen > limit:
                        exceeded.set()
                    if not keep:
                        error_count[0] = seen
        except OSError:
            exceeded.set()

    def active_count():
        account = ACCOUNTING()
        if not k.QueryInformationJobObject(job, 1, ctypes.byref(account), ctypes.sizeof(account), None):
            return None
        return int(account.ActiveProcesses)

    try:
        job = k.CreateJobObjectW(None, None)
        if not job:
            raise OSError("job_create_failed")
        limits = EXTENDED_LIMIT()
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise OSError("job_limit_failed")
        stdout_r, stdout_w = pipe()
        stderr_r, stderr_w = pipe()
        sa = SECURITY_ATTRIBUTES(ctypes.sizeof(SECURITY_ATTRIBUTES), None, True)
        nul = k.CreateFileW("NUL", 0x80000000, 3, ctypes.byref(sa), 3, 0, None)
        if not nul or nul == INVALID_HANDLE:
            raise OSError("stdin_null_failed")
        handles.add(nul)
        # Limit inherited handles to these three standard streams. A fresh
        # caller may still have unrelated inheritable handles; exclude them.
        attr_size = ctypes.c_size_t()
        k.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(attr_size))
        if not 0 < attr_size.value <= 65536:
            raise OSError("attribute_list_size_invalid")
        attribute_list = ctypes.create_string_buffer(attr_size.value)
        if not k.InitializeProcThreadAttributeList(attribute_list, 1, 0, ctypes.byref(attr_size)):
            raise OSError("attribute_list_init_failed")
        attribute_initialized = True
        inherited = (wintypes.HANDLE * 3)(nul, stdout_w, stderr_w)
        if not k.UpdateProcThreadAttribute(attribute_list, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                                           ctypes.byref(inherited), ctypes.sizeof(inherited), None, None):
            raise OSError("explicit_handle_list_failed")
        si = STARTUPINFOEX()
        si.StartupInfo.cb = ctypes.sizeof(si)
        si.StartupInfo.dwFlags = STARTF_USESTDHANDLES
        si.StartupInfo.hStdInput, si.StartupInfo.hStdOutput, si.StartupInfo.hStdError = nul, stdout_w, stderr_w
        si.lpAttributeList = ctypes.cast(attribute_list, wintypes.LPVOID)
        windows = ctypes.create_unicode_buffer(32768)
        count = k.GetWindowsDirectoryW(windows, len(windows))
        if not 0 < count < len(windows):
            raise OSError("windows_directory_unavailable")
        # No inherited PATH or unrelated environment data.
        environment = ctypes.create_unicode_buffer("SystemRoot=" + windows.value
                                                  + "\0WINDIR=" + windows.value + "\0\0")
        command = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(exe)]))
        with locked_fixture(k, exe, expected):
            if not k.CreateProcessW(str(exe), command, None, None, True,
                                    CREATE_SUSPENDED | CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT
                                    | EXTENDED_STARTUPINFO_PRESENT, environment, str(exe.parent),
                                    ctypes.cast(ctypes.byref(si), ctypes.POINTER(STARTUPINFO)), ctypes.byref(pi)):
                raise OSError("fixture_create_failed")
            launched = True
            handles.update((pi.hProcess, pi.hThread))
        k.DeleteProcThreadAttributeList(attribute_list)
        attribute_initialized = False
        close(nul); close(stdout_w); close(stderr_w)
        if not k.AssignProcessToJobObject(job, pi.hProcess):
            raise OSError("job_assignment_failed")
        assigned = True
        receipt["job_assignment_verified"] = True
        for handle, maximum, keep in ((stdout_r, STDOUT_LIMIT, True), (stderr_r, STDERR_LIMIT, False)):
            thread = threading.Thread(target=drain, args=(handle, maximum, keep), daemon=True)
            thread.start()
            threads.append(thread)
        if k.ResumeThread(pi.hThread) != 1:
            raise OSError("fixture_resume_failed")
        close(pi.hThread)
        deadline = time.monotonic() + TIMEOUT_MS / 1000
        while True:
            left = deadline - time.monotonic()
            if exceeded.is_set():
                receipt["reason"] = "bounded_output_refused"
                break
            if left <= 0:
                receipt["watchdog_timeout"] = True
                receipt["reason"] = "outer_watchdog_timeout"
                break
            wait = k.WaitForSingleObject(pi.hProcess, min(100, max(1, int(left * 1000))))
            if wait == WAIT_OBJECT_0:
                exit_code = wintypes.DWORD()
                if k.GetExitCodeProcess(pi.hProcess, ctypes.byref(exit_code)) and exit_code.value != STILL_ACTIVE:
                    receipt["process_exit"] = int(exit_code.value)
                receipt["reason"] = "process_finished"
                break
            if wait != WAIT_TIMEOUT:
                receipt["reason"] = "process_wait_failed"
                break
    except Exception:
        receipt["reason"] = "outer_guard_failed"
    finally:
        if attribute_initialized:
            k.DeleteProcThreadAttributeList(attribute_list)
        # If the job refused assignment, only our still-suspended handle can
        # be terminated. Never select another process by name or enumerate.
        if launched and not assigned:
            k.TerminateProcess(pi.hProcess, 1)
            k.WaitForSingleObject(pi.hProcess, CLEANUP_MS)
        if job:
            if assigned and active_count() != 0:
                k.TerminateJobObject(job, 1)
                until = time.monotonic() + CLEANUP_MS / 1000
                while active_count() != 0 and time.monotonic() < until:
                    time.sleep(.025)
            receipt["job_active_after_cleanup"] = active_count()
            close(job)
        for thread in threads:
            thread.join(1.0)
        for handle in list(handles):
            close(handle)
        receipt["stderr_byte_count"] = min(error_count[0], STDERR_LIMIT)
        if not exceeded.is_set() and not any(t.is_alive() for t in threads):
            receipt["fixture_summary"] = protocol_summary(bytes(output))
        receipt["status"] = outcome(receipt)
        # New receipt only; recheck local parent and never overwrite. No raw
        # pipe content, path, PID, adapter LUID, traceback, or native error.
        admit_path(k, str(receipt_path), new_file=True)
        with receipt_path.open("x", encoding="utf-8", newline="\n") as file:
            json.dump(receipt, file, indent=2, sort_keys=True)
            file.write("\n")
        print(json.dumps(receipt, sort_keys=True))
    return 0 if receipt["status"] == "pass" else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Plan or explicitly run one reviewed bounded D3D11 synthetic fixture.")
    parser.add_argument("--fixture", required=True, help="Absolute local reviewed GpuD3D11Fixture.exe")
    parser.add_argument("--sha256", required=True, help="Reviewed fixture executable SHA-256")
    parser.add_argument("--receipt", required=True, help="New absolute local receipt path")
    parser.add_argument("--run-reviewed-fixture", action="store_true",
                        help="Opt in to actual hardware activity; default is plan only")
    args = parser.parse_args(argv)
    if (os.name != "nt" or ctypes.sizeof(ctypes.c_void_p) != 8
            or sys.getwindowsversion().build < 22000):
        print(json.dumps({"status": "refused", "reason": "Windows 11 x64 required"}))
        return 2
    try:
        k = kernel_api()
        exe, receipt = validate_config(k, args.fixture, args.sha256, args.receipt)
        # Default plan validates local identity but creates no process or file.
        with locked_fixture(k, exe, args.sha256):
            pass
        if not args.run_reviewed_fixture:
            print(json.dumps({"status": "plan", "hardware_workload_started": False,
                              "fixture_hash_verified": True, "max_active_seconds": 12,
                              "max_frames": MAX_FRAMES, "max_explicit_texture_bytes": 19_136_512}))
            return 0
        return run_owned(k, exe, args.sha256, receipt)
    except Refusal:
        print(json.dumps({"status": "refused", "reason": "local scope or exact fixture identity not admitted"}))
        return 2
    except KeyboardInterrupt:
        print(json.dumps({"status": "inconclusive", "reason": "cancelled"}))
        return 1
    except Exception:
        print(json.dumps({"status": "inconclusive", "reason": "local operation or receipt failed"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
