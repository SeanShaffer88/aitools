"""Plan a release graph without executing any stage or writing any file."""

import argparse
import hashlib
import heapq
import json
from pathlib import Path
import re
import stat
import sys

KINDS = {"build", "test", "package", "verify", "manual", "sign", "publish"}
REUSE = {"build", "test", "package"}
LIMIT = 512 * 1024
FILE_LIMIT = 64 * 1024 * 1024
TOTAL_LIMIT = 256 * 1024 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "duplicate JSON key")
        out[key] = value
    return out


def invalid_constant(_value):
    raise ValueError("invalid JSON constant")


def regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not is_reparse(info), "expected a regular file")
    return info


def is_reparse(info):
    return bool(getattr(info, "st_file_attributes", 0)
                & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def read_json(path):
    require(regular(path).st_size <= LIMIT, "JSON input is too large")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    require(len(raw) <= LIMIT, "JSON input is too large")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                      parse_constant=invalid_constant)
    require(isinstance(data, dict) and type(data.get("schema")) is int
            and data["schema"] == 1, "expected schema 1")
    return data, hashlib.sha256(raw).hexdigest()


def keys(data, required, optional=()):
    return isinstance(data, dict) and set(required) <= data.keys() <= set(required) | set(optional)


def digest(value):
    return isinstance(value, str) and HEX.fullmatch(value) is not None


def artifact_path(value):
    if not isinstance(value, str) or not value or len(value) > 240:
        return False
    return ("\\" not in value and ":" not in value and not any(ord(c) < 32 for c in value)
            and all(x and x not in {".", ".."} and not x.endswith((" ", "."))
                    for x in value.split("/")))


def check_fingerprint(fp):
    require(keys(fp, ("source_sha256", "tool", "version", "tool_sha256", "inputs", "outputs")),
            "invalid stage fingerprint")
    require(digest(fp["source_sha256"]) and digest(fp["tool_sha256"]), "invalid stage fingerprint digest")
    require(all(isinstance(fp[k], str) and 1 <= len(fp[k]) <= 160 and fp[k].strip()
                for k in ("tool", "version")), "invalid tool identity")
    names = set()
    for key in ("inputs", "outputs"):
        group = fp[key]
        require(isinstance(group, dict) and len(group) <= 32, "invalid stage artifact map")
        for path, value in group.items():
            require(artifact_path(path) and digest(value), "invalid stage artifact")
            folded = path.casefold()
            require(folded not in names, "ambiguous or in-place stage artifact")
            names.add(folded)
    require(bool(fp["inputs"]) and bool(fp["outputs"]), "fingerprint needs inputs and outputs")


def graph(doc):
    require(keys(doc, ("schema", "stages")), "unknown graph field")
    rows = doc["stages"]
    require(isinstance(rows, list) and 1 <= len(rows) <= 256, "invalid stage list")
    stages, names, outputs = {}, set(), set()
    for row in rows:
        require(keys(row, ("id", "kind", "deps", "duration_sec"),
                     ("cacheable", "deterministic", "fingerprint")), "invalid stage fields")
        name, kind, deps, secs = (row[k] for k in ("id", "kind", "deps", "duration_sec"))
        require(isinstance(name, str) and ID.fullmatch(name) and name.casefold() not in names,
                "invalid or ambiguous stage identifier")
        require(isinstance(kind, str) and kind in KINDS, "unknown stage kind")
        require(isinstance(deps, list) and all(isinstance(d, str) and ID.fullmatch(d) for d in deps)
                and len(set(deps)) == len(deps), "invalid or ambiguous dependency")
        require(type(secs) is int and 0 <= secs <= 604800, "invalid stage duration")
        require(all(type(row.get(k, False)) is bool for k in ("cacheable", "deterministic")),
                "invalid cache flags")
        if "fingerprint" in row:
            check_fingerprint(row["fingerprint"])
            for path in row["fingerprint"]["outputs"]:
                folded = path.casefold()
                require(folded not in outputs, "more than one stage owns an output")
                outputs.add(folded)
        names.add(name.casefold())
        stages[name] = row
    indegree = {name: len(row["deps"]) for name, row in stages.items()}
    after = {name: [] for name in stages}
    for name, row in stages.items():
        for dep in row["deps"]:
            require(dep in stages, "unknown dependency")
            after[dep].append(name)
    ready = [name for name, count in indegree.items() if count == 0]
    heapq.heapify(ready)
    ordered = []
    while ready:
        name = heapq.heappop(ready)
        ordered.append(name)
        for child in after[name]:
            indegree[child] -= 1
            if not indegree[child]:
                heapq.heappush(ready, child)
    require(len(ordered) == len(stages), "dependency cycle")
    return stages, ordered


def receipt(doc, graph_digest, stages):
    require(keys(doc, ("schema", "graph_sha256", "stages"))
            and digest(doc["graph_sha256"]) and isinstance(doc["stages"], dict)
            and len(doc["stages"]) <= 256, "invalid receipt")
    for name, row in doc["stages"].items():
        require(isinstance(name, str) and ID.fullmatch(name)
                and keys(row, ("status", "fingerprint"))
                and row["status"] in ("passed", "failed", "skipped", "not_run"), "invalid receipt stage")
        check_fingerprint(row["fingerprint"])
    if doc["graph_sha256"] != graph_digest:
        return {}, "receipt_graph_mismatch"
    require(set(doc["stages"]) <= set(stages), "unknown receipt stage")
    return doc["stages"], "receipt_missing"


class Artifacts:
    def __init__(self, root):
        self.root = root
        self.read = 0
        self.memo = {}

    def matches(self, files):
        return all(self.hash(rel) == expected for rel, expected in sorted(files.items()))

    def hash(self, rel):
        if rel in self.memo:
            return self.memo[rel]
        value = None
        try:
            path = self.root
            for part in rel.split("/"):
                path = path / part
                info = path.lstat()
                require(not stat.S_ISLNK(info.st_mode) and not is_reparse(info), "unsafe artifact path")
            info = regular(path)
            require(path.resolve(strict=True).is_relative_to(self.root), "artifact leaves root")
            require(info.st_size <= FILE_LIMIT and self.read + info.st_size <= TOTAL_LIMIT,
                    "artifact read limit")
            with path.open("rb") as stream:
                h = hashlib.sha256()
                remaining = info.st_size
                while remaining:
                    chunk = stream.read(min(remaining, 1024 * 1024))
                    require(bool(chunk), "artifact changed")
                    self.read += len(chunk)
                    remaining -= len(chunk)
                    h.update(chunk)
                require(not stream.read(1), "artifact changed")
                current = regular(path)
                require((current.st_dev, current.st_ino, current.st_mtime_ns, current.st_size)
                        == (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size), "artifact changed")
            value = h.hexdigest()
        except (OSError, ValueError):
            pass
        self.memo[rel] = value
        return value


def make_plan(stages, ordered, cached, missing_reason, artifacts):
    out, past, saved = [], {}, {}
    for name in ordered:
        stage = stages[name]
        prior = cached.get(name)
        fp = stage.get("fingerprint")
        if stage["kind"] not in REUSE:
            reason = "required_fresh_stage"
        elif not (stage.get("cacheable") is True and stage.get("deterministic") is True and fp):
            reason = "not_cache_eligible"
        elif any(not saved[dep] for dep in stage["deps"]):
            reason = "dependency_requires_run"
        elif prior is None:
            reason = missing_reason
        elif prior["status"] != "passed" or prior["fingerprint"] != fp:
            reason = "receipt_fingerprint_or_result_mismatch"
        elif not artifacts.matches(fp["inputs"]) or not artifacts.matches(fp["outputs"]):
            reason = "artifact_evidence_not_verified"
        else:
            reason = "matching_verified_artifacts"
        skip = saved[name] = reason == "matching_verified_artifacts"
        duration = 0 if skip else stage["duration_sec"]
        prior_secs, prior_path = (
            min((past[dep] for dep in stage["deps"]), key=lambda x: (-x[0], x[1]))
            if stage["deps"] else (0, ()))
        # Keep zero-cost dependencies in the returned path to preserve its edges.
        past[name] = prior_secs + duration, (*prior_path, name)
        out.append({"id": name, "kind": stage["kind"], "deps": stage["deps"],
                    "action": "reuse_candidate" if skip else "plan_run", "reason": reason,
                    "duration_sec": stage["duration_sec"], "effective_duration_sec": duration})
    seconds, path = min(past.values(), key=lambda x: (-x[0], -len(x[1]), x[1]))
    return {"schema": 1, "mode": "plan_only", "executed": False, "writes": False,
            "stages": out, "estimated_serial_duration_sec": sum(x["effective_duration_sec"] for x in out),
            "estimated_critical_path": {"duration_sec": seconds, "stages": path}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--artifact-root", type=Path)
    args = parser.parse_args(argv)
    try:
        require(bool(args.receipt) == bool(args.artifact_root), "receipt needs an explicit artifact root")
        raw, graph_digest = read_json(args.graph)
        staged, ordered = graph(raw)
        cached, missing_reason = {}, "receipt_missing"
        evidence = None
        if args.receipt:
            root = args.artifact_root
            info = root.lstat()
            require(stat.S_ISDIR(info.st_mode) and not is_reparse(info), "invalid artifact root")
            evidence = Artifacts(root.resolve(strict=True))
            history, _ = read_json(args.receipt)
            cached, missing_reason = receipt(history, graph_digest, staged)
        doc = make_plan(staged, ordered, cached, missing_reason, evidence)
        doc["graph_sha256"] = graph_digest
    except (OSError, ValueError, RecursionError) as exc:
        reason = str(exc) if type(exc) is ValueError else "could not read or parse an input"
        print(json.dumps({"schema": 1, "error": reason, "executed": False, "writes": False},
                         separators=(",", ":")))
        return 2
    print(json.dumps(doc, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
