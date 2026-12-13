#!/usr/bin/env python3
"""List the DLLs a Windows PE file imports, and flag non-system DLLs.

Usage: python3 pe-imports.py FILE.exe [--system-only]

A self-contained Windows program should import only Windows system DLLs
(and its own bundled files, which show up as non-system entries to check).
This reads the PE import directory directly; it needs no external tools.

Exit: 0 = read OK (and, with --system-only, every import is a system DLL),
1 = runtime failure, 2 = usage error.
"""

import argparse
import struct
import sys

SYSTEM_DLLS = {
    "kernel32.dll", "kernelbase.dll", "ntdll.dll", "user32.dll", "gdi32.dll",
    "gdi32full.dll", "advapi32.dll", "msvcrt.dll", "ucrtbase.dll",
    "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll",
    "shell32.dll", "shlwapi.dll", "ole32.dll", "oleaut32.dll", "combase.dll",
    "rpcrt4.dll", "ws2_32.dll", "secur32.dll", "bcrypt.dll", "crypt32.dll",
    "setupapi.dll", "cfgmgr32.dll", "powrprof.dll", "imm32.dll",
    "win32u.dll", "msvcp_win.dll", "comdlg32.dll", "comctl32.dll",
    "dwmapi.dll", "uxtheme.dll", "version.dll", "winmm.dll", "psapi.dll",
    "iphlpapi.dll", "dnsapi.dll", "bcryptprimitives.dll", "normaliz.dll",
    "msimg32.dll", "hid.dll", "netapi32.dll", "wtsapi32.dll", "userenv.dll",
    "dwrite.dll", "dxgi.dll", "d3d11.dll", "dbghelp.dll", "propsys.dll",
    "api-ms-win-crt-runtime-l1-1-0.dll", "api-ms-win-crt-string-l1-1-0.dll",
    "api-ms-win-crt-stdio-l1-1-0.dll", "api-ms-win-crt-heap-l1-1-0.dll",
    "api-ms-win-crt-math-l1-1-0.dll", "api-ms-win-crt-locale-l1-1-0.dll",
    "api-ms-win-crt-convert-l1-1-0.dll", "api-ms-win-crt-time-l1-1-0.dll",
    "api-ms-win-crt-filesystem-l1-1-0.dll", "api-ms-win-crt-environment-l1-1-0.dll",
    "api-ms-win-crt-utility-l1-1-0.dll", "api-ms-win-crt-process-l1-1-0.dll",
    "api-ms-win-crt-conio-l1-1-0.dll", "api-ms-win-crt-private-l1-1-0.dll",
    "api-ms-win-core-synch-l1-2-0.dll", "api-ms-win-core-synch-l1-1-0.dll",
    "api-ms-win-core-processthreads-l1-1-0.dll", "api-ms-win-core-file-l1-1-0.dll",
    "api-ms-win-core-libraryloader-l1-2-0.dll", "api-ms-win-core-rtlsupport-l1-1-0.dll",
    "api-ms-win-core-errorhandling-l1-1-0.dll", "api-ms-win-core-string-l1-1-0.dll",
    "api-ms-win-core-datetime-l1-1-0.dll", "api-ms-win-core-localization-l1-2-0.dll",
    "api-ms-win-core-debug-l1-1-0.dll", "api-ms-win-core-handle-l1-1-0.dll",
    "api-ms-win-core-heap-l1-1-0.dll", "api-ms-win-core-console-l1-1-0.dll",
    "api-ms-win-core-processenvironment-l1-1-0.dll", "api-ms-win-core-memory-l1-1-0.dll",
    "api-ms-win-core-sysinfo-l1-1-0.dll", "api-ms-win-core-profile-l1-1-0.dll",
    "api-ms-win-core-interlocked-l1-1-0.dll", "api-ms-win-core-fibers-l1-1-0.dll",
    "api-ms-win-core-util-l1-1-0.dll", "api-ms-win-core-synch-l1-2-1.dll",
    "api-ms-win-security-base-l1-1-0.dll", "api-ms-win-eventing-provider-l1-1-0.dll",
    "api-ms-win-core-delayload-l1-1-1.dll", "api-ms-win-core-delayload-l1-1-0.dll",
    "api-ms-win-core-apiquery-l1-1-0.dll", "api-ms-win-core-threadpool-l1-2-0.dll",
    "api-ms-win-core-namedpipe-l1-1-0.dll", "api-ms-win-core-io-l1-1-0.dll",
    "api-ms-win-core-job-l1-1-0.dll", "api-ms-win-core-largeinteger-l1-1-0.dll",
    "api-ms-win-core-registry-l1-1-0.dll", "api-ms-win-core-shlwapi-legacy-l1-1-0.dll",
    "api-ms-win-shcore-scaling-l1-1-1.dll", "api-ms-win-core-winrt-l1-1-0.dll",
    "api-ms-win-core-winrt-string-l1-1-0.dll", "api-ms-win-core-com-l1-1-0.dll",
    "api-ms-win-core-path-l1-1-0.dll", "api-ms-win-core-state-helpers-l1-1-0.dll",
    "api-ms-win-security-lsalookup-l2-1-0.dll", "api-ms-win-security-sddl-l1-1-0.dll",
    "api-ms-win-eventlog-legacy-l1-1-0.dll", "api-ms-win-core-kernel32-legacy-l1-1-1.dll",
    "api-ms-win-core-stringansi-l1-1-0.dll", "api-ms-win-core-string-obsolete-l1-1-0.dll",
    "api-ms-win-mm-ssp-l1-1-0.dll", "api-ms-win-service-core-l1-1-0.dll",
    "api-ms-win-service-management-l1-1-0.dll", "api-ms-win-service-management-l2-1-0.dll",
    "api-ms-win-service-winsvc-l1-1-0.dll", "api-ms-win-security-audit-l1-1-0.dll",
    "api-ms-win-security-base-l1-2-0.dll", "api-ms-win-core-localization-obsolete-l1-2-0.dll",
    "api-ms-win-core-file-l1-2-0.dll", "api-ms-win-core-file-l2-1-0.dll",
    "api-ms-win-core-timezone-l1-1-0.dll", "api-ms-win-core-console-l2-1-0.dll",
    "api-ms-win-core-console-l1-2-0.dll", "api-ms-win-core-psapi-l1-1-0.dll",
    "api-ms-win-core-psapi-obsolete-l1-1-0.dll", "api-ms-win-core-realtime-l1-1-0.dll",
    "api-ms-win-core-wow64-l1-1-0.dll", "api-ms-win-core-xstate-l2-1-0.dll",
    "api-ms-win-core-libraryloader-l1-2-1.dll", "api-ms-win-core-libraryloader-l1-2-2.dll",
    "api-ms-win-downlevel-kernel32-l2-1-0.dll", "ext-ms-win-ntuser-window-l1-1-0.dll",
}


def read_imports(path):
    data = open(path, "rb").read()
    if data[:2] != b"MZ":
        raise ValueError("not a PE file (no MZ header)")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("not a PE file (no PE signature)")
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe + 20)[0]
    magic = struct.unpack_from("<H", data, pe + 24)[0]
    dd_base = pe + 24 + (112 if magic == 0x20B else 96)
    imp_rva, _imp_size = struct.unpack_from("<II", data, dd_base + 1 * 8)
    secs = []
    soff = pe + 24 + opt_size
    for i in range(nsec):
        o = soff + i * 40
        vsize, vaddr, rsize, raddr = struct.unpack_from("<IIII", data, o + 8)
        secs.append((vaddr, max(vsize, rsize), raddr))

    def rva2off(rva):
        for vaddr, span, raddr in secs:
            if vaddr <= rva < vaddr + span:
                return raddr + (rva - vaddr)
        return None

    names = []
    off = rva2off(imp_rva)
    if off is None:
        return names
    while True:
        entry = data[off:off + 20]
        if len(entry) < 20 or entry == b"\0" * 20:
            break
        name_rva = struct.unpack_from("<I", entry, 12)[0]
        noff = rva2off(name_rva)
        if noff is None:
            break
        end = data.index(b"\0", noff)
        names.append(data[noff:end].decode("ascii", errors="replace"))
        off += 20
    return names


def main():
    ap = argparse.ArgumentParser(description="List a PE file's imported DLLs.")
    ap.add_argument("file", help="the .exe or .dll to inspect")
    ap.add_argument("--system-only", action="store_true",
                    help="exit 1 if any import is not a known Windows system DLL")
    args = ap.parse_args()
    try:
        names = read_imports(args.file)
    except (OSError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    if not names:
        print("No import directory found (static or packed binary?).")
        return 0
    non_system = []
    for name in names:
        is_system = name.lower() in SYSTEM_DLLS or name.lower().startswith(("api-ms-", "ext-ms-"))
        print(f"{'system    ' if is_system else 'NON-SYSTEM'}  {name}")
        if not is_system:
            non_system.append(name)
    if args.system_only and non_system:
        print(f"FAIL: {len(non_system)} non-system import(s): {', '.join(non_system)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
