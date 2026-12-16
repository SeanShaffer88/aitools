"""Select suggested checks from two saved Git revisions and a reviewed recipe."""

import argparse
import hashlib
import importlib.util
import json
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
    unknown = result["unmatched_paths"]
    result["unmatched_count"] = len(unknown)
    result["unmatched_paths"] = unknown[:MAX_MATCH_PREVIEW]
    for row in result["checks"]:
        row["matched_count"] = len(row["matched_paths"])
        row["matched_paths"] = row["matched_paths"][:MAX_MATCH_PREVIEW]
    result.update(schema=1, base_commit=base, head_commit=head, recipe_sha256=recipe_hash,
                  changed_count=len(changed), includes_uncommitted=False,
                  checks_ran=False, release_requirements_waived=False)
    return result, 1 if unknown else 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--base", required=True)
    p.add_argument("--head", default="HEAD")
    p.add_argument("--recipe", type=Path, required=True)
    try:
        result, code = plan(p.parse_args(argv))
    except (OSError, ValueError, RecursionError) as exc:
        result, code = {"schema": 1, "status": "refused", "reason": str(exc),
                        "checks_ran": False, "release_requirements_waived": False}, 2
    print(json.dumps(result, ensure_ascii=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
