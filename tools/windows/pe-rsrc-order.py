#!/usr/bin/env python3
"""Show the root type order of a PE file's .rsrc (resource) section.

Usage: python3 pe-rsrc-order.py FILE.exe [FILE2.exe ...]

Windows picks some resources (notably the application icon) by order in
the resource tree, so a build that emits resource types out of ascending
order can ship the wrong icon. This prints the root type IDs in stored
order and says whether they are ascending. It reads the PE directly and
needs no external tools.

Exit: 0 = read OK, 1 = runtime failure, 2 = usage error.
"""

import argparse
import struct
import sys


def rsrc_order(path):
    data = open(path, "rb").read()
    if data[:2] != b"MZ":
        raise ValueError("not a PE file (no MZ header)")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    opt = struct.unpack_from("<H", data, pe + 20)[0]
    magic = struct.unpack_from("<H", data, pe + 24)[0]
    dd = pe + 24 + (112 if magic == 0x20B else 96)
    rsrc_rva = struct.unpack_from("<I", data, dd + 2 * 8)[0]
    secs = []
    soff = pe + 24 + opt
    for i in range(nsec):
        o = soff + i * 40
        vs, va, rs, ra = struct.unpack_from("<IIII", data, o + 8)
        secs.append((va, max(vs, rs), ra))

    def rva2off(rva):
        for va, span, ra in secs:
            if va <= rva < va + span:
                return ra + (rva - va)
        return None

    base = rva2off(rsrc_rva)
    if base is None:
        raise ValueError("no .rsrc section")
    order = []
    named, ids = struct.unpack_from("<HH", data, base + 12)
    for i in range(named + ids):
        e = base + 16 + i * 8
        order.append(struct.unpack_from("<I", data, e)[0] & 0xFFFF)
    return order


def main():
    ap = argparse.ArgumentParser(description="Show a PE file's .rsrc root type order.")
    ap.add_argument("files", nargs="+", help="the .exe or .dll files to inspect")
    args = ap.parse_args()
    status = 0
    for path in args.files:
        try:
            order = rsrc_order(path)
        except (OSError, ValueError) as exc:
            print(f"FAIL: {path}: {exc}", file=sys.stderr)
            status = 1
            continue
        name = path.replace("\\", "/").split("/")[-1]
        verdict = "ASCENDING" if order == sorted(order) else "NOT SORTED"
        print(f"{name} root .rsrc type order: {order} {verdict}")
    return status


if __name__ == "__main__":
    sys.exit(main())
