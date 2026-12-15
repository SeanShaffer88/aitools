"""Suggest checks from a reviewed recipe and Git name-status evidence. Runs nothing."""
import argparse
from fnmatch import fnmatchcase
import json
from pathlib import Path
import re
import sys

LIMIT = 2 * 1024 * 1024


def read(path):
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("Input exceeds 2 MiB")
    return data


def paths(raw):
    if not raw:
        return set()
    parts = iter(raw.decode("utf-8").split("\0"))
    result = set()
    while True:
        status = next(parts, None)
        if status == "":
            if next(parts, None) is not None:
                raise ValueError("Unexpected empty diff field")
            return result
        if status is None or not re.fullmatch(r"[ADMT]|[RC](?:100|[0-9]{1,2})", status):
            raise ValueError("Unsupported or truncated name-status record")
        for _ in range(2 if status[0] in "RC" else 1):
            path = next(parts, None)
            if not path or any(part in ("", ".", "..") for part in path.split("/")):
                raise ValueError("Expected a repository-relative Git path")
            result.add(path)
            if len(result) > 5000:
                raise ValueError("Too many changed paths")


def plan(recipe, changed):
    if not isinstance(recipe, dict) or set(recipe) != {"schema_version", "checks"} or type(recipe["schema_version"]) is not int or recipe["schema_version"] != 1:
        raise ValueError("Expected recipe schema version 1")
    if not isinstance(recipe["checks"], list) or not 1 <= len(recipe["checks"]) <= 100:
        raise ValueError("Expected at least one check")
    selected, matched, ids = [], set(), set()
    for item in recipe["checks"]:
        if not isinstance(item, dict) or set(item) != {"id", "label", "kind", "rank", "always", "patterns"}:
            raise ValueError("Invalid check fields; recipes cannot contain commands")
        key, label, kind, rank, always, patterns = (item[k] for k in ("id","label","kind","rank","always","patterns"))
        if (not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", key)
            or key in ids or not isinstance(label, str) or not label.strip() or len(label) > 250
            or kind not in ("automatic", "manual", "release") or type(rank) is not int or not 0 <= rank <= 100
            or type(always) is not bool or not isinstance(patterns, list) or len(patterns) > 20
            or not all(isinstance(p, str) and 0 < len(p) <= 250 for p in patterns)
            or (not always and not patterns)):
            raise ValueError("Invalid or duplicate check")
        ids.add(key)
        hits = sorted(p for p in changed if any(fnmatchcase(p, pattern) for pattern in patterns))
        matched.update(hits)
        if always or hits:
            selected.append({"id": key, "label": label, "kind": kind, "rank": rank,
                             "always": always, "matched_paths": hits})
    unknown = sorted(changed - matched)
    return {"status": "review_required" if unknown else "planned", "unmatched_paths": unknown,
            "checks": sorted(selected, key=lambda c: (c["rank"], c["id"])),
            "limitation": "Advice only. No checks ran. This does not waive any project requirement."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("diff", type=Path, help="Git diff --name-status -z bytes")
    args = parser.parse_args()
    try:
        result = plan(json.loads(read(args.recipe)), paths(read(args.diff)))
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Cannot plan: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 1 if result["unmatched_paths"] else 0


if __name__ == "__main__":
    sys.exit(main())
