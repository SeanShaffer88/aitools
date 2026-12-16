"""Check an exact Project Desk receipt, its staged artifacts, and cited evidence bytes."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat

SPEC = importlib.util.spec_from_file_location(
    "_receipt", Path(__file__).with_name("toolbox-worker-receipt.py"))
RECEIPT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RECEIPT)
PAT_COMMIT = re.compile(r"[0-9a-f]{40}\Z")
PAT_CHECK = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
PAT_REF = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}\Z")
GIB = 1 << 30
MAX_JSON = 1 << 20
MAX_ITEMS = 128


class Mismatch(ValueError):
    pass


def guard(ok, reason):
    if not ok:
        raise Mismatch(reason)


def local(path, folder=False):
    path = path.absolute()
    guard(".." not in path.parts and not (os.name == "nt" and
          (path.drive.startswith("\\\\") or ":" in str(path)[2:])), "invalid_local_path")
    for parent in reversed(path.parents):
        RECEIPT.directory(parent)
    if folder:
        RECEIPT.directory(path)
    else:
        RECEIPT.regular(path)
    return path


def digest(path, limit, retain=False):
    before = RECEIPT.regular(path)
    guard(before.st_nlink == 1 and before.st_size <= limit, "file_size_or_type")
    h = hashlib.sha256()
    size = 0
    chunks = []
    with path.open("rb") as stream:
        guard(RECEIPT.os_identity(os.fstat(stream.fileno())) == RECEIPT.os_identity(before),
              "file_changed")
        while data := stream.read(1 << 20):
            size += len(data)
            guard(size <= limit and size <= before.st_size, "file_changed")
            h.update(data)
            if retain:
                chunks.append(data)
        guard(size == before.st_size and
              RECEIPT.os_identity(os.fstat(stream.fileno())) == RECEIPT.os_identity(before),
              "file_changed")
    return h.hexdigest(), size, b"".join(chunks)


def parse(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=RECEIPT.duplicate_keys,
                      parse_constant=RECEIPT.bad_constant)


def artifact_name(value):
    return (type(value) is str and len(value) <= 480
            and all(RECEIPT.flat(part) for part in value.split("/")))


def valid_hash(value):
    return RECEIPT.match(RECEIPT.DIGEST, value)


def build_report(policy_path, report_path, staged_root, evidence_root):
    policy = parse(digest(local(policy_path), MAX_JSON, True)[2])
    guard(type(policy) is dict and set(policy) == {"schema", "candidate_sha", "report_sha256",
          "required_checks", "evidence"} and type(policy["schema"]) is int and policy["schema"] == 1
          and RECEIPT.match(PAT_COMMIT, policy["candidate_sha"])
          and valid_hash(policy["report_sha256"]), "invalid_policy")
    wanted = policy["required_checks"]
    refs = policy["evidence"]
    guard(type(wanted) is list and 0 < len(wanted) <= MAX_ITEMS
          and all(RECEIPT.match(PAT_CHECK, key) for key in wanted)
          and len(set(wanted)) == len(wanted), "invalid_required_checks")
    guard(type(refs) is dict and 0 < len(refs) <= MAX_ITEMS, "invalid_evidence_index")
    for ref, row in refs.items():
        guard(RECEIPT.match(PAT_REF, ref) and type(row) is dict and
              set(row) == {"file", "sha256"} and RECEIPT.flat(row["file"])
              and valid_hash(row["sha256"]), "invalid_evidence_index")
    guard(len({row["file"].casefold() for row in refs.values()}) == len(refs),
          "duplicate_evidence_file")
    report_hash, _, raw = digest(local(report_path), MAX_JSON, True)
    guard(report_hash == policy["report_sha256"], "report_hash_mismatch")
    report = parse(raw)
    guard(type(report) is dict and type(report.get("schema_version")) is int
          and report["schema_version"] == 1
          and report.get("candidate_sha") == report.get("expected_sha") == policy["candidate_sha"]
          and report.get("commit_matches") is True and report.get("artifact_hashes_match") is True
          and report.get("release_readiness_determined") is False, "wrong_revision_or_artifacts")
    artifacts, checks = report.get("artifacts"), report.get("checks")
    guard(type(artifacts) is list and 0 < len(artifacts) <= MAX_ITEMS
          and type(checks) is list and 0 < len(checks) <= MAX_ITEMS, "invalid_report_counts")
    staged_root, evidence_root = local(staged_root, True), local(evidence_root, True)
    hashes = {}
    remaining = 4 * GIB
    for item in artifacts:
        guard(type(item) is dict and artifact_name(item.get("path"))
              and valid_hash(item.get("sha256")) and item.get("status") == "match"
              and item.get("actual_sha256") == item["sha256"], "invalid_artifact_row")
        name = item["path"]
        guard(name.casefold() not in hashes, "duplicate_artifact")
        sha, size, _ = digest(local(staged_root.joinpath(*name.split("/"))), min(2 * GIB, remaining))
        guard(sha == item["sha256"] and type(item.get("size_bytes")) is int
              and item["size_bytes"] == size, "artifact_bytes_changed")
        hashes[name.casefold()] = sha
        remaining -= size
    by_id = {}
    for row in checks:
        guard(type(row) is dict and RECEIPT.match(PAT_CHECK, row.get("id"))
              and row["id"] not in by_id, "invalid_or_duplicate_check")
        by_id[row["id"]] = row
    guard(set(wanted) == set(by_id), "checklist_mismatch")
    used = set()
    for key in wanted:
        row = by_id.get(key, {})
        observation = row.get("observation")
        name = row.get("artifact")
        guard(row.get("status") == "passed" and type(observation) is dict
              and observation.get("result") == "pass" and artifact_name(name)
              and name.casefold() in hashes and hashes[name.casefold()] == row.get("artifact_sha256")
              == observation.get("artifact_sha256") and valid_hash(row.get("context_sha256"))
              and row["context_sha256"] == observation.get("context_sha256"),
              "required_check_missing_failed_or_stale")
        ref = observation.get("evidence_ref")
        guard(RECEIPT.match(PAT_REF, ref) and ref in refs, "required_evidence_missing")
        if ref not in used:
            item = refs[ref]
            sha, size, _ = digest(local(evidence_root / item["file"]), min(64 << 20, remaining))
            guard(sha == item["sha256"], "evidence_bytes_changed")
            remaining -= size
            used.add(ref)
    guard(used == set(refs), "unused_evidence_reference")
    return {"schema": 1, "status": "matching_records", "artifacts": len(artifacts),
            "required_checks": len(wanted), "evidence_files": len(used),
            "release_readiness_determined": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("policy", "report", "staged-root", "evidence-root"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(build_report(args.policy, args.report, args.staged_root, args.evidence_root),
                         sort_keys=True))
        return 0
    except Mismatch as exc:
        print(json.dumps({"schema": 1, "status": "missing_mismatched_or_invalid",
                          "reason": str(exc), "release_readiness_determined": False}))
        return 1
    except (OSError, ValueError, RecursionError, OverflowError):
        print('{"schema":1,"status":"missing_mismatched_or_invalid",'
              '"release_readiness_determined":false}')
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
