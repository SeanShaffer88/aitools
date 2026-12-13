#!/usr/bin/env python3
"""Compile-check Lua files with a real Lua 5.1 runtime (via lupa).

Usage: python3 compile-check-lua51.py FILE.lua [FILE2.lua ...]

WoW addons run on Lua 5.1. A file can pass a static lint and still fail
to compile in the game — most often by crossing the 200 active locals
limit in one chunk. This tool loads each file with the real 5.1 compiler
(loadstring) and prints OK or the compiler's error per file. It first
self-tests that the 200-local limit is enforced, so a pass means the
check itself works.

Needs the `lupa` Python package (pip install lupa).
Exit: 0 = every file compiled, 1 = a file failed or lupa is missing,
2 = usage error.
"""

import argparse
import sys


def main():
    ap = argparse.ArgumentParser(
        description="Compile-check Lua files with a real Lua 5.1 runtime.")
    ap.add_argument("files", nargs="+", help="the .lua files to compile-check")
    args = ap.parse_args()

    try:
        from lupa import lua51
    except ImportError:
        print("FAIL: the lupa package is not installed (pip install lupa)", file=sys.stderr)
        return 1

    lua = lua51.LuaRuntime()
    compile_src = lua.eval(
        "function(src, name) local f, err = loadstring(src, name) return f ~= nil, err end")

    # Self-test: 201 locals in one chunk must fail, 199 must pass.
    ok_many, err_many = compile_src(
        "\n".join(f"local v{i} = {i}" for i in range(201)), "=selftest201")
    ok_few, _ = compile_src(
        "\n".join(f"local v{i} = {i}" for i in range(199)), "=selftest199")
    print(f"self-test: 199 locals ok={ok_few}; 201 locals ok={ok_many} ({err_many})")
    if ok_many or not ok_few:
        print("FAIL: self-test failed; the 200-local limit is not enforced as expected",
              file=sys.stderr)
        return 1

    status = 0
    for path in args.files:
        try:
            with open(path, "rb") as fh:
                src = fh.read().decode("utf-8")
        except OSError as exc:
            print(f"{path}: FAIL: {exc}")
            status = 1
            continue
        name = "=" + path.replace("\\", "/").split("/")[-1]
        ok, err = compile_src(src, name)
        print(f"{path}: {'OK' if ok else 'FAIL: ' + str(err)}")
        if not ok:
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
