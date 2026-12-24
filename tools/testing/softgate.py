#!/usr/bin/env python3
"""SoftGate: bounded, offline verification of explicit software policy inputs."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

# Import only the reviewed sibling tooling, never the target checkout.
# Avoid writing bytecode into the tool or target tree.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "godot"))
try:
    from gamegate import (
        GateError, UnsafePath, HASH, MAX_ARTIFACT_BYTES, MAX_ENTRIES, MAX_TEXT,
        checked, fields, integer, is_link, json_file, local_root, plain_relative,
        read_regular, require, text_file,
    )
except (ImportError, OSError, SyntaxError):
    # The CLI is distributed with its reviewed sibling; missing tooling is
    # an invocation error, not a traceback leaking file paths.
    if "--json" in sys.argv[1:]:
        print('{"counts":{"findings":1},"findings":[{"code":"TOOL_DEPENDENCY","message":"Reviewed sibling tool is unavailable.","path":".","symbol":null}],"ok":false}')
    else:
        print("SoftGate: reviewed sibling tool is unavailable.")
    raise SystemExit(2)


MAX_SOURCES = 128
MAX_RULES = 100
MAX_FINDINGS = 10000
MAX_SYMBOLS = 10000
RULE_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
FLAG = re.compile(r"^(?:--[A-Za-z0-9][A-Za-z0-9_-]{0,63}|-[A-Za-z0-9])$")
SYMBOL = re.compile(r"^[^\W\d]\w*(?:\.[^\W\d]\w*)*$", re.UNICODE)
CLI_SYMBOL = re.compile(r"^[^\W\d]\w*(?:\.[^\W\d]\w*)*:(?:--[A-Za-z0-9][A-Za-z0-9_-]{0,63}|-[A-Za-z0-9])$")
NETWORK_PREFIXES = ("socket.", "urllib.request.", "http.client.", "requests.",
                    "httpx.", "aiohttp.", "ftplib.", "smtplib.", "urllib3.")
IO_CALLS = {
    "open", "builtins.open", "io.open", "os.open", "os.read", "os.write",
    "os.remove", "os.unlink", "os.rename", "os.replace", "os.mkdir",
    "os.makedirs", "os.rmdir", "os.listdir", "os.scandir", "os.walk",
    "os.system", "subprocess.run", "subprocess.Popen", "subprocess.call",
    "subprocess.check_call", "subprocess.check_output", "shutil.copy",
    "shutil.copy2", "shutil.copyfile", "shutil.copytree", "shutil.move",
    "shutil.rmtree", "tempfile.NamedTemporaryFile", "tempfile.mkstemp",
}
IO_METHODS = {"open", "read_text", "read_bytes", "write_text", "write_bytes",
              "unlink", "mkdir", "rmdir", "rename", "replace", "touch"}
KINDS = {"function", "async_function", "class", "binding", "method",
         "async_method", "class_binding", "cli_flag", "declared_symbol", "declared_cli_flag"}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise GateError("INVOCATION", "Invalid arguments; see --help.")


class Report:
    def __init__(self):
        self.counts = {}
        self.findings = []
        self.error = False

    def add(self, code, path=".", symbol=None, message="", error=False):
        if len(self.findings) >= MAX_FINDINGS:
            raise GateError("FINDING_LIMIT", "Finding limit exceeded.")
        self.findings.append({"code": code, "path": path, "symbol": symbol, "message": message})
        self.error |= error

    def finish(self):
        self.findings.sort(key=lambda f: (f["path"], f["symbol"] or "", f["code"], f["message"]))
        self.counts["findings"] = len(self.findings)
        code = 2 if self.error else 1 if self.findings else 0
        return {"ok": code == 0, "counts": self.counts, "findings": self.findings}, code


def safe_path(value, policy):
    try:
        plain_relative(value)
    except UnsafePath:
        raise GateError("POLICY_PATH", "Policy path is not a portable relative path.", policy) from None
    return value


def safe_paths(values, policy, maximum=MAX_SOURCES, nonempty=True):
    require(isinstance(values, list) and int(nonempty) <= len(values) <= maximum,
            policy, "Expected a bounded path list.")
    result = [safe_path(x, policy) for x in values]
    require(len({x.casefold() for x in result}) == len(result), policy, "Duplicate path in policy.")
    return sorted(result)


def directory_under(root, name):
    current = root
    for part in plain_relative(name):
        current = current / part
        info = current.lstat()
        if is_link(info) or not stat.S_ISDIR(info.st_mode):
            raise UnsafePath()
    return current


def read_policy(args, required):
    root = local_root(args.root)
    name = safe_path(args.policy, ".")
    data = json_file(root, name)
    require(fields(data, "schema " + required) and type(data["schema"]) is int and data["schema"] == 1,
            name, "Unexpected policy fields or schema version; see command contract.")
    return root, name, data


def parse_python(root, path):
    if not path.endswith(".py"):
        raise GateError("UNSUPPORTED_SOURCE", "Only Python .py source is supported.", path)
    content = text_file(root, path)
    try:
        tree = ast.parse(content, filename="<input>", mode="exec", feature_version=(3, 12))
    except (SyntaxError, ValueError, RecursionError):
        # Never include the exception string (it may contain literal source).
        raise GateError("SOURCE_PARSE", "Source did not parse as Python 3.12.", path) from None
    return content, tree


def public(name):
    return isinstance(name, str) and bool(SYMBOL.fullmatch(name)) and not name.startswith("_")


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted(node.value)
        return prefix + "." + node.attr if prefix else None
    return None


def arg_signature(args):
    # No annotation values or default literals: record parameter names,
    # positional/keyword shape, and whether omission is allowed.
    signature = []
    positional = list(args.posonlyargs) + list(args.args)
    default_start = len(positional) - len(args.defaults)
    for index, arg in enumerate(positional):
        signature.append(["pos_only" if index < len(args.posonlyargs) else "pos_or_kw",
                          arg.arg, index < default_start])
    if args.vararg:
        signature.append(["vararg", args.vararg.arg, False])
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        signature.append(["kw_only", arg.arg, default is None])
    if args.kwarg:
        signature.append(["varkw", args.kwarg.arg, False])
    return signature


def surface_entries(path, tree):
    entries = {}

    def add(kind, symbol, shape):
        if len(entries) >= MAX_SYMBOLS:
            raise GateError("SYMBOL_LIMIT", "Source symbol limit exceeded.", path)
        key = path, kind, symbol
        signature = json.dumps(shape, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        entries.setdefault(key, set()).add(signature)

    def collect(body, prefix="", class_scope=False):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                    public(node.name) or (class_scope and node.name in ("__init__", "__new__"))):
                kind = ("async_" if isinstance(node, ast.AsyncFunctionDef) else "") + (
                    "method" if class_scope else "function")
                add(kind, prefix + node.name, arg_signature(node.args))
            elif isinstance(node, ast.ClassDef) and public(node.name):
                add("class", prefix + node.name, [])
                collect(node.body, prefix + node.name + ".", True)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name) and public(target.id):
                        add("class_binding" if class_scope else "binding", prefix + target.id, [])

    collect(tree.body)
    # Syntactic .add_argument calls with literal option strings. Scope is the
    # receiver's written name, not its runtime identity; no inferred dynamic flags.
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute) or call.func.attr != "add_argument":
            continue
        receiver = dotted(call.func.value)
        if receiver is None or not SYMBOL.fullmatch(receiver):
            continue
        for arg in call.args:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and FLAG.fullmatch(arg.value):
                add("cli_flag", receiver + ":" + arg.value, [])
    return entries


def normalize_entries(entries):
    return [{"path": path, "kind": kind, "symbol": symbol, "signatures": sorted(shapes)}
            for (path, kind, symbol), shapes in sorted(entries.items())]


def snapshot_entries(value, path):
    require(fields(value, "schema entries") and type(value["schema"]) is int and value["schema"] == 1
            and isinstance(value["entries"], list) and len(value["entries"]) <= MAX_SYMBOLS,
            path, "Invalid surface snapshot schema.")
    result = {}
    for entry in value["entries"]:
        require(fields(entry, "path kind symbol signatures"), path, "Invalid snapshot entry fields.")
        source = safe_path(entry["path"], path)
        kind, symbol, shapes = entry["kind"], entry["symbol"], entry["signatures"]
        require(isinstance(kind, str) and kind in KINDS and isinstance(symbol, str)
                and len(symbol) <= 512
                and (CLI_SYMBOL if kind in ("cli_flag", "declared_cli_flag") else SYMBOL).fullmatch(symbol)
                and isinstance(shapes, list) and 1 <= len(shapes) <= MAX_SYMBOLS
                and all(isinstance(x, str) and len(x) <= 65536 for x in shapes)
                and len(set(shapes)) == len(shapes),
                path, "Invalid snapshot symbol or signature.")
        # Snapshot signatures may only contain empty arrays or safe parameter
        # descriptors. Do not reflect arbitrary strings in findings.
        for shape in shapes:
            if kind in ("declared_symbol", "declared_cli_flag"):
                require(HASH.fullmatch(shape), path, "Declared signatures must be SHA256 digests.")
                continue
            try:
                val = json.loads(shape)
            except (ValueError, RecursionError):
                raise GateError("SCHEMA", "Invalid snapshot signature encoding.", path) from None
            allowed = {"pos_only", "pos_or_kw", "vararg", "kw_only", "varkw"}
            require(isinstance(val, list) and all(
                isinstance(p, list) and len(p) == 3 and isinstance(p[0], str)
                and p[0] in allowed and isinstance(p[1], str)
                and p[1].isidentifier() and type(p[2]) is bool for p in val
            ), path, "Invalid snapshot signature descriptor.")
            require(shape == json.dumps(val, ensure_ascii=True, sort_keys=True, separators=(",", ":")),
                    path, "Snapshot signature is not canonical.")
            require(kind in ("function", "async_function", "method", "async_method") or not val,
                    path, "Non-callable snapshot entry has a signature.")
        key = source, kind, symbol
        require(key not in result, path, "Duplicate snapshot symbol.")
        result[key] = set(shapes)
    return result


def declared_entries(root, export):
    # A reviewed export is data, not compiler output authenticated by SoftGate.
    # Hash the whitespace-normalized declaration signature; never echo its text.
    value = json_file(root, export)
    require(fields(value, "schema entries") and type(value["schema"]) is int and value["schema"] == 1
            and isinstance(value["entries"], list) and len(value["entries"]) <= MAX_SYMBOLS,
            export, "Invalid declarative surface export.")
    result = {}
    for row in value["entries"]:
        require(fields(row, "path kind symbol signature"), export, "Invalid declaration entry.")
        path = safe_path(row["path"], export)
        kind, symbol, signature = row["kind"], row["symbol"], row["signature"]
        require(kind in ("symbol", "cli_flag") and isinstance(symbol, str) and len(symbol) <= 512
                and (CLI_SYMBOL if kind == "cli_flag" else SYMBOL).fullmatch(symbol)
                and isinstance(signature, str) and 1 <= len(signature) <= 4096
                and not any(ord(c) < 32 and c not in "\t " for c in signature),
                export, "Invalid normalized declaration symbol or signature.")
        normalized = " ".join(signature.split())
        require(bool(normalized), export, "Declaration signature cannot be blank.")
        checked(root, path)
        key = path, "declared_" + kind, symbol
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        require(digest not in result.get(key, set()), export, "Duplicate declaration signature.")
        result.setdefault(key, set()).add(digest)
    return result


def update_snapshot(root, name, entries, existing):
    parts = plain_relative(name)
    parent = directory_under(root, "/".join(parts[:-1])) if len(parts) > 1 else root
    dest = parent / parts[-1]
    encoded = (json.dumps({"schema": 1, "entries": normalize_entries(entries)},
                          ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode("utf-8")
    # A snapshot we cannot subsequently parse is an error, not a successful update.
    require(len(encoded) <= MAX_TEXT, name, "Snapshot exceeds the text input limit.")
    fd, temp = tempfile.mkstemp(prefix=".softgate-", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        # Recheck the directory and prior file before committing. The caller
        # selects a quiescent private root; this is not a concurrent sandbox.
        if len(parts) > 1:
            directory_under(root, "/".join(parts[:-1]))
        if existing is None:
            # Atomic first creation with no overwrite if another file appears.
            os.link(temp, dest)
        else:
            _, current = checked(root, name)
            if not os.path.samestat(existing, current) or (
                existing.st_size, existing.st_mtime_ns) != (current.st_size, current.st_mtime_ns):
                raise GateError("FILE_CHANGED", "Snapshot changed before update.", name)
            os.replace(temp, dest)
    finally:
        if os.path.lexists(temp):
            os.unlink(temp)


def check_surface(args, report):
    root, policy, data = read_policy(args, "sources declarations snapshot")
    sources = safe_paths(data["sources"], policy, nonempty=False)
    declarations = safe_paths(data["declarations"], policy, nonempty=False)
    require(bool(sources or declarations) and not ({x.casefold() for x in sources} & {x.casefold() for x in declarations}),
            policy, "Expected at least one source or declaration export, without overlap.")
    snap = safe_path(data["snapshot"], policy)
    require(snap.endswith(".json") and snap.casefold() not in {policy.casefold(), *(x.casefold() for x in sources + declarations)},
            policy, "Snapshot must be a separate JSON path.")
    actual = {}
    spellings = {path.casefold(): path for path in sources}
    for path in sources:
        _, tree = parse_python(root, path)
        actual.update(surface_entries(path, tree))
        require(len(actual) <= MAX_SYMBOLS, policy, "Total symbol limit exceeded.")
    for export in declarations:
        for key, signatures in declared_entries(root, export).items():
            require(key[0].casefold() != snap.casefold() and key[0].casefold() != policy.casefold(),
                    export, "A declaration cannot name the policy or snapshot file.")
            require(spellings.setdefault(key[0].casefold(), key[0]) == key[0],
                    export, "Conflicting path spelling in declaration export.")
            require(not (actual.get(key, set()) & signatures), export, "Duplicate declaration across exports.")
            actual.setdefault(key, set()).update(signatures)
        require(len(actual) <= MAX_SYMBOLS, policy, "Total symbol limit exceeded.")
    # Validate generated data with the same schema before comparison or writing.
    snapshot_entries({"schema": 1, "entries": normalize_entries(actual)}, snap)
    report.counts.update(sources=len(sources), declaration_exports=len(declarations), symbols=len(actual), added=0, removed=0, changed=0, updated=0)
    existing = None
    try:
        _, existing = checked(root, snap)
        baseline = snapshot_entries(json_file(root, snap), snap)
    except FileNotFoundError:
        if not args.update_snapshot:
            report.add("SNAPSHOT_MISSING", snap, message="Expected snapshot does not exist; review an explicit update.")
            return
        baseline = {}
    except UnsafePath:
        raise GateError("UNSAFE_SNAPSHOT", "Snapshot is not a plain local file.", snap) from None
    added = actual.keys() - baseline.keys()
    removed = baseline.keys() - actual.keys()
    changed = {key for key in actual.keys() & baseline.keys() if actual[key] != baseline[key]}
    report.counts.update(added=len(added), removed=len(removed), changed=len(changed))
    if args.update_snapshot:
        update_snapshot(root, snap, actual, existing)
        report.counts["updated"] = 1
        return
    for keys, code, message in (
        (added, "SURFACE_ADDED", "Public declaration or literal CLI flag added."),
        (removed, "SURFACE_REMOVED", "Public declaration or literal CLI flag removed."),
        (changed, "SURFACE_CHANGED", "Public callable or declared signature changed."),
    ):
        for path, kind, symbol in sorted(keys):
            report.add(code, path, symbol, message)


def imported_aliases(tree):
    # Approximation across lexical scopes; target is never imported or run.
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                aliases[alias.asname or alias.name.split(".")[0]] = (
                    alias.name if alias.asname else alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            for alias in node.names:
                if alias.name != "*":
                    aliases[alias.asname or alias.name] = node.module + "." + alias.name
    return aliases


def sinks(tree, deny_network, deny_io):
    aliases = imported_aliases(tree)
    seen = set()
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        name = dotted(call.func)
        if name:
            head, sep, tail = name.partition(".")
            resolved = aliases.get(head, head) + (sep + tail if sep else "")
            if deny_network and resolved.startswith(NETWORK_PREFIXES):
                # Only report the recognized namespace, never arbitrary code.
                namespace = next(p[:-1] for p in NETWORK_PREFIXES if resolved.startswith(p))
                seen.add(("NETWORK_SINK", namespace))
            if deny_io and resolved in IO_CALLS:
                seen.add(("IO_SINK", resolved))
        if deny_io and isinstance(call.func, ast.Attribute) and call.func.attr in IO_METHODS:
            seen.add(("IO_SINK", "*." + call.func.attr))
    return sorted(seen)


def check_hygiene(args, report):
    root, policy, data = read_policy(args, "sources forbidden deny_network deny_io tests")
    sources = safe_paths(data["sources"], policy)
    rules = data["forbidden"]
    require(isinstance(rules, list) and len(rules) <= MAX_RULES and
            type(data["deny_network"]) is bool and type(data["deny_io"]) is bool, policy,
            "Malformed hygiene rules or sink flags.")
    seen = set()
    for rule in rules:
        require(fields(rule, "id literal") and isinstance(rule["id"], str) and RULE_ID.fullmatch(rule["id"])
                and rule["id"] not in seen and isinstance(rule["literal"], str)
                and 1 <= len(rule["literal"]) <= 256, policy, "Invalid or duplicate literal rule.")
        seen.add(rule["id"])
    mapping = {}
    require(isinstance(data["tests"], list) and len(data["tests"]) <= MAX_SOURCES,
            policy, "Malformed test mappings.")
    for row in data["tests"]:
        require(fields(row, "source test"), policy, "Expected source/test mapping.")
        source, test = safe_path(row["source"], policy), safe_path(row["test"], policy)
        require(source in sources and source not in mapping and source.casefold() != test.casefold()
                and test.casefold() not in {p.casefold() for p in sources},
                policy, "Invalid or duplicate test mapping.")
        mapping[source] = test
    python_count = sum(path.endswith(".py") for path in sources)
    require(python_count == len(sources) or bool(rules), policy,
            "Non-Python text sources require explicit forbidden literal rules.")
    report.counts.update(sources=len(sources), python_sources=python_count,
                         literal_only_sources=len(sources)-python_count, rules=len(rules),
                         mapped_tests=len(mapping), tests_present=0)
    for path in sources:
        if path.endswith(".py"):
            content, tree = parse_python(root, path)
        else:
            if Path(path).suffix not in (".rs", ".cs", ".ts", ".tsx", ".js", ".jsx"):
                raise GateError("UNSUPPORTED_SOURCE", "Unsupported hygiene source extension.", path)
            content, tree = text_file(root, path), None
        for rule in rules:
            if rule["literal"] in content:
                report.add("FORBIDDEN_PATTERN", path, rule["id"], "Forbidden literal rule matched.")
        if tree is not None:
            for code, symbol in sinks(tree, data["deny_network"], data["deny_io"]):
                report.add(code, path, symbol, "Recognized static call matched the sink policy.")
        test = mapping.get(path)
        if test is None:
            report.add("MISSING_TEST_MAPPING", path, message="Source has no explicit test-file mapping.")
            continue
        try:
            _, info = checked(root, test)
            if not info.st_size:
                report.add("EMPTY_TEST", test, message="Mapped test file is empty.")
            else:
                report.counts["tests_present"] += 1
        except FileNotFoundError:
            report.add("MISSING_TEST", test, message="Mapped test file does not exist.")
        except UnsafePath:
            report.add("UNSAFE_TEST", test, message="Mapped test file is not a plain local file.")


def inventory(root, report, prefix):
    result, visited = set(), 0
    todo = [root]
    while todo:
        directory = todo.pop()
        for entry in sorted(directory.iterdir(), key=lambda item: item.name):
            visited += 1
            if visited > MAX_ENTRIES:
                raise GateError("INPUT_LIMIT", "Artifact inventory exceeds the entry limit.", prefix)
            rel = entry.relative_to(root).as_posix()
            try:
                plain_relative(rel)
            except UnsafePath:
                report.add("UNSAFE_ARTIFACT", prefix, message="Artifact layout contains a nonportable name.")
                continue
            path = prefix + "/" + rel
            info = entry.lstat()
            if is_link(info) or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1):
                report.add("UNSAFE_ARTIFACT", path, message="Link, reparse point or hardlink was not followed.")
            elif stat.S_ISDIR(info.st_mode):
                todo.append(entry)
            elif stat.S_ISREG(info.st_mode):
                result.add(rel)
            else:
                report.add("UNSAFE_ARTIFACT", path, message="Special file was not opened.")
    return result


def check_artifacts(args, report):
    root, policy, data = read_policy(args, "artifact_dir manifest required allow_unlisted")
    prefix = safe_path(data["artifact_dir"], policy)
    manifest = safe_path(data["manifest"], policy)
    require(type(data["allow_unlisted"]) is bool, policy, "allow_unlisted must be Boolean.")
    required = safe_paths(data["required"], policy, MAX_ENTRIES, False)
    require(not any(x.casefold().startswith(prefix.casefold() + "/") or x.casefold() == prefix.casefold()
                    for x in (policy, manifest)), policy, "Policy and manifest must be outside the artifact directory.")
    document = json_file(root, manifest)
    require(fields(document, "schema artifacts") and type(document["schema"]) is int and document["schema"] == 1
            and isinstance(document["artifacts"], list) and 1 <= len(document["artifacts"]) <= MAX_ENTRIES,
            manifest, "Invalid manifest schema or number of artifacts.")
    rows = {}
    seen = set()
    total = 0
    for row in document["artifacts"]:
        require(fields(row, "path size sha256") and isinstance(row["path"], str)
                and integer(row["size"], 0, MAX_ARTIFACT_BYTES)
                and isinstance(row["sha256"], str) and HASH.fullmatch(row["sha256"]),
                manifest, "Expected path, bounded size and lowercase SHA256.")
        try:
            plain_relative(row["path"])
        except UnsafePath:
            report.add("UNSAFE_ARTIFACT", manifest, message="Manifest artifact path is not a portable local path.")
            continue
        path = row["path"]
        if path.casefold() in seen:
            report.add("DUP_ARTIFACT", prefix + "/" + path, message="Duplicate manifest path (case-insensitive).")
            continue
        seen.add(path.casefold())
        rows[path] = row
        total += row["size"]
    require(total <= 2 * MAX_ARTIFACT_BYTES, manifest, "Total manifest size exceeds the check limit.")
    report.counts.update(listed=len(rows), required=len(required), present=0, verified=0)
    try:
        out = directory_under(root, prefix)
    except FileNotFoundError:
        report.add("MISSING_LAYOUT", prefix, message="Artifact directory is missing.")
        return
    except UnsafePath:
        report.add("UNSAFE_ARTIFACT", prefix, message="Artifact directory is not a plain local directory.")
        return
    actual = inventory(out, report, prefix)
    report.counts["present"] = len(actual)
    if len({x.casefold() for x in actual}) != len(actual):
        report.add("DUP_LAYOUT", prefix, message="Artifact layout contains case-insensitive path collisions.")
    for path in required:
        if path not in rows:
            report.add("REQUIRED_UNLISTED", prefix + "/" + path, message="Required path is absent from manifest.")
        if path not in actual:
            report.add("REQUIRED_MISSING", prefix + "/" + path, message="Required file is absent from layout.")
    if not data["allow_unlisted"]:
        for path in sorted(actual - rows.keys()):
            report.add("UNLISTED_ARTIFACT", prefix + "/" + path, message="Artifact file was not listed in manifest.")
    hashed_bytes = 0
    for path, row in sorted(rows.items()):
        label = prefix + "/" + path
        if path not in actual:
            report.add("MISSING_ARTIFACT", label, message="No exact plain file at manifest path.")
            continue
        try:
            # Refuse a changed or oversized artifact before spending hashing time.
            _, info = checked(out, path)
            if info.st_size != row["size"]:
                report.add("SIZE_MISMATCH", label, message="File size differs from manifest.")
                continue
            if hashed_bytes + info.st_size > 2 * MAX_ARTIFACT_BYTES:
                raise GateError("INPUT_LIMIT", "Total artifact read exceeds check limit.", label)
            size, digest = read_regular(out, path, info.st_size, digest=True)
            hashed_bytes += size
        except FileNotFoundError:
            report.add("MISSING_ARTIFACT", label, message="Artifact file disappeared.")
            continue
        except UnsafePath:
            report.add("UNSAFE_ARTIFACT", label, message="Artifact is not a plain local file.")
            continue
        if size != row["size"]:
            report.add("SIZE_MISMATCH", label, message="Artifact size differs from manifest.")
        elif digest != row["sha256"]:
            report.add("HASH_MISMATCH", label, message="Artifact SHA256 differs from manifest.")
        else:
            report.counts["verified"] += 1


def parser_for_cli():
    parser = Parser(prog="SoftGate", description=__doc__, allow_abbrev=False)
    subs = parser.add_subparsers(dest="command", required=True)
    for name, handler, summary in (
        ("check-surface", check_surface, "Compare or explicitly update a Python API/CLI surface snapshot"),
        ("check-hygiene", check_hygiene, "Check selected source literals, static calls and test mappings"),
        ("check-artifacts", check_artifacts, "Check manifest, artifact layout and SHA256"),
    ):
        sub = subs.add_parser(name, help=summary, allow_abbrev=False)
        sub.add_argument("--root", required=True, help="Explicit local root directory")
        sub.add_argument("--policy", required=True, help="Root-relative JSON policy")
        if name == "check-surface":
            sub.add_argument("--update-snapshot", action="store_true", help="Explicitly create/replace only the selected snapshot")
        sub.set_defaults(handler=handler)
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    machine = "--json" in argv
    args = [a for a in argv if a != "--json"]
    report = Report()
    parser = parser_for_cli()
    help_text = None
    try:
        if machine and any(x in ("-h", "--help") for x in args):
            if args not in (["-h"], ["--help"]) and not (
                len(args) == 2 and args[0] in ("check-surface", "check-hygiene", "check-artifacts")
                and args[1] in ("-h", "--help")
            ):
                raise GateError("INVOCATION", "Invalid arguments; see --help.")
            help_text = parser.format_help()
        else:
            parsed = parser.parse_args(args)
            parsed.handler(parsed, report)
    except GateError as exc:
        if len(report.findings) >= MAX_FINDINGS:
            report.findings.pop()
        report.add(exc.code, exc.file, message=exc.message, error=True)
    except UnsafePath:
        if len(report.findings) >= MAX_FINDINGS:
            report.findings.pop()
        report.add("UNSAFE_INPUT", message="Input is not a plain local path.", error=True)
    except (OSError, ValueError, RecursionError, UnicodeError, MemoryError):
        if len(report.findings) >= MAX_FINDINGS:
            report.findings.pop()
        report.add("IO", message="Cannot read, decode or update the selected local input.", error=True)
    result, code = report.finish()
    if machine:
        if help_text is not None:
            result["help"] = help_text
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, separators=(",", ":")))
    else:
        print(f"SoftGate: {'pass' if result['ok'] else 'error' if code == 2 else 'fail'}")
        for key, val in sorted(report.counts.items()):
            print(f"  {key}: {val}")
        for row in result["findings"]:
            print(f"{row['path']} [{row['code']}] {row['message']}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
