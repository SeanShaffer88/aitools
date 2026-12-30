#!/usr/bin/env python3
"""OpsForge: deterministic offline diff, reproduction and regression-ledger utilities."""
from __future__ import annotations

import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import sys
import tempfile

# Resolve only reviewed sibling tooling; never load target repository modules.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "godot"))
try:
    from gamegate import (GateError, UnsafePath, MAX_TEXT, checked, fields,
                          integer, json_file, local_root, plain_relative, require, text_file)
    from softgate import directory_under, safe_path, safe_paths
except (ImportError, OSError, SyntaxError):
    if "--json" in sys.argv[1:]:
        print('{"counts":{"findings":1},"findings":[{"code":"TOOL_DEPENDENCY","path":".","line":null,"rule":null,"message":"Reviewed sibling tool unavailable."}],"ok":false}')
    else:
        print("opsforge: reviewed sibling tool unavailable.")
    raise SystemExit(2)

MAX_FILES = 256
MAX_HUNKS = 2048
MAX_LINES = 50000
MAX_FINDINGS = 1024
MAX_REFERENCES = 128
MAX_REFERENCE_BYTES = 8 * 1024 * 1024
MAX_RULES = 100
MAX_EVENTS = 256
MAX_EVALUATIONS = 4096
MAX_LEDGER = 500
MAX_STRING = 256
MAX_SEED = 2**31 - 1
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
FIELD = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
DIFF_HEADER = re.compile(r"^diff --git a/(\S+) b/(\S+)$")
HUNK_HEADER = re.compile(r"^@@ -(\d{1,10})(?:,(\d{1,10}))? \+(\d{1,10})(?:,(\d{1,10}))? @@(?: .*)?$")
INDEX = re.compile(r"^index [0-9a-f]{4,64}\.\.[0-9a-f]{4,64}(?: (100644|100755))?$")
MODE = re.compile(r"^(new file mode|deleted file mode) (100644|100755)$")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise GateError("INVOCATION", "Invalid arguments; see --help.")


class Report:
    def __init__(self):
        self.counts = {}
        self.findings = []
        self.error = False
        self.data = {}

    def add(self, code, path=".", message="", rule=None, line=None, error=False):
        if len(self.findings) >= MAX_FINDINGS:
            raise GateError("FINDING_LIMIT", "Finding limit exceeded.")
        self.findings.append({"code": code, "path": path, "line": line,
                              "rule": rule, "message": message})
        self.error |= error

    def fail(self, code, path=".", message="", line=None):
        if len(self.findings) >= MAX_FINDINGS:
            self.findings.pop()
        self.add(code, path, message, line=line, error=True)

    def finish(self):
        self.findings.sort(key=lambda x: (x["path"], x["line"] or 0, x["code"], x["rule"] or "", x["message"]))
        code = 2 if self.error else 1 if self.findings else 0
        self.counts["findings"] = len(self.findings)
        return {"ok": code == 0, "counts": self.counts, "findings": self.findings, **self.data}, code


def policy_at(args, keys):
    root = local_root(args.root)
    name = safe_path(args.policy, ".")
    data = json_file(root, name)
    require(fields(data, "schema " + keys) and type(data["schema"]) is int and data["schema"] == 1,
            name, "Unexpected policy schema or fields.")
    return root, name, data


def parse_diff(root, name):
    """Parse only canonical UTF-8 git unified diff with text hunks."""
    raw = text_file(root, name).replace("\r\n", "\n")
    if not raw:
        return []
    require(raw.endswith("\n"), name, "Canonical diff must end with a newline.")
    lines = raw.split("\n")
    if lines[-1] == "":
        lines.pop()
    require(len(lines) <= MAX_LINES, name, "Diff line limit exceeded.")
    pos, hunk_count = 0, 0
    seen, changes = set(), []

    def invalid():
        raise GateError("DIFF_FORMAT", "Malformed or unsupported canonical textual unified diff.", name, pos + 1)

    while pos < len(lines):
        header = DIFF_HEADER.fullmatch(lines[pos])
        if not header:
            invalid()
        old_header, new_header = header.groups()
        if old_header != new_header:
            invalid()  # Renames/copies must be represented with --no-renames.
        try:
            plain_relative(old_header)
        except UnsafePath:
            raise GateError("DIFF_PATH", "Diff contains an unsafe or nonportable path.", name, pos + 1) from None
        path = old_header
        if path.casefold() in seen or len(changes) >= MAX_FILES:
            raise GateError("DIFF_LIMIT", "Duplicate path or changed-file limit exceeded.", name, pos + 1)
        seen.add(path.casefold())
        pos += 1
        mode = None
        if pos < len(lines) and MODE.fullmatch(lines[pos]):
            mode = MODE.fullmatch(lines[pos]).group(1)
            pos += 1
        if pos < len(lines) and INDEX.fullmatch(lines[pos]):
            pos += 1
        if pos + 1 >= len(lines):
            invalid()
        old, new = lines[pos:pos + 2]
        status = ("added" if mode == "new file mode" else
                  "deleted" if mode == "deleted file mode" else "modified")
        expected_old = "--- /dev/null" if status == "added" else "--- a/" + path
        expected_new = "+++ /dev/null" if status == "deleted" else "+++ b/" + path
        if (old, new) != (expected_old, expected_new):
            invalid()
        pos += 2
        hunks = []
        previous_old_end = previous_new_end = -1
        added = deleted = 0
        while pos < len(lines) and not lines[pos].startswith("diff --git "):
            match = HUNK_HEADER.fullmatch(lines[pos])
            if not match:
                invalid()
            old_start, old_count, new_start, new_count = (
                int(match.group(1)), int(match.group(2) or "1"),
                int(match.group(3)), int(match.group(4) or "1"))
            if (old_count == 0 and new_count == 0 or
                    old_start == 0 and old_count != 0 or new_start == 0 and new_count != 0
                    or old_start < previous_old_end or new_start < previous_new_end
                    or status == "added" and (old_start != 0 or old_count != 0)
                    or status == "deleted" and (new_start != 0 or new_count != 0)):
                invalid()
            previous_old_end = old_start + old_count
            previous_new_end = new_start + new_count
            hunk_count += 1
            if hunk_count > MAX_HUNKS:
                raise GateError("DIFF_LIMIT", "Diff hunk limit exceeded.", name, pos + 1)
            hunk_line = pos + 1
            pos += 1
            old_seen = new_seen = 0
            plus, minus = [], 0
            marked = False
            after_content = False
            while old_seen < old_count or new_seen < new_count:
                if pos >= len(lines):
                    invalid()
                line = lines[pos]
                if line == r"\ No newline at end of file":
                    if not after_content or marked:
                        invalid()
                    marked = True
                    pos += 1
                    continue
                if not line or line[0] not in (" ", "+", "-"):
                    invalid()
                marked, after_content = False, True
                if line[0] in (" ", "-"):
                    old_seen += 1
                if line[0] in (" ", "+"):
                    new_seen += 1
                if old_seen > old_count or new_seen > new_count:
                    invalid()
                if line[0] == "+":
                    plus.append((new_start + new_seen - 1, line[1:]))
                elif line[0] == "-":
                    minus += 1
                pos += 1
            if pos < len(lines) and lines[pos] == r"\ No newline at end of file":
                if not after_content or marked:
                    invalid()
                pos += 1
            if not plus and not minus:
                invalid()
            hunks.append({"line": hunk_line, "added": plus, "deleted": minus})
            added += len(plus)
            deleted += minus
        if not hunks:
            invalid()
        changes.append({"path": path, "status": status, "hunks": hunks,
                        "added": added, "deleted": deleted})
    return sorted(changes, key=lambda row: row["path"])


def test_mapping(data, policy):
    require(isinstance(data, list) and len(data) <= MAX_FILES, policy, "Expected bounded test mappings.")
    mappings = {}
    for row in data:
        require(fields(row, "source tests"), policy, "Expected source/tests mapping.")
        path = safe_path(row["source"], policy)
        require(path.casefold() not in {x.casefold() for x in mappings}, policy, "Duplicate mapped source.")
        tests = safe_paths(row["tests"], policy, MAX_REFERENCES, False)
        require(path.casefold() not in {x.casefold() for x in tests}, policy, "A source cannot map to itself as a test.")
        mappings[path] = tests
    return mappings


def changed_counts(report, changes):
    report.counts.update(files=len(changes), hunks=sum(len(row["hunks"]) for row in changes),
                         added=sum(row["added"] for row in changes),
                         deleted=sum(row["deleted"] for row in changes))
    report.data["changes"] = [
        {"path": row["path"], "status": row["status"], "added": row["added"],
         "deleted": row["deleted"], "hunks": len(row["hunks"])} for row in changes
    ]


def check_live_path(root, path, report, code):
    try:
        checked(root, path)
        return True
    except FileNotFoundError:
        report.add(code, path, "Expected local file is absent.")
    except UnsafePath:
        report.add("UNSAFE_TARGET", path, "Target is not a plain local file.")
    return False


def resolve_diff(args, root, policy, data, report):
    name = safe_path(args.diff, policy)
    require(name.casefold() != policy.casefold(), policy, "Diff and policy must be separate files.")
    changes = parse_diff(root, name)
    changed_counts(report, changes)
    if not changes:
        return changes
    for row in changes:
        if row["status"] != "deleted":
            check_live_path(root, row["path"], report, "CHANGE_NOT_PRESENT")
    return changes


def impact(args, report):
    root, policy, data = policy_at(args, "test_map reference_files")
    mappings = test_mapping(data["test_map"], policy)
    references = safe_paths(data["reference_files"], policy, MAX_REFERENCES, False)
    changes = resolve_diff(args, root, policy, data, report)
    changed = {row["path"] for row in changes}
    all_tests = {test for tests in mappings.values() for test in tests}
    affected = set()
    for path in sorted(changed):
        if path in all_tests:
            affected.add(path)
        if path in mappings:
            affected.update(mappings[path])
        elif path not in all_tests:
            report.add("UNMAPPED_CHANGE", path, "No explicit test mapping or exemption for changed path.")
    if len(affected) > MAX_FINDINGS:
        raise GateError("REFERENCE_LIMIT", "Affected test limit exceeded.", policy)
    for path in sorted(affected):
        check_live_path(root, path, report, "MISSING_TEST")
    matches = []
    # Exact forward-slash path tokens, including res:// paths; no arbitrary
    # regex from input. Scan only explicit selected files, never the full repo.
    # Use one escaped pattern, matched longest-first to disambiguate prefixes.
    # Bound total reference text, not merely individual files.
    pattern = None
    if changed:
        alternatives = "|".join(re.escape(p) for p in sorted(changed, key=lambda x: (-len(x), x)))
        pattern = re.compile(r"(?<![\w./\\:-])(?:res://)?(" + alternatives + r")(?![\w./\\:-])")
    inspected_bytes = 0
    for reference in references:
        try:
            text = text_file(root, reference)
            inspected_bytes += len(text.encode("utf-8"))
            if inspected_bytes > MAX_REFERENCE_BYTES:
                raise GateError("REFERENCE_LIMIT", "Total reference text limit exceeded.", policy)
        except FileNotFoundError:
            report.add("MISSING_REFERENCE", reference, "Configured reference file is absent.")
            continue
        except UnsafePath:
            report.add("UNSAFE_TARGET", reference, "Reference is not a plain local file.")
            continue
        for path in sorted({match.group(1) for match in pattern.finditer(text)} if pattern else set()):
            if len(matches) >= MAX_FINDINGS:
                raise GateError("REFERENCE_LIMIT", "Reference match limit exceeded.", policy)
            matches.append({"path": reference, "references": path})
    report.counts.update(affected_tests=len(affected), reference_files=len(references), reverse_matches=len(matches))
    report.data["affected_tests"] = sorted(affected)
    report.data["references"] = sorted(matches, key=lambda x: (x["path"], x["references"]))


def diff_audit(args, report):
    root, policy, data = policy_at(args, "allowed_paths max_files max_hunk_lines max_added max_deleted forbidden test_map")
    allowed = data["allowed_paths"]
    require(isinstance(allowed, list) and 1 <= len(allowed) <= MAX_FILES, policy, "Expected allowed paths or directory prefixes.")
    scope = []
    for entry in allowed:
        require(isinstance(entry, str), policy, "Invalid allowed path.")
        prefix = entry.endswith("/")
        value = safe_path(entry[:-1] if prefix else entry, policy)
        scope.append(value + "/" if prefix else value)
    require(len({x.casefold() for x in scope}) == len(scope), policy, "Duplicate allowed scope.")
    for key, cap in (("max_files", MAX_FILES), ("max_hunk_lines", MAX_LINES), ("max_added", MAX_LINES), ("max_deleted", MAX_LINES)):
        require(integer(data[key], 0, cap), policy, "Invalid audit limit.")
    rules = data["forbidden"]
    require(isinstance(rules, list) and len(rules) <= MAX_RULES, policy, "Expected bounded forbidden rules.")
    seen = set()
    for rule in rules:
        require(fields(rule, "id literal") and isinstance(rule["id"], str) and ID.fullmatch(rule["id"])
                and rule["id"] not in seen and isinstance(rule["literal"], str)
                and 1 <= len(rule["literal"]) <= MAX_STRING
                and not any(c in rule["literal"] for c in ("\r", "\n", "\0")),
                policy, "Invalid or duplicate single-line literal rule.")
        seen.add(rule["id"])
    mappings = test_mapping(data["test_map"], policy)
    changes = resolve_diff(args, root, policy, data, report)
    by_path = {row["path"]: row for row in changes}
    all_tests = {test for tests in mappings.values() for test in tests}
    report.counts["rules"] = len(rules)
    for key, limit, code in (("files", "max_files", "FILE_LIMIT"),
                             ("added", "max_added", "ADDED_LIMIT"), ("deleted", "max_deleted", "DELETED_LIMIT")):
        if report.counts[key] > data[limit]:
            report.add(code, policy, "Configured diff ceiling exceeded.")
    for row in changes:
        path = row["path"]
        if not any(path.startswith(item) if item.endswith("/") else path == item for item in scope):
            report.add("SCOPE_CREEP", path, "Changed path is outside the declared scope.")
        for hunk in row["hunks"]:
            if len(hunk["added"]) + hunk["deleted"] > data["max_hunk_lines"]:
                report.add("OVERSIZED_HUNK", path, "Changed-line ceiling exceeded in a hunk.", line=hunk["line"])
            for rule in rules:
                for line, added in hunk["added"]:
                    if rule["literal"] in added:
                        report.add("FORBIDDEN_ADDITION", path, "Forbidden literal matched added content.",
                                   rule=rule["id"], line=line)
                        break
        if path not in mappings and path not in all_tests:
            report.add("UNMAPPED_CHANGE", path, "No explicit test mapping or exemption for changed path.")
        for test in mappings.get(path, []):
            if test not in by_path or by_path[test]["status"] == "deleted":
                report.add("MISSING_TEST_CHANGE", test, "Mapped test was not added or modified.")
            # resolve_diff checks existence of all non-deleted changed files.


def valid_scalar(value):
    return (value is None or type(value) is bool or integer(value, -MAX_SEED, MAX_SEED)
            or isinstance(value, str) and len(value) <= MAX_STRING)


def scalar_equal(left, right):
    return type(left) is type(right) and left == right


def event_predicate(events, predicate, fixture):
    require(isinstance(predicate, dict) and isinstance(predicate.get("kind"), str),
            fixture, "Invalid event predicate.")
    kind = predicate["kind"]
    if kind == "subsequence":
        require(fields(predicate, "kind field values") and isinstance(predicate["field"], str)
                and FIELD.fullmatch(predicate["field"]) and isinstance(predicate["values"], list)
                and 1 <= len(predicate["values"]) <= MAX_EVENTS
                and all(valid_scalar(x) for x in predicate["values"]), fixture, "Malformed subsequence predicate.")
        field, values = predicate["field"], predicate["values"]

        def reproduces(rows):
            index = 0
            for row in rows:
                if field in row and scalar_equal(row[field], values[index]):
                    index += 1
                    if index == len(values):
                        return True
            return False
        return reproduces
    if kind == "count_at_least":
        require(fields(predicate, "kind field value count") and isinstance(predicate["field"], str)
                and FIELD.fullmatch(predicate["field"]) and valid_scalar(predicate["value"])
                and integer(predicate["count"], 1, MAX_EVENTS), fixture, "Malformed count predicate.")
        field, value, count = predicate["field"], predicate["value"], predicate["count"]
        return lambda rows: sum(field in row and scalar_equal(row[field], value) for row in rows) >= count
    raise GateError("SCHEMA", "Unsupported built-in event predicate.", fixture)


class Evaluation:
    def __init__(self, predicate, path):
        self.predicate, self.path = predicate, path
        self.calls, self.accepted = 0, 0

    def check(self, candidate):
        if self.calls >= MAX_EVALUATIONS:
            raise GateError("EVALUATION_LIMIT", "Minimization evaluation budget exceeded.", self.path)
        self.calls += 1
        return self.predicate(candidate)


def ddmin(rows, evaluation):
    current = list(rows)
    divisions = 2
    while len(current) >= 2:
        width = (len(current) + divisions - 1) // divisions
        reduced = False
        for start in range(0, len(current), width):
            candidate = current[:start] + current[start + width:]
            if evaluation.check(candidate):
                current = candidate
                evaluation.accepted += 1
                divisions = max(2, divisions - 1)
                reduced = True
                break
        if not reduced:
            if divisions >= len(current):
                break
            divisions = min(len(current), divisions * 2)
    # Explicit 1-minimal proof, including a singleton and empty candidate.
    pos = 0
    while pos < len(current):
        candidate = current[:pos] + current[pos + 1:]
        if evaluation.check(candidate):
            current = candidate
            evaluation.accepted += 1
            pos = 0
        else:
            pos += 1
    return current


def minimize(args, report):
    root = local_root(args.root)
    path = safe_path(args.fixture, ".")
    value = json_file(root, path)
    require(isinstance(value, dict) and type(value.get("schema")) is int and value["schema"] == 1,
            path, "Invalid minimization fixture.")
    if fields(value, "schema events predicate"):
        rows = value["events"]
        require(isinstance(rows, list) and 1 <= len(rows) <= MAX_EVENTS and all(
            isinstance(row, dict) and 1 <= len(row) <= 16 and all(
                FIELD.fullmatch(k) and valid_scalar(v) for k, v in row.items()) for row in rows
        ), path, "Expected bounded flat event objects with scalar values.")
        evaluation = Evaluation(event_predicate(rows, value["predicate"], path), path)
        report.counts["original_items"] = len(rows)
        if not evaluation.check(rows):
            report.counts["evaluations"] = evaluation.calls
            report.add("NOT_REPRODUCING", path, "Original trace does not satisfy the built-in predicate.")
            return
        reduced = ddmin(rows, evaluation)
        if not evaluation.check(reduced):
            raise GateError("MINIMIZER_INVARIANT", "Reduced trace lost its predicate.", path)
        # Verify every retained single deletion once more, independently of the reducer.
        if any(evaluation.check(reduced[:i] + reduced[i+1:]) for i in range(len(reduced))):
            raise GateError("MINIMIZER_INVARIANT", "Trace is not single-deletion minimal.", path)
        report.counts.update(reduced_items=len(reduced), evaluations=evaluation.calls,
                             accepted_reductions=evaluation.accepted)
        report.data["repro"] = {"schema": 1, "events": reduced, "predicate": value["predicate"]}
        report.data["minimality"] = "single-event deletion"
    elif fields(value, "schema seed predicate"):
        seed, pred = value["seed"], value["predicate"]
        require(integer(seed, 0, MAX_SEED) and fields(pred, "kind threshold")
                and pred["kind"] == "seed_at_least" and integer(pred["threshold"], 0, MAX_SEED),
                path, "Malformed bounded seed predicate.")
        evaluation = Evaluation(lambda x: x >= pred["threshold"], path)
        if not evaluation.check(seed):
            report.counts["evaluations"] = evaluation.calls
            report.add("NOT_REPRODUCING", path, "Original seed does not satisfy the built-in predicate.")
            return
        low, high = 0, seed
        while low < high:
            mid = (low + high) // 2
            if evaluation.check(mid):
                high = mid
                evaluation.accepted += 1
            else:
                low = mid + 1
        if not evaluation.check(low) or low > 0 and evaluation.check(low - 1):
            raise GateError("MINIMIZER_INVARIANT", "Seed reduction did not prove its boundary.", path)
        report.counts.update(evaluations=evaluation.calls, accepted_reductions=evaluation.accepted,
                             original_seed=seed, reduced_seed=low)
        report.data["repro"] = {"schema": 1, "seed": low, "predicate": pred}
        report.data["minimality"] = "smallest nonnegative seed for monotone threshold"
    else:
        raise GateError("SCHEMA", "Expected an event trace or seed fixture.", path)


def entry_valid(row, path):
    require(fields(row, "id key date status labels")
            and isinstance(row["id"], str) and ID.fullmatch(row["id"])
            and isinstance(row["key"], str) and ID.fullmatch(row["key"])
            and isinstance(row["date"], str)
            and row["status"] in ("open", "fixed")
            and isinstance(row["labels"], list) and len(row["labels"]) <= 16
            and all(isinstance(x, str) and ID.fullmatch(x) for x in row["labels"])
            and len(set(row["labels"])) == len(row["labels"]),
            path, "Invalid ledger entry or metadata.")
    try:
        parsed = date.fromisoformat(row["date"])
    except ValueError:
        raise GateError("SCHEMA", "Invalid ledger date.", path) from None
    require(parsed.isoformat() == row["date"], path, "Ledger date must be YYYY-MM-DD.")
    return {**row, "labels": sorted(row["labels"])}


def load_ledger(root, name, create):
    try:
        _, previous = checked(root, name)
    except FileNotFoundError:
        if create:
            return {}, None
        raise GateError("LEDGER_MISSING", "Ledger does not exist.", name) from None
    data = json_file(root, name)
    require(fields(data, "schema entries") and type(data["schema"]) is int and data["schema"] == 1
            and isinstance(data["entries"], list) and len(data["entries"]) <= MAX_LEDGER,
            name, "Invalid ledger schema or entry count.")
    entries = {}
    for row in data["entries"]:
        item = entry_valid(row, name)
        require(item["id"] not in entries, name, "Duplicate ID in ledger.")
        entries[item["id"]] = item
    return entries, previous


def write_ledger(root, name, entries, previous):
    parts = plain_relative(name)
    parent = directory_under(root, "/".join(parts[:-1])) if len(parts) > 1 else root
    dest = parent / parts[-1]
    data = (json.dumps({"schema": 1, "entries": [entries[k] for k in sorted(entries)]},
                       ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode("utf-8")
    require(len(data) <= MAX_TEXT, name, "Ledger exceeds text limit.")
    fd, temp = tempfile.mkstemp(prefix=".opsforge-", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if len(parts) > 1:
            directory_under(root, "/".join(parts[:-1]))
        if previous is None:
            os.link(temp, dest)  # Atomic no-clobber creation.
        else:
            _, current = checked(root, name)
            if not os.path.samestat(previous, current) or (
                previous.st_size, previous.st_mtime_ns) != (current.st_size, current.st_mtime_ns):
                raise GateError("FILE_CHANGED", "Ledger changed before append.", name)
            os.replace(temp, dest)
    finally:
        if os.path.lexists(temp):
            os.unlink(temp)


def append_ledger(args, report):
    root = local_root(args.root)
    name, source = safe_path(args.ledger, "."), safe_path(args.entry, ".")
    lock_name = name + ".lock"
    require(name.endswith(".json") and source.casefold() not in (name.casefold(), lock_name.casefold()),
            ".", "Ledger must be a separate JSON path.")
    parts = plain_relative(lock_name)
    entry = entry_valid(json_file(root, source), source)
    parent = directory_under(root, "/".join(parts[:-1])) if len(parts) > 1 else root
    lock = parent / parts[-1]
    # Serialize cooperative appends with an exclusive sidecar. Never remove
    # a pre-existing lock, even if stale; the operator can inspect safely.
    try:
        fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except FileExistsError:
        raise GateError("LEDGER_BUSY", "Ledger append lock already exists; retry only after the writer is done.", name) from None
    identity = None
    try:
        identity = os.fstat(fd)
        entries, prior = load_ledger(root, name, True)
        report.counts.update(entries=len(entries), appended=0, unchanged=0)
        if entry["id"] in entries:
            if entry == entries[entry["id"]]:
                report.counts["unchanged"] = 1
            else:
                report.add("DUPLICATE_ID", name, "Entry ID already exists with different metadata.")
            return
        require(len(entries) < MAX_LEDGER, name, "Ledger entry count limit exceeded.")
        entries[entry["id"]] = entry
        write_ledger(root, name, entries, prior)
        report.counts.update(entries=len(entries), appended=1)
    finally:
        os.close(fd)
        # Remove only the file we actually created; a replaced lock is unsafe.
        try:
            current = lock.lstat()
            if identity is not None and os.path.samestat(identity, current):
                lock.unlink()
            else:
                raise GateError("FILE_CHANGED", "Ledger lock changed during append.", name)
        except FileNotFoundError:
            raise GateError("FILE_CHANGED", "Ledger lock disappeared during append.", name) from None


def query_ledger(args, report):
    root = local_root(args.root)
    name = safe_path(args.ledger, ".")
    require(name.endswith(".json"), ".", "Ledger must be a JSON path.")
    for value in (args.key, args.label):
        require(value is None or ID.fullmatch(value), ".", "Invalid query filter.")
    require(integer(args.limit, 1, MAX_LEDGER), ".", "Query limit must be 1..500.")
    entries, _ = load_ledger(root, name, False)
    matched = [row for row in entries.values() if
               (args.key is None or row["key"] == args.key)
               and (args.label is None or args.label in row["labels"])
               and (args.status is None or row["status"] == args.status)]
    matched.sort(key=lambda row: (row["date"], row["id"]))
    report.counts.update(entries=len(entries), matches=len(matched), returned=min(len(matched), args.limit))
    report.data["entries"] = matched[:args.limit]


MAX_BLOCKS = 256
BLOCK_HEADER = re.compile(r"## \[([A-Za-z0-9][A-Za-z0-9_.-]{0,63})\] (\S.*)")
BLOCK_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
BLOCK_ATX = re.compile(r"^ {0,3}#{1,2}(?:[ \t]+|$)")
BLOCK_SETEXT = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")


def parse_blocks(text, name):
    """Parse an explicit v1 document: every top-level section has an ID."""
    lines = text.replace("\r\n", "\n").split("\n")
    require(len(lines) <= MAX_LINES and "\r" not in text.replace("\r\n", "\n")
            and "\x00" not in text, name, "Unsupported document bytes or line count.")
    blocks, seen = {}, set()
    current, body, fence = None, [], None

    def finish():
        if current is not None:
            # Ignore separators between sections, not interior spacing.
            while body and not body[-1].strip():
                body.pop()
            blocks[current] = "\n".join(body)

    for line in lines:
        match = BLOCK_FENCE.fullmatch(line)
        if fence is not None:
            body.append(line)
            if match and match[1][0] == fence[0] and len(match[1]) >= len(fence) and not match[2].strip():
                fence = None
            continue
        if match:
            require(current is not None, name, "Content before the first identified block.")
            fence = match[1]
            body.append(line)
            continue
        header = BLOCK_HEADER.fullmatch(line)
        if header:
            finish()
            current = header[1]
            require(current.casefold() not in seen, name, "Duplicate block ID.")
            require(len(seen) < MAX_BLOCKS, name, "Block count limit exceeded.")
            seen.add(current.casefold())
            body = [header[2]]
            continue
        require(not BLOCK_ATX.match(line) and not BLOCK_SETEXT.fullmatch(line),
                name, "Unmarked or unsupported top-level heading.")
        if current is None:
            require(not line.strip(), name, "Content before the first identified block.")
        else:
            body.append(line)

    require(fence is None, name, "Unclosed fenced block.")
    finish()
    require(bool(blocks), name, "Document contains no identified blocks.")
    return blocks


def compare_blocks(before, after, name):
    aliases = {}
    for ident in (*before, *after):
        folded = ident.casefold()
        require(folded not in aliases or aliases[folded] == ident,
                name, "Block ID differs only in letter case.")
        aliases[folded] = ident
    old_common = [ident for ident in before if ident in after]
    new_common = [ident for ident in after if ident in before]
    old_rank = {ident: i for i, ident in enumerate(old_common)}
    changed = [ident for ident in new_common if before[ident] != after[ident]]
    return {
        "format_version": 1,
        "inserted": [ident for ident in after if ident not in before],
        "deleted": [ident for ident in before if ident not in after],
        "changed": changed,
        "unchanged": [ident for ident in new_common if before[ident] == after[ident]],
        "relative_order_changed": old_common != new_common,
        "rank_changed": [ident for i, ident in enumerate(new_common) if old_rank[ident] != i],
    }


def block_diff(args, report):
    root = local_root(args.root)
    old, new = safe_path(args.before, "."), safe_path(args.after, ".")
    require(old.endswith(".md") and new.endswith(".md") and old.casefold() != new.casefold(),
            ".", "Choose two distinct Markdown inputs.")
    def read_blocks(name, label):
        try:
            return parse_blocks(text_file(root, name), label)
        except GateError as exc:
            raise GateError(exc.code, exc.message, label, exc.line) from None

    before = read_blocks(old, "before")
    after = read_blocks(new, "after")
    changes = compare_blocks(before, after, ".")
    report.counts.update(before=len(before), after=len(after),
                         **{key: len(changes[key]) for key in
                            ("inserted", "deleted", "changed", "unchanged", "rank_changed")})
    report.data["blocks"] = changes


def parser_for_cli():
    parser = Parser(prog="opsforge", description=__doc__, allow_abbrev=False)
    subs = parser.add_subparsers(dest="command", required=True)
    for name, handler in (("impact", impact), ("diff-audit", diff_audit)):
        sub = subs.add_parser(name, allow_abbrev=False, help="Inspect an explicit textual unified diff")
        sub.add_argument("--root", required=True)
        sub.add_argument("--policy", required=True)
        sub.add_argument("--diff", required=True)
        sub.set_defaults(handler=handler)
    sub = subs.add_parser("block-diff", allow_abbrev=False, help="Compare explicitly identified Markdown blocks")
    sub.add_argument("--root", required=True)
    sub.add_argument("--before", required=True)
    sub.add_argument("--after", required=True)
    sub.set_defaults(handler=block_diff)
    sub = subs.add_parser("minimize", allow_abbrev=False, help="Reduce a local synthetic data fixture")
    sub.add_argument("--root", required=True)
    sub.add_argument("--fixture", required=True)
    sub.set_defaults(handler=minimize)
    ledger = subs.add_parser("ledger", allow_abbrev=False, help="Append or query a local regression ledger")
    modes = ledger.add_subparsers(dest="mode", required=True)
    for name, handler in (("append", append_ledger), ("query", query_ledger)):
        sub = modes.add_parser(name, allow_abbrev=False)
        sub.add_argument("--root", required=True)
        sub.add_argument("--ledger", required=True)
        if name == "append":
            sub.add_argument("--entry", required=True)
        else:
            sub.add_argument("--key")
            sub.add_argument("--label")
            sub.add_argument("--status", choices=("open", "fixed"))
            sub.add_argument("--limit", type=int, default=100)
        sub.set_defaults(handler=handler)
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    machine = "--json" in argv
    args = [x for x in argv if x != "--json"]
    report = Report()
    parser = parser_for_cli()
    try:
        if machine and any(x in ("-h", "--help") for x in args):
            prefix = tuple(args[:-1])
            if args[-1] not in ("-h", "--help") or prefix not in (
                (), ("impact",), ("minimize",), ("diff-audit",), ("block-diff",), ("ledger",),
                ("ledger", "append"), ("ledger", "query")
            ):
                raise GateError("INVOCATION", "Invalid arguments; see --help.")
            report.data["help"] = parser.format_help()
        else:
            parsed = parser.parse_args(args)
            parsed.handler(parsed, report)
    except GateError as exc:
        report.fail(exc.code, exc.file, exc.message, exc.line)
    except UnsafePath:
        report.fail("UNSAFE_INPUT", ".", "Input is not a plain local path.")
    except (OSError, ValueError, RecursionError, UnicodeError, MemoryError):
        report.fail("IO", ".", "Cannot read, decode or safely update the selected local input.")
    result, code = report.finish()
    if machine:
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, separators=(",", ":")))
    else:
        print("opsforge: " + ("pass" if code == 0 else "fail" if code == 1 else "error"))
        for field, value in sorted(report.counts.items()):
            print(f"  {field}: {value}")
        for row in report.findings:
            print(f"{row['path']} [{row['code']}] {row['message']}")
        for key, value in sorted(report.data.items()):
            print(f"  {key}: " + json.dumps(value, ensure_ascii=True, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
