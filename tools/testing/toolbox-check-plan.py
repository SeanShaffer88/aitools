"""Select suggested checks from two saved Git revisions and a reviewed recipe."""

import argparse
import hashlib
import importlib.util
import json
import re
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from toolbox_run_control import real_path

HERE = Path(__file__).resolve().parent
MAX_DIFF = 2 * 1024 * 1024
MAX_NAMES = 512
MAX_MATCH_PREVIEW = 12


def sibling(filename, name):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    if not spec or not spec.loader:
        raise ValueError("A Toolbox program is missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pairs(items):
    result = {}
    for key, val in items:
        if key in result:
            raise ValueError("The check recipe has a duplicate key")
        result[key] = val
    return result


def read_recipe(name):
    path = real_path(name)
    with path.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("The check recipe is larger than 64 KiB")
    return json.loads(raw, object_pairs_hook=pairs), hashlib.sha256(raw).hexdigest()



def coverage_rows(raw, git):
    """Parse the exact Git raw tree delta, retaining both rename sides."""
    if not raw:
        return []
    fields = raw.decode("utf-8", errors="strict").split("\0")
    if fields.pop() != "":
        raise ValueError("Truncated raw change manifest")
    rows, seen = [], set()
    index = 0
    while index < len(fields):
        match = re.fullmatch(r":([0-7]{6}) ([0-7]{6}) ([0-9a-f]{40}|[0-9a-f]{64}) ([0-9a-f]{40}|[0-9a-f]{64}) ([ADMT]|R(?:100|[0-9]{1,2}))", fields[index])
        if match is None:
            raise ValueError("Unsupported raw change record")
        om, nm, old, new, status = match.groups()
        index += 1
        count = 2 if status.startswith("R") else 1
        if index + count > len(fields):
            raise ValueError("Truncated raw change paths")
        names = fields[index:index+count]
        index += count
        before = None if status == "A" else {"mode": om, "object_id": old}
        after = None if status == "D" else {"mode": nm, "object_id": new}
        for i, path in enumerate(names):
            git.safe_path(path)
            if path in seen or len(seen) >= MAX_NAMES:
                raise ValueError("Duplicate or excessive coverage path")
            seen.add(path)
            row = {"path": path, "change": status, "before": before, "after": after}
            if count == 2:
                row.update(rename_peer=names[1-i], rename_side="before" if i == 0 else "after")
                row["after" if i == 0 else "before"] = None
            rows.append(row)
    return sorted(rows, key=lambda row: row["path"])


def review_coverage(args, git, root, base, head, recipe_hash, changed, result):
    """Record supplied review claims; confirm only exact saved source line bounds."""
    raw, _ = git.git(root, ["diff", "--raw", "--no-abbrev", "-z", "-M50%", "--no-ext-diff",
                             "--no-textconv", "--no-relative", "--ignore-submodules=none", base, head, "--"], limit=MAX_DIFF)
    rows = coverage_rows(raw, git)
    if {row["path"] for row in rows} != changed:
        raise ValueError("Raw and name-status manifests differ")
    binding = {"schema_version": 1, "base_commit": base, "head_commit": head,
               "recipe_sha256": recipe_hash, "change_manifest_sha256": hashlib.sha256(raw).hexdigest()}
    entries = {}
    if args.review_evidence:
        request, _ = read_recipe(args.review_evidence)
        if (not isinstance(request, dict) or set(request) != set(binding) | {"entries"}
                or type(request.get("schema_version")) is not int
                or any(request.get(key) != value for key, value in binding.items())):
            raise ValueError("Review evidence binding differs from the saved change or recipe")
        if not isinstance(request["entries"], list) or len(request["entries"]) > len(rows):
            raise ValueError("Review evidence entries exceed changed paths")
        for entry in request["entries"]:
            if (not isinstance(entry, dict) or set(entry) != {"path", "state", "reason", "lines"}
                    or not isinstance(entry["path"], str) or entry["path"] in entries
                    or entry["path"] not in changed or entry["state"] not in
                    ("reviewed", "excluded", "generated", "skipped")
                    or not isinstance(entry["reason"], str) or not entry["reason"].strip()
                    or len(entry["reason"]) > 250 or any(ord(c) < 32 for c in entry["reason"])
                    or not isinstance(entry["lines"], list) or len(entry["lines"]) > 8
                    or (entry["state"] != "reviewed" and entry["lines"])):
                raise ValueError("Invalid or duplicate declared review entry")
            entries[entry["path"]] = entry
    known_checks = {check["id"] for check in result["checks"]}
    cache = {}
    consumed = 0
    for row in rows:
        matches = [check["id"] for check in result["checks"] if row["path"] in check["matched_paths"]]
        row["matched_check_ids"] = matches
        row["mapping"] = "mapped" if matches else "unmapped"
        supplied = entries.get(row["path"])
        row.update(state="unknown", reason=None, lines=[])
        if not supplied:
            continue
        row.update(state=supplied["state"], reason=supplied["reason"])
        for line in supplied["lines"]:
            if (not isinstance(line, dict) or set(line) != {"side", "start", "end", "check_id"}
                    or line["side"] not in ("before", "after") or type(line["start"]) is not int
                    or type(line["end"]) is not int or not 1 <= line["start"] <= line["end"]
                    or not isinstance(line["check_id"], str) or line["check_id"] not in known_checks
                    or line["check_id"] not in matches):
                raise ValueError("Invalid or unmapped declared line evidence")
            obj = row[line["side"]]
            if obj is None or obj["mode"] not in ("100644", "100755"):
                raise ValueError("Line evidence requires an ordinary committed blob on the selected side")
            oid = obj["object_id"]
            if oid not in cache:
                size = int(git.git(root, ["cat-file", "-s", oid], limit=64)[0])
                if size > 1024 * 1024 or consumed + size > 8 * 1024 * 1024:
                    raise ValueError("Committed line evidence exceeds byte budget")
                blob = git.git(root, ["cat-file", "blob", oid], limit=1024 * 1024)[0]
                if len(blob) != size or b"\0" in blob:
                    raise ValueError("Line evidence requires a bounded text blob")
                blob.decode("utf-8", errors="strict")
                consumed += size
                cache[oid] = blob.count(b"\n") + int(bool(blob) and not blob.endswith(b"\n"))
            if line["end"] > cache[oid]:
                raise ValueError("Declared line evidence is outside the selected committed blob")
            row["lines"].append({**line, "object_id": oid, "line_bounds_checked": True})
    complete = all(row["mapping"] == "mapped" and row["state"] == "reviewed" for row in rows)
    return {**binding, "diff_format": "git raw -z no-abbrev rename50 tree-object manifest (not a patch hash)",
            "entries": rows, "all_paths_declared_reviewed": all(row["state"] == "reviewed" for row in rows),
            "declared_coverage_complete": complete, "semantic_review_verified": False,
            "limitation": "Review states are supplied claims, not verified code quality. Line bounds alone are checked. No tests or release requirements are waived."}, complete


def plan(args):
    git = sibling("toolbox-git-task.py", "check_plan_git")
    planner = sibling("change-to-check.py", "check_plan_engine")
    root = git.read_root(args.repo)
    base, head = git.revision(root, args.base), git.revision(root, args.head)
    _, related = git.git(root, ["merge-base", "--is-ancestor", base, head], codes=(0, 1))
    if related:
        raise ValueError("The selected base must be part of the newer revision's history")
    recipe, recipe_hash = read_recipe(args.recipe)
    change, _ = git.git(root, ["diff", "--name-status", "-z", "-M", "--no-ext-diff",
                              "--no-textconv", base, head, "--"], limit=MAX_DIFF)
    changed = planner.paths(change)
    if len(changed) > MAX_NAMES:
        raise ValueError("The plan has more than 512 changed paths; select a smaller revision range")
    for name in changed:
        git.safe_path(name)
    result = planner.plan(recipe, changed)
    complete = True
    if args.coverage or args.review_evidence:
        result["coverage"], complete = review_coverage(args, git, root, base, head, recipe_hash, changed, result)
        if not complete:
            result["status"] = "review_required"
    unknown = result["unmatched_paths"]
    result["unmatched_count"] = len(unknown)
    result["unmatched_paths"] = unknown[:MAX_MATCH_PREVIEW]
    for row in result["checks"]:
        row["matched_count"] = len(row["matched_paths"])
        row["matched_paths"] = row["matched_paths"][:MAX_MATCH_PREVIEW]
    result.update(schema=1, base_commit=base, head_commit=head, recipe_sha256=recipe_hash,
                  changed_count=len(changed), includes_uncommitted=False,
                  checks_ran=False, release_requirements_waived=False)
    return result, 1 if unknown or not complete else 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--base", required=True)
    p.add_argument("--head", default="HEAD")
    p.add_argument("--recipe", type=Path, required=True)
    p.add_argument("--coverage", action="store_true", help="Include exact saved change and declared review coverage")
    p.add_argument("--review-evidence", type=Path, help="Validate claims bound to the exact coverage manifest")
    try:
        result, code = plan(p.parse_args(argv))
    except (OSError, ValueError, RecursionError) as exc:
        result, code = {"schema": 1, "status": "refused", "reason": str(exc),
                        "checks_ran": False, "release_requirements_waived": False}, 2
    print(json.dumps(result, ensure_ascii=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
