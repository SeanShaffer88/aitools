"""Bounded evidence intake for Windows 11 x64 qualification. Never runs artifacts."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_JSON = 256 * 1024
MAX_FILES = 16
MAX_BYTES = 4 * 1024**3
MAX_RECEIPT_BYTES = 64 * 1024**2
MAX_RECEIPT_TOTAL = 256 * 1024**2
HEX64 = re.compile(r"[a-f0-9]{64}\Z")
HEX40 = re.compile(r"[a-f0-9]{40}\Z")
IDENT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}\Z")
FILE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}\Z")
KINDS = {"native", "manual", "synthetic", "automated", "groundcontrol"}
OBSERVATIONS = {"pass", "fail", "skipped", "not-run"}
# Fixed dimensions. A project must define the exact input/actions/assertions
# independently and hash that definition; these IDs are not test scripts.
DIMENSIONS = {
    "clean-install", "upgrade", "uninstall", "tray", "hotkey-native-message",
    "hotkey-physical", "dpi", "accessibility", "uac", "portable", "crash-recovery",
    "console-visibility", "first-render",
}
RESERVED = {"CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5",
            "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2", "LPT3", "LPT4",
            "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"}


def require(ok: bool, why: str) -> None:
    if not ok:
        raise ValueError(why)


def bounded_json(path: Path, raw: bytes | None = None) -> dict:
    require(path.is_file(), "JSON must be a file")
    require(path.stat().st_size <= MAX_JSON, "JSON too large")
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "Duplicate JSON key")
            result[key] = value
        return result
    raw = path.read_bytes() if raw is None else raw
    require(len(raw) <= MAX_JSON, "JSON too large")
    result = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=pairs,
                        parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Invalid JSON number")))
    require(type(result) is dict, "Object required")
    return result


def exact_keys(obj, keys):
    require(type(obj) is dict and set(obj) == set(keys), "Unexpected/missing fields")


def digest(value, regex=HEX64):
    require(type(value) is str and regex.fullmatch(value) is not None, "Invalid digest")
    return value


def identifier(value):
    require(type(value) is str and IDENT.fullmatch(value) is not None, "Invalid identifier")
    return value


def filename(value):
    require(type(value) is str and FILE.fullmatch(value) is not None, "Flat safe filename required")
    require(not value.endswith(".") and value.split(".")[0].upper() not in RESERVED,
            "Unsafe Windows filename")
    return value


def ordinary(path: Path, directory: bool):
    """Check every component, not just the final file, before a read."""
    require(path.is_absolute() and not str(path).startswith(("\\\\", "//")), "Local absolute path required")
    require(not any(part in (".", "..") for part in path.parts), "Traversal prohibited")
    # On Windows a local drive must be fixed or optical; reject mapped/remote drives.
    if os.name == "nt":
        import ctypes
        require(ctypes.windll.kernel32.GetDriveTypeW(path.anchor) in (3, 5),
                "Fixed or optical drive required")
    for component in (*reversed(path.parents), path):
        s = component.lstat()
        require(not stat.S_ISLNK(s.st_mode) and
                not (getattr(s, "st_file_attributes", 0) & 0x400), "Linked/reparse path forbidden")
    require(path.is_dir() if directory else path.is_file(), "Unexpected file type")
    return path


def exact_file(root: Path, item: dict) -> dict:
    exact_keys(item, ("name", "size", "sha256"))
    name = filename(item["name"])
    size = item["size"]
    require(type(size) is int and 0 < size <= MAX_BYTES, "Invalid file size")
    expected = digest(item["sha256"])
    target = ordinary(root / name, False)
    require(target.stat().st_size == size, "File size mismatch: " + name)
    h = hashlib.sha256()
    count = 0
    with target.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            count += len(block)
            require(count <= size, "File grew during hashing")
            h.update(block)
    require(count == size and h.hexdigest() == expected, "File hash mismatch: " + name)
    return dict(item)


def verify_plan(root: Path, plan_name: str, expected_sha: str):
    ordinary(root, True)
    plan_path = ordinary(root / filename(plan_name), False)
    digest(expected_sha)
    require(plan_path.stat().st_size <= MAX_JSON, "Plan too large")
    raw = plan_path.read_bytes()
    require(len(raw) <= MAX_JSON and hashlib.sha256(raw).hexdigest() == expected_sha,
            "Plan differs from independently reviewed hash")
    plan = bounded_json(plan_path, raw)
    exact_keys(plan, ("schema", "candidate", "artifacts", "checks", "environment"))
    require(type(plan["schema"]) is int and plan["schema"] == 1, "Unsupported plan schema")
    candidate = plan["candidate"]
    exact_keys(candidate, ("project", "commit", "tree"))
    identifier(candidate["project"])
    digest(candidate["commit"], HEX40)
    digest(candidate["tree"], HEX40)
    env = plan["environment"]
    exact_keys(env, ("id", "descriptor_sha256", "tool_pins_sha256"))
    identifier(env["id"])
    digest(env["descriptor_sha256"])
    digest(env["tool_pins_sha256"])
    artifacts = plan["artifacts"]
    require(type(artifacts) is list and 0 < len(artifacts) <= MAX_FILES, "Artifact count")
    names = []
    total = 0
    for item in artifacts:
        exact_keys(item, ("name", "size", "sha256"))
        require(type(item["size"]) is int and 0 < item["size"] <= MAX_BYTES, "Invalid file size")
        total += item["size"]
        require(total <= MAX_BYTES, "Artifact aggregate size limit")
        verified = exact_file(root, item)
        names.append(verified["name"].casefold())
    require(len(set(names)) == len(names) and plan_name.casefold() not in names,
            "Duplicate/conflicting artifact name")
    require(sum(x["size"] for x in artifacts) <= MAX_BYTES, "Artifact aggregate size limit")
    checks = plan["checks"]
    require(type(checks) is list and 0 < len(checks) <= len(DIMENSIONS)*4, "Check count")
    ids = set()
    for check in checks:
        exact_keys(check, ("id", "dimension", "definition_sha256", "kind", "artifact"))
        key = identifier(check["id"]).casefold()
        require(key not in ids, "Duplicate check ID")
        ids.add(key)
        require(type(check["dimension"]) is str and check["dimension"] in DIMENSIONS,
                "Unknown dimension")
        require(type(check["kind"]) is str and check["kind"] in KINDS, "Unknown evidence kind")
        if check["dimension"] == "hotkey-physical":
            require(check["kind"] == "manual", "Physical hotkey must be manual")
        if check["dimension"] == "hotkey-native-message":
            require(check["kind"] in ("native", "synthetic"), "Native message classification")
        if check["dimension"] == "uac":
            require(check["kind"] == "manual", "UAC secure desktop requires manual observation")
        require(filename(check["artifact"]).casefold() in names, "Unknown check artifact")
        digest(check["definition_sha256"])
    return plan


def review_receipt_shape(root: Path, receipt: dict, row: dict) -> None:
    """Known C receipts are not opaque, even under a different extension.

    Strictly parse JSON-named or JSON-looking evidence. Other text logs remain
    opaque declarations requiring independent method/scope review.
    """
    path = ordinary(root / receipt["name"], False)
    with path.open("rb") as stream:
        prefix = stream.read(MAX_JSON + 1)
    # Inspect UTF-8 BOM and alternative BOMs so a renamed JSON envelope cannot
    # avoid parsing merely because its bytes start with a BOM.
    sample = prefix
    if sample.startswith(b"\xef\xbb\xbf"):
        sample = sample[3:]
    for bom, encoding in ((b"\xff\xfe\x00\x00","utf-32-le"),
                          (b"\x00\x00\xfe\xff","utf-32-be"),
                          (b"\xff\xfe","utf-16-le"),
                          (b"\xfe\xff","utf-16-be")):
        if sample.startswith(bom):
            sample = sample[len(bom):].decode(encoding, errors="replace").encode("utf-8")
            break
    stripped = sample.lstrip(b" \t\r\n")
    require(bool(stripped) or len(prefix) <= MAX_JSON,
            "Receipt exceeds bounded leading whitespace")
    is_json = path.suffix.casefold() == ".json" or stripped.startswith((b"{", b"["))
    if not is_json:
        return
    # Refuse malformed JSON, duplicate keys, truncation, invalid encoding and
    # oversized JSON before treating its fields as evidence. Valid BOM UTF-8
    # is decoded by bounded_json; other encodings are deliberately unsupported.
    require(len(prefix) == receipt["size"] and len(prefix) <= MAX_JSON
            and hashlib.sha256(prefix).hexdigest() == receipt["sha256"],
            "JSON receipt size/hash changed or exceeds bound")
    try:
        known = bounded_json(path, prefix)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise ValueError("Malformed or unsupported JSON receipt") from error
    if (known.get("tool") == "fixed-native-smoke" or
            {"fixture_sha256", "classification", "observations", "unverified"} <= set(known)):
        exact_keys(known, ("schema", "fixture_sha256", "run_id", "platform", "tool",
                           "classification", "observations", "unverified"))
        require(type(known["schema"]) is int and known["schema"] == 1
                and known["tool"] == "fixed-native-smoke"
                and known["platform"] == "windows-11-x64"
                and known["classification"] == "synthetic", "Invalid fixed smoke schema")
        digest(known["fixture_sha256"])
        require(type(known["run_id"]) is str and
                re.fullmatch(r"[0-9a-f]{32}", known["run_id"]) is not None,
                "Invalid fixed smoke run ID")
        require(row["kind"] == "synthetic", "Fixed smoke is synthetic only")
        observations = known["observations"]
        require(type(observations) is list and 1 <= len(observations) <= 5,
                "Invalid fixed smoke observations")
        ids = set()
        for observed in observations:
            exact_keys(observed, ("id", "kind", "observation", "detail"))
            check_id = identifier(observed["id"])
            require(check_id not in ids and observed["kind"] == "synthetic"
                    and observed["observation"] in ("pass", "fail")
                    and type(observed["detail"]) is str and bool(observed["detail"]),
                    "Invalid fixed smoke observation")
            ids.add(check_id)
        unverified = known["unverified"]
        require(type(unverified) is list and bool(unverified)
                and all(type(x) is str and bool(x) for x in unverified),
                "Invalid fixed smoke limits")
        if row["observation"] == "pass":
            require(all(x["observation"] == "pass" for x in observations),
                    "Failed fixed smoke cannot support combined pass")
    elif known.get("tool") in ("installer-portable-lifecycle", "installer-portable-lifecycle-review"):
        raise ValueError("Lifecycle receipt requires the dedicated scoped lifecycle intake")
    elif (known.get("interpretation") ==
          "byte-verified declared observations; independent review required; no release verdict"
          or {"plan_sha256", "candidate", "environment", "observations", "interpretation"} <= set(known)):
        raise ValueError("Normalized declaration is not raw evidence")


def verify_observations(root: Path, plan: dict, observations_name: str, plan_sha: str,
                        plan_name: str = "plan.json"):
    name = filename(observations_name)
    require(name.casefold() != plan_name.casefold() and
            name.casefold() not in {x["name"].casefold() for x in plan["artifacts"]},
            "Observation index cannot replace artifact")
    observations = bounded_json(ordinary(root / name, False))
    exact_keys(observations, ("schema", "plan_sha256", "observations"))
    require(type(observations["schema"]) is int and observations["schema"] == 1
            and observations["plan_sha256"] == plan_sha, "Wrong observation plan")
    rows = observations["observations"]
    require(type(rows) is list and len(rows) <= len(plan["checks"]), "Observation count")
    checks = {x["id"]: x for x in plan["checks"]}
    processed = set()
    output = []
    raw_names = set()
    raw_hashes = set()
    receipt_total = 0
    art = {x["name"].casefold(): x for x in plan["artifacts"]}
    for row in rows:
        exact_keys(row, ("id", "kind", "observation", "raw_receipt"))
        key = identifier(row["id"])
        require(key in checks and key not in processed, "Unknown/duplicate observation")
        processed.add(key)
        check = checks[key]
        require(row["kind"] == check["kind"], "Evidence kind cannot be substituted")
        verdict = row["observation"]
        require(type(verdict) is str and verdict in OBSERVATIONS, "Unknown observation")
        receipt = row["raw_receipt"]
        if verdict in ("pass", "fail"):
            exact_keys(receipt, ("name", "size", "sha256"))
            require(type(receipt["size"]) is int and 0 < receipt["size"] <= MAX_RECEIPT_BYTES, "Raw receipt size limit")
            receipt_total += receipt["size"]
            require(receipt_total <= MAX_RECEIPT_TOTAL, "Raw receipt aggregate size limit")
            exact_file(root, receipt)
            raw_name = receipt["name"].casefold()
            require(raw_name not in art and raw_name != name.casefold()
                    and raw_name != plan_name.casefold()
                    and raw_name not in raw_names, "Raw receipt cannot be reused/replaced")
            require(receipt["sha256"] not in raw_hashes, "Raw receipt digest cannot be reused across checks")
            raw_names.add(raw_name)
            raw_hashes.add(receipt["sha256"])
            review_receipt_shape(root, receipt, row)
        else:
            require(receipt is None, "Skipped/not-run has no raw receipt")
        output.append({
            "id": key, "dimension": check["dimension"], "kind": check["kind"],
            "definition_sha256": check["definition_sha256"],
            "artifact_sha256": art[check["artifact"].casefold()]["sha256"],
            "observation": verdict, "raw_receipt": receipt,
        })
    # Never silently omit a required check.
    for key, check in checks.items():
        if key not in processed:
            output.append({
                "id": key, "dimension": check["dimension"], "kind": check["kind"],
                "definition_sha256": check["definition_sha256"],
                "artifact_sha256": art[check["artifact"].casefold()]["sha256"],
                "observation": "not-run", "raw_receipt": None,
            })
    return {"schema": 1, "plan_sha256": plan_sha, "candidate": plan["candidate"],
            "environment": plan["environment"], "observations": output,
            "interpretation": "byte-verified declared observations; independent review required; no release verdict"}


def main():
    # Opt-in lifecycle mode preserves legacy plan/observation output and exits.
    if any(arg == "--json" or arg.startswith("--lifecycle-") for arg in sys.argv[1:]):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import lifecycle
        return lifecycle.run(sys.argv[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Local fixed/optical evidence directory")
    parser.add_argument("--plan", default="plan.json")
    parser.add_argument("--plan-sha256", required=True, help="Independent reviewed digest")
    parser.add_argument("--observations", help="Optional observation index filename")
    args = parser.parse_args()
    try:
        plan = verify_plan(args.root, args.plan, args.plan_sha256)
        value = (verify_observations(args.root, plan, args.observations, args.plan_sha256, args.plan)
                 if args.observations else {"schema": 1, "plan_sha256": args.plan_sha256,
                    "candidate": plan["candidate"], "artifact_count": len(plan["artifacts"]),
                    "check_count": len(plan["checks"]), "interpretation": "exact bytes only; no execution"})
        print(json.dumps(value, sort_keys=True, indent=2))
        return 0
    except (OSError, ValueError, TypeError) as e:
        print(f"Rejected: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
