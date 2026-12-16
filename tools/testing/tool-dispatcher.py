#!/usr/bin/env python3
"""Recommend a reviewed validation recipe. Never run it."""
import argparse
import json
from pathlib import Path
import re

LIMIT = 65536
TOKEN = re.compile(r"[a-z0-9][a-z0-9-]{0,39}", re.ASCII)
BENCHES = {"windows-11-x64", "android-device", "android-emulator", "offline"}
PREREQUISITES = {
    "explicit-evidence-files": "Supply explicit local evidence files for a read-only check.",
    "caller-verified-revision": "Supply the Git commit from trusted build evidence.",
    "isolated-windows-bench": "Use an isolated Windows 11 x64 test bench.",
    "exact-package": "Identify the exact package and its checksum.",
    "synthetic-user-data": "Prepare synthetic user files and settings.",
    "exact-debug-apk": "Identify the exact Godot Android debug APK.",
    "touch-fixture": "Prepare a synthetic scene with touch and multitouch inputs.",
    "physical-touch": "Keep physical-device touch checks open after emulator tests.",
    "reviewed-docs-diff": "Confirm the reviewed diff changes only documentation.",
}
REASONS = {
    ("evidence", "any", "junit"): "Check a recorded test report against an explicit required list.",
    ("evidence", "any", "gate-failure"): "Summarize a recorded GateRunner failure without rerunning any step.",
    ("installer", "windows-11-x64", "lifecycle"):
        "Installer lifecycle checks need the target Windows bench and exact package.",
    ("godot", "android", "touch"):
        "Godot Android touch checks need an APK and a touch-capable test bench.",
    ("docs", "any", "docs-only"):
        "A docs-only change can start with offline documentation checks.",
}


def reject_duplicates(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


def token(value):
    return isinstance(value, str) and TOKEN.fullmatch(value) is not None


def load_catalog(path):
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=reject_duplicates)
    if (not isinstance(data, dict) or set(data) != {"version", "recipes"}
            or type(data["version"]) is not int or data["version"] != 1
            or not isinstance(data["recipes"], list) or len(data["recipes"]) > 100):
        raise ValueError
    ids = set()
    for recipe in data["recipes"]:
        if (not isinstance(recipe, dict)
                or set(recipe) != {"id", "job_kind", "platform", "scope", "benches", "prerequisites"}
                or not token(recipe["id"]) or recipe["id"] in ids
                or not all(token(recipe[key]) for key in ("job_kind", "platform", "scope"))
                or tuple(recipe[key] for key in ("job_kind", "platform", "scope")) not in REASONS):
            raise ValueError
        ids.add(recipe["id"])
        for key, choices in (("benches", BENCHES), ("prerequisites", PREREQUISITES)):
            entries = recipe[key]
            if (not isinstance(entries, list) or not entries
                    or not all(token(entry) and entry in choices for entry in entries)
                    or len(set(entries)) != len(entries)):
                raise ValueError
        required = {
            "installer": {"isolated-windows-bench", "exact-package", "synthetic-user-data"},
            "godot": {"exact-debug-apk", "touch-fixture", "physical-touch"},
            "docs": {"reviewed-docs-diff"},
            "evidence": ({"explicit-evidence-files", "caller-verified-revision"}
                         if recipe["scope"] == "gate-failure" else {"explicit-evidence-files"}),
        }[recipe["job_kind"]]
        allowed = {
            "installer": {"windows-11-x64"},
            "godot": {"android-device", "android-emulator"},
            "docs": {"offline"},
            "evidence": {"offline"},
        }[recipe["job_kind"]]
        if set(recipe["prerequisites"]) != required or not set(recipe["benches"]) <= allowed:
            raise ValueError
    return data["recipes"]


def recommend(catalog, selection, bench):
    candidates = [recipe for recipe in catalog if
                  tuple(recipe[key] for key in ("job_kind", "platform", "scope")) == selection]
    if not candidates:
        return "unknown", {"reason": "No reviewed recipe matches this job, platform, and scope."}
    if bench is not None:
        candidates = [recipe for recipe in candidates if bench in recipe["benches"]]
        if not candidates:
            return "bench-unavailable", {"reason": "The reported bench cannot serve this job."}
    if len(candidates) != 1:
        return "ambiguous", {"reason": "More than one reviewed recipe matches. Do not choose automatically."}
    recipe = candidates[0]
    return "recommended", {
        "recipe_id": recipe["id"],
        "reason": REASONS[selection],
        "bench_status": "not-reported" if bench is None else "reported-compatible",
        "acceptable_benches": recipe["benches"],
        "prerequisites": [PREREQUISITES[key] for key in recipe["prerequisites"]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--catalog", required=True, type=Path)
    for key in ("job-kind", "platform", "scope"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--bench")
    args = parser.parse_args()
    selection = (args.job_kind, args.platform, args.scope)
    try:
        if not all(token(value) for value in selection) or (
                args.bench is not None and args.bench not in BENCHES | {"none"}):
            raise ValueError
        status, details = recommend(load_catalog(args.catalog), selection, args.bench)
    except (OSError, ValueError, RecursionError):
        status, details = "invalid-input", {"reason": "Use valid selectors and a version 1 reviewed catalog."}
    print(json.dumps({"version": 1, "status": status, **details}, indent=2))
    return 0 if status == "recommended" else 2 if status == "invalid-input" else 1


if __name__ == "__main__":
    raise SystemExit(main())
