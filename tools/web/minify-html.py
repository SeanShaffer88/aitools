#!/usr/bin/env python3
"""Minify a single HTML file: strip comments and collapse blank lines.

Usage: python3 minify-html.py INPUT.html [OUTPUT.html]
Stdlib only. Writes OUTPUT.html (default: INPUT.min.html).
"""
import re
import sys


def minify(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip() + "\n"


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else re.sub(r"\.html?$", "", src) + ".min.html"
    with open(src, encoding="utf-8") as f:
        out = minify(f.read())
    with open(dst, "w", encoding="utf-8") as f:
        f.write(out)
    print(f"{src} -> {dst} ({len(out)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
