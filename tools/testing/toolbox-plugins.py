"""List, validate, and preview local, data-only Toolbox recipes."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
import re
import stat

from toolbox_run_control import audited_external, clean_environment, digest_file, real_path

ID = re.compile(r"[a-z][a-z0-9-]{0,39}", re.ASCII)
SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,79}", re.ASCII)
DOS = re.compile(r"(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])", re.I)
ADAPTERS = {
    "junit-evidence": ("report", "required"),
    "gate-failure-brief": ("run", "log", "revision"),
}


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def pathsafe(value):
    if not isinstance(value, str) or len(value) > 400:
        raise ValueError("invalid relative evidence path")
    parts = value.split("/")
    if not all(SEGMENT.fullmatch(p) and not p.endswith((" ", "."))
               and not DOS.fullmatch(p.split(".", 1)[0].rstrip()) for p in parts):
        raise ValueError("invalid relative evidence path")
    return parts


def read_definition(path):
    path = real_path(path)
    with path.open("rb") as file:
        raw = file.read(8193)
    if len(raw) > 8192:
        raise ValueError("recipe exceeds 8192 bytes")
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if type(obj) is not dict or set(obj) != {"schema", "id", "adapter", "inputs"}:
        raise ValueError("recipe fields must be schema, id, adapter and inputs")
    if type(obj["schema"]) is not int or obj["schema"] != 1:
        raise ValueError("unknown recipe schema")
    if not isinstance(obj["id"], str) or not ID.fullmatch(obj["id"]):
        raise ValueError("invalid recipe id")
    adapter, inputs = obj["adapter"], obj["inputs"]
    if not isinstance(adapter, str) or adapter not in ADAPTERS:
        raise ValueError("adapter is not an approved offline check")
    if type(inputs) is not dict or set(inputs) != set(ADAPTERS[adapter]):
        raise ValueError("input keys do not match the adapter")
    for key, value in inputs.items():
        if key == "revision":
            if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{40}", value) or not int(value, 16):
                raise ValueError("provide a full nonzero Git revision")
        else:
            pathsafe(value)
    return obj, hashlib.sha256(raw).hexdigest()


def catalog(root):
    root = real_path(root, directory=True)
    paths = []
    for path in root.iterdir():
        if path.suffix.lower() != ".json":
            continue
        paths.append(path)
        if len(paths) > 64:
            raise ValueError("catalog exceeds 64 recipes")
    if not paths:
        raise ValueError("catalog has no recipes")
    chosen = {}
    seen = set()
    for path in sorted(paths, key=lambda item: item.name.casefold()):
        if path.name.casefold() in seen:
            raise ValueError("conflicting recipe filenames")
        seen.add(path.name.casefold())
        definition, digest = read_definition(path)
        name = definition["id"]
        if name in chosen:
            raise ValueError("conflicting recipe id: " + name)
        chosen[name] = (definition, digest)
    return chosen


def preview(recipe, digest, root):
    base = real_path(root, directory=True)
    snapshots = {}
    for key, value in recipe["inputs"].items():
        if key == "revision":
            continue
        path = real_path(base.joinpath(*pathsafe(value)))
        with path.open("rb") as stream:
            first = os.fstat(stream.fileno())
            if not stat.S_ISREG(first.st_mode) or first.st_nlink != 1 or first.st_size > 8 * 1024 * 1024:
                raise ValueError("evidence file must be unlinked and at most 8 MiB")
            raw = stream.read(first.st_size + 1)
            after = os.fstat(stream.fileno())
        if len(raw) != first.st_size or first.st_mtime_ns != after.st_mtime_ns:
            raise ValueError("evidence changed while reading")
        snapshots[key] = raw
    script_name = {"junit-evidence": "check-junit-evidence.py",
                   "gate-failure-brief": "failure-brief.py"}[recipe["adapter"]]
    script = real_path(Path(__file__).with_name(script_name))
    info = {"schema": 1, "status": "planned", "executed": False,
            "recipe": recipe["id"], "definition_sha256": digest,
            "adapter": recipe["adapter"], "inputs": recipe["inputs"],
            "inputs_sha256": {key: hashlib.sha256(value).hexdigest() for key, value in snapshots.items()},
            "adapter_sha256": digest_file(script)}
    info["plan_sha256"] = hashlib.sha256(json.dumps({**info, "root": str(base)},
                                                   sort_keys=True).encode("utf-8")).hexdigest()
    return info, script, snapshots


def run_recipe(info, script, snapshots):
    with tempfile.TemporaryDirectory(prefix="toolbox-recipe-") as raw:
        root = Path(raw).resolve()
        for key, data in snapshots.items():
            (root / key).write_bytes(data)
        original = info["inputs"]
        if info["adapter"] == "junit-evidence":
            inputs = [root / "report", root / "required"]
        else:
            inputs = ["--run", root / "run", "--log", root / "log", "--revision",
                      original["revision"], "--format", "json"]
        command = [str(Path(sys.executable).resolve()), "-I", "-B", str(script), *map(str, inputs)]
        with audited_external(command, cwd=root) as event:
            try:
                result = subprocess.run(command, cwd=root, env=clean_environment(),
                                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, check=False, timeout=20)
            except subprocess.TimeoutExpired:
                event.update(status="timed_out", exit_code=124)
                return 1, {**info, "executed": True, "status": "timeout"}
            event.update(status="finished", exit_code=result.returncode)
        status = ("evidence-matched" if info["adapter"] == "junit-evidence" else "brief-check-completed"
                  ) if result.returncode == 0 else "check-did-not-pass"
        return (0 if result.returncode == 0 else 1), {
            **info, "executed": True, "status": status, "exit_code": result.returncode}


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--catalog", required=True, type=Path)
    actions = p.add_subparsers(dest="action", required=True)
    actions.add_parser("list", allow_abbrev=False)
    actions.add_parser("validate", allow_abbrev=False)
    plan = actions.add_parser("preview", allow_abbrev=False)
    plan.add_argument("recipe")
    plan.add_argument("--evidence-root", type=Path, required=True)
    run = actions.add_parser("run", allow_abbrev=False)
    run.add_argument("recipe")
    run.add_argument("--evidence-root", type=Path, required=True)
    run.add_argument("--approve-sha256", required=True)
    args = p.parse_args()
    try:
        items = catalog(args.catalog)
        code = 0
        if args.action in {"preview", "run"}:
            if args.recipe not in items:
                raise ValueError("recipe is not in the catalog")
            result, script, snapshots = preview(*items[args.recipe], args.evidence_root)
            if args.action == "run":
                if args.approve_sha256 != result["plan_sha256"]:
                    raise ValueError("approved recipe does not match; nothing ran")
                code, result = run_recipe(result, script, snapshots)
        else:
            result = {"schema": 1, "status": "valid", "executed": False,
                      "recipes": [{"id": name, "adapter": obj["adapter"], "definition_sha256": digest}
                                  for name, (obj, digest) in sorted(items.items())]}
    except (ValueError, OSError, RecursionError) as exc:
        reason = str(exc) if not isinstance(exc, OSError) else "required local file or directory is unavailable"
        result = {"schema": 1, "status": "refused", "executed": False, "reason": reason[:160]}
        code = 2
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
