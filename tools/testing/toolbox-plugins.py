"""List, validate, and preview local, data-only Toolbox recipes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat

from toolbox_run_control import real_path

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
    for key, value in recipe["inputs"].items():
        if key == "revision":
            continue
        path = real_path(base.joinpath(*pathsafe(value)))
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 8 * 1024 * 1024:
            raise ValueError("evidence file must be unlinked and at most 8 MiB")
    return {"schema": 1, "status": "planned", "executed": False,
            "recipe": recipe["id"], "definition_sha256": digest,
            "adapter": recipe["adapter"], "inputs": recipe["inputs"]}


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--catalog", required=True, type=Path)
    actions = p.add_subparsers(dest="action", required=True)
    actions.add_parser("list", allow_abbrev=False)
    actions.add_parser("validate", allow_abbrev=False)
    plan = actions.add_parser("preview", allow_abbrev=False)
    plan.add_argument("recipe")
    plan.add_argument("--evidence-root", type=Path, required=True)
    args = p.parse_args()
    try:
        items = catalog(args.catalog)
        if args.action == "preview":
            if args.recipe not in items:
                raise ValueError("recipe is not in the catalog")
            result = preview(*items[args.recipe], args.evidence_root)
        else:
            result = {"schema": 1, "status": "valid", "executed": False,
                      "recipes": [{"id": name, "adapter": obj["adapter"], "definition_sha256": digest}
                                  for name, (obj, digest) in sorted(items.items())]}
        code = 0
    except (ValueError, OSError, RecursionError) as exc:
        reason = str(exc) if not isinstance(exc, OSError) else "required local file or directory is unavailable"
        result = {"schema": 1, "status": "refused", "executed": False, "reason": reason[:160]}
        code = 2
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
