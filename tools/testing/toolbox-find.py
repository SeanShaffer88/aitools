#!/usr/bin/env python3
"""Search the compact local Toolbox source catalog without running a tool."""
import argparse
import json
from pathlib import Path
import re
import stat

CATALOG = Path(__file__).absolute().parents[2] / "docs" / "AI-CATALOG.min.json"
COLUMNS = ["path", "category", "summary", "platforms", "requires"]
PLATFORMS = ("windows", "linux", "macos")
NOTICE = "Source catalog only; not installation readiness."
PATH = re.compile(r"tools/(?:(?:[A-Za-z0-9_][A-Za-z0-9_.-]*)/)*[A-Za-z0-9_][A-Za-z0-9_.-]*\.(?:py|sh|ps1)")
CATEGORY = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
TOKEN = re.compile(r"[a-z0-9]+")


def plain(value, limit):
    return isinstance(value, str) and 0 < len(value) <= limit and value.isprintable()


def load_index(path):
    for item in (path.parent, path):
        info = item.lstat()
        expected = stat.S_ISREG if item == path else stat.S_ISDIR
        if (not expected(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("catalog must be an ordinary local file")
    with path.open("rb") as stream:
        raw = stream.read(262145)
    if len(raw) > 262144:
        raise ValueError("catalog too large")
    data = json.loads(raw)
    if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != 1 or data.get("columns") != COLUMNS:
        raise ValueError("invalid catalog schema")
    rows = data.get("tools")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 2048:
        raise ValueError("invalid tool count")
    seen = set()
    result = []
    for row in rows:
        if not isinstance(row, list) or len(row) != len(COLUMNS):
            raise ValueError("invalid tool row")
        name, category, summary, platforms, requires = row
        if (not plain(name, 180) or not PATH.fullmatch(name) or name.lower() in seen
                or any(part.endswith(".") for part in name.split("/"))):
            raise ValueError("invalid or duplicate source path")
        seen.add(name.lower())
        if category != "." and (not plain(category, 40) or not CATEGORY.fullmatch(category)):
            raise ValueError("invalid category")
        if summary is not None and not plain(summary, 120):
            raise ValueError("invalid summary")
        if platforms is not None and (not isinstance(platforms, list) or not 1 <= len(platforms) <= 3
                or any(item not in PLATFORMS for item in platforms) or len(set(platforms)) != len(platforms)):
            raise ValueError("invalid platforms")
        if requires is not None and (not isinstance(requires, list) or len(requires) > 12
                or any(not plain(item, 100) for item in requires) or len(set(requires)) != len(requires)):
            raise ValueError("invalid requirements")
        result.append(dict(zip(COLUMNS, row)))
    return result


def search(rows, query, category, platform, limit):
    query = query.lower().strip()
    words = set(TOKEN.findall(query))
    hits = []
    for row in rows:
        name = row["path"].lower()
        leaf = name.rsplit("/", 1)[-1]
        stem = leaf.rsplit(".", 1)[0]
        if category and row["category"] != category:
            continue
        if platform and platform not in (row["platforms"] or []):
            continue
        filename_words = set(TOKEN.findall(name))
        haystack = filename_words | set(TOKEN.findall((row["summary"] or "").lower()))
        score = (4 if query in (name, leaf, stem) else 3 if query in name else
                 2 if words <= filename_words else 1 if words <= haystack else 0)
        if score:
            hits.append((-score, name, row))
    hits.sort()
    return {"schema": 1, "notice": NOTICE, "match_count": len(hits),
            "truncated": len(hits) > limit, "results": [hit[2] for hit in hits[:limit]]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("phrase", nargs="?")
    parser.add_argument("--query")
    parser.add_argument("--category")
    parser.add_argument("--platform", choices=PLATFORMS)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--format", choices=("json", "text"), default="json")
    args = parser.parse_args(argv)
    query = args.query if args.query is not None else args.phrase
    if (args.query is not None and args.phrase is not None) or not plain(query, 120) or not TOKEN.search(query.lower()):
        parser.error("provide one printable search phrase (up to 120 characters)")
    if args.category is not None and not CATEGORY.fullmatch(args.category):
        parser.error("invalid category")
    if not 1 <= args.limit <= 12:
        parser.error("limit must be between 1 and 12")
    try:
        result = search(load_index(CATALOG), query, args.category, args.platform, args.limit)
    except (OSError, ValueError, RecursionError):
        parser.error("the checked-in compact catalog is missing or invalid")
    if args.format == "json":
        print(json.dumps(result, ensure_ascii=True, separators=(",", ":")))
    else:
        print(NOTICE)
        print(f'{result["match_count"]} matches; showing {len(result["results"])}.')
        for row in result["results"]:
            platforms = ", ".join(row["platforms"] or []) or "unknown"
            requires = ("unknown" if row["requires"] is None else
                        ", ".join(row["requires"]) or "none listed")
            line = f'{row["path"]}: {row["summary"] or "summary unknown"} [{platforms}; {requires}]'
            print(line.encode("ascii", errors="backslashreplace").decode("ascii"))
    return 0 if result["results"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
