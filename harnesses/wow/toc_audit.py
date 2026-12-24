"""Opt-in offline WoW evidence audit. Never imports or executes addon data."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
from xml.parsers import expat

# The same trusted, bounded path/JSON primitives as SoftGate. Do not import
# from an addon or profile directory, even when the caller runs Python -I.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "godot"))
from gamegate import (GateError, UnsafePath, local_root, plain_relative,
                      checked, read_regular, json_file, is_link, fields,
                      integer, HASH)

MAX_TOC = 1024 * 1024
MAX_SOURCE = 2 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MAX_LOADS = 10000
MAX_DEPTH = 32
MAX_XML_NODES = 10000
VAR = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
IDENTITY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
INTERFACES = re.compile(r"^[0-9]{1,7}(?:\s*,\s*[0-9]{1,7})*$")
LUA = re.compile(r"^5\.[1-5]$")
ASSETS = {".blp", ".tga", ".dds", ".png", ".jpg", ".jpeg", ".ogg", ".wav", ".mp3", ".ttf", ".otf"}
API_HINTS = ("GetSpellInfo", "GetContainerNumSlots", "InterfaceOptions_AddCategory")


def ref_path(parent, raw):
    """WoW uses both separator types; XML's relative parent may stay in root."""
    if not isinstance(raw, str) or not raw or len(raw) > 1024:
        raise UnsafePath()
    bits = raw.replace("\\", "/").split("/")
    stack = parent.split("/") if parent else []
    for part in bits:
        if part == ".":
            continue
        if part == "..":
            if not stack:
                raise UnsafePath()
            stack.pop()
        else:
            # Validate even segments later canceled by a parent component.
            plain_relative(part)
            stack.append(part)
    result = "/".join(stack)
    plain_relative(result)
    return result


def text_regular(root, path, maximum, strict=True):
    data = read_regular(root, path, maximum)
    return data.decode("utf-8-sig", errors="strict" if strict else "replace")


class Report:
    def __init__(self):
        self.items = []
        self.order = []
        self.profile = None
        self.counts = {"load_entries": 0, "lua_files": 0, "xml_files": 0,
                       "declared_variables": 0, "inventory_candidates": 0}
        self.checks = {"profile": "NotPerformed", "toc_interface": "NotPerformed",
                       "load_graph": "NotPerformed", "savedvariables_contract": "NotPerformed",
                       "inventory_hints": "NotPerformed", "lua_compile": "NotPerformed",
                       "lua_lint": "NotPerformed", "api_runtime": "NotPerformed",
                       "in_game": "NotPerformed"}

    def add(self, code, message, path=".", line=None, severity="finding"):
        if len(self.items) >= MAX_LOADS and severity != "error":
            raise GateError("INPUT_LIMIT", "Finding count exceeds limit.")
        self.items.append({"code": code, "path": path, "line": line,
                           "severity": severity, "message": message})

    def result(self, help_text=None):
        items = sorted(self.items, key=lambda i: (i["path"], i["line"] or 0, i["code"], i["severity"], i["message"]))
        error = any(i["severity"] == "error" for i in items)
        failed = any(i["severity"] == "finding" for i in items)
        status = "error" if error else "fail" if failed else "pass"
        counts = {**self.counts, "findings": sum(i["severity"] == "finding" for i in items),
                  "warnings": sum(i["severity"] == "warning" for i in items),
                  "errors": sum(i["severity"] == "error" for i in items)}
        value = {"schemaVersion": 1, "ok": status == "pass", "status": status,
                 "profile": self.profile, "counts": counts, "findings": items,
                 "loadOrder": self.order, "checks": self.checks,
                 "limits": [
                     "Profile evidence is caller-supplied local provenance, not authentication of the real client.",
                     "Only literal TOC/XML local loads and declared JSON contracts are checked.",
                     "Inventory and API spelling hints are not proof of unused assets, globals or API availability.",
                     "Lua compilation, lint, migrations, dependencies, runtime, secure execution and taint are not verified.",
                     "No target code or SavedVariables is executed. Use a local quiescent tree; not an OS sandbox."
                 ]}
        if help_text is not None:
            value["help"] = help_text
        return value, 2 if error else 1 if failed else 0


def require(condition, code="SCHEMA"):
    if not condition:
        raise GateError(code, "Invalid profile or declarative contract.")


def bounded_data(value):
    pending = [(value, 0)]
    seen = 0
    while pending:
        item, depth = pending.pop()
        seen += 1
        if seen > MAX_LOADS or depth > MAX_DEPTH:
            raise GateError("INPUT_LIMIT", "JSON document exceeds nesting or entry limit.")
        if type(item) is float and not math.isfinite(item):
            require(False)
        if isinstance(item, dict):
            pending.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, list):
            pending.extend((v, depth + 1) for v in item)


def load_json(root, name):
    value = json_file(root, name)
    bounded_data(value)
    return value


def profile_data(root, name, report):
    p = load_json(root, name)
    require(fields(p, "schemaVersion family build interfaceVersion luaVersion identityEvidence luaEvidence"))
    require(type(p["schemaVersion"]) is int and p["schemaVersion"] == 1)
    require(all(isinstance(p[x], str) and IDENTITY.fullmatch(p[x]) for x in ("family", "build")))
    require(integer(p["interfaceVersion"], 1, 9999999))
    require(isinstance(p["luaVersion"], str) and LUA.fullmatch(p["luaVersion"]))
    for field, expected in (
        ("identityEvidence", {"family": p["family"], "build": p["build"], "interfaceVersion": p["interfaceVersion"]}),
        ("luaEvidence", {"luaVersion": p["luaVersion"]}),
    ):
        record = p[field]
        require(fields(record, "kind path sha256") and record["kind"] in ("synthetic", "user-supplied", "versioned-source"))
        require(isinstance(record["sha256"], str) and HASH.fullmatch(record["sha256"]))
        # Read and hash the same verified handle bytes before interpreting the inert document.
        raw = read_regular(root, record["path"], MAX_SOURCE)
        if hashlib.sha256(raw).hexdigest() != record["sha256"]:
            report.add("EVIDENCE_HASH", "A declared local evidence digest does not match.")
            continue
        from gamegate import unique_pairs, reject_constant
        try:
            proof = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_pairs, parse_constant=reject_constant)
        except (ValueError, RecursionError):
            raise GateError("INVALID_JSON", "Invalid evidence JSON.") from None
        bounded_data(proof)
        require(fields(proof, "source " + " ".join(expected)) and
                isinstance(proof["source"], str) and 0 < len(proof["source"]) <= 4096)
        if any(type(proof[key]) is not type(value) or proof[key] != value for key, value in expected.items()):
            report.add("EVIDENCE_MISMATCH", "Evidence values differ from the declared profile.")
    require(p["identityEvidence"]["path"].casefold() != p["luaEvidence"]["path"].casefold())
    report.profile = {key: p[key] for key in ("family", "build", "interfaceVersion", "luaVersion")}
    report.profile.update({"identityEvidenceKind": p["identityEvidence"]["kind"], "luaEvidenceKind": p["luaEvidence"]["kind"]})
    report.checks["profile"] = "CheckedDeclaredEvidence"
    return p


class LoadGraph:
    def __init__(self, root, report):
        self.root = root
        self.report = report
        self.active = set()
        self.seen = set()
        self.bytes = 0
        self.literal_names = set()
        self.toc = None

    def read(self, path, limit):
        data = read_regular(self.root, path, limit)
        self.bytes += len(data)
        if self.bytes > MAX_TOTAL:
            raise GateError("INPUT_LIMIT", "Source read budget exceeded.")
        return data

    def remember_literals(self, text):
        # Advisory only. Recognize quoted complete filenames, not expressions.
        # Store at most one basename per occurrence; no quadratic all-source scan.
        for match in re.finditer(r"""["']([^"'\r\n]{1,256})["']""", text):
            name = match[1].replace("\\", "/").rsplit("/", 1)[-1].casefold()
            if Path(name).suffix in ASSETS or name.endswith(".lua"):
                self.literal_names.add(name)
                if len(self.literal_names) > MAX_LOADS:
                    raise GateError("INPUT_LIMIT", "Literal inventory hint limit exceeded.")

    def visit(self, raw, parent, origin, line, depth):
        if depth > MAX_DEPTH or len(self.report.order) >= MAX_LOADS:
            raise GateError("INPUT_LIMIT", "Load graph limit exceeded.")
        try:
            path = ref_path(parent, raw)
            checked(self.root, path)
        except UnsafePath:
            self.report.add("UNSAFE_REFERENCE", "Unsafe local load reference refused.", origin, line)
            return
        except FileNotFoundError:
            self.report.add("MISSING_FILE", "Referenced local file is missing.", origin, line)
            return
        key = path.casefold()
        if key in self.active:
            self.report.add("REFERENCE_CYCLE", "XML load reference forms a cycle.", origin, line)
            return
        if key in self.seen:
            self.report.add("REPEATED_LOAD", "Repeated load entry.", path, severity="warning")
        self.seen.add(key)
        self.report.order.append({"path": path, "source": origin, "line": line, "depth": depth})
        self.report.counts["load_entries"] += 1
        suffix = Path(path).suffix.casefold()
        if suffix not in (".xml", ".lua"):
            self.report.add("LOAD_TYPE", "Load entry is neither Lua nor XML.", path, severity="warning")
            return
        try:
            data = self.read(path, MAX_SOURCE)
        except UnsafePath:
            self.report.add("UNSAFE_REFERENCE", "Unsafe local load reference refused.", origin, line)
            return
        if suffix == ".lua":
            self.report.counts["lua_files"] += 1
            try:
                text = data.decode("utf-8-sig")
            except UnicodeError:
                raise GateError("UTF8", "Lua text is not valid UTF-8.", path) from None
            self.remember_literals(text)
            # Narrow explicit _G write spelling hint, not a Lua parser.
            if re.search(r"""(?m)^[ \t]*_G(?:\.[A-Za-z_][A-Za-z0-9_]*|\["[^"\r\n]{1,128}"\]|\['[^'\r\n]{1,128}'\])[ \t]*=(?!=)""", text):
                self.report.add("EXPLICIT_GLOBAL_WRITE_HINT", "Literal _G assignment found; review whether this write is intentional.", path, severity="warning")
            for name in API_HINTS:
                if re.search(r"(?<![\w.])" + name + r"\s*\(", text):
                    self.report.add("API_SPELLING_HINT", "Legacy API spelling found; review against selected client sources.", path, severity="warning")
            return
        self.report.counts["xml_files"] += 1
        self.active.add(key)
        xml = expat.ParserCreate(namespace_separator="}")
        nodes = 0
        nesting = 0
        child_refs = []

        def reject(*_):
            raise GateError("XML_UNSAFE", "XML DTD or entity declaration refused.", path)

        def start(tag, attrs):
            nonlocal nodes, nesting
            nodes += 1
            nesting += 1
            if nodes > MAX_XML_NODES or nesting > MAX_DEPTH:
                raise GateError("INPUT_LIMIT", "XML node/depth limit exceeded.", path)
            if tag.rsplit("}", 1)[-1] in ("Include", "Script") and "file" in attrs:
                child_refs.append((attrs["file"], xml.CurrentLineNumber))

        def end(_):
            nonlocal nesting
            nesting -= 1

        xml.StartDoctypeDeclHandler = xml.EntityDeclHandler = xml.ExternalEntityRefHandler = reject
        xml.StartElementHandler = start
        xml.EndElementHandler = end
        try:
            xml.Parse(data, True)
            self.remember_literals(data.decode("utf-8-sig", errors="replace"))
            base = path.rpartition("/")[0]
            for child, child_line in child_refs:
                self.visit(child, base, path, child_line, depth + 1)
        except expat.ExpatError:
            raise GateError("INVALID_XML", "Invalid XML input.", path, xml.ErrorLineNumber) from None
        finally:
            self.active.remove(key)

    def load(self, toc, interface):
        self.toc = toc
        plain_relative(toc)
        require(toc.casefold().endswith(".toc"), "INVOCATION")
        try:
            text = self.read(toc, MAX_TOC).decode("utf-8-sig")
        except UnicodeError:
            raise GateError("UTF8", "TOC is not valid UTF-8.", toc) from None
        meta = {}
        for number, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()
            if line.startswith("##"):
                k, sep, v = line[2:].partition(":")
                if not sep:
                    self.report.add("METADATA", "Malformed TOC metadata.", toc, number, "warning")
                    continue
                key = k.strip().casefold()
                if key in meta:
                    self.report.add("REPEATED_METADATA", "Repeated TOC metadata.", toc, number, "warning")
                meta[key] = v.strip()
            elif line and not line.startswith("#"):
                self.visit(line, toc.rpartition("/")[0], toc, number, 0)
        for key in ("interface", "title"):
            if not meta.get(key):
                self.report.add("MISSING_METADATA", "Required TOC metadata is absent.", toc)
        value = meta.get("interface")
        if value:
            if not INTERFACES.fullmatch(value):
                self.report.add("INVALID_INTERFACE", "Invalid numeric TOC Interface declaration.", toc)
            elif interface not in [int(v.strip()) for v in value.split(",")]:
                self.report.add("INTERFACE_MISMATCH", "TOC Interface does not include the declared client Interface.", toc)
            else:
                self.report.checks["toc_interface"] = "MatchedDeclaration"
        self.report.checks["load_graph"] = "Checked"
        return meta

    def inventory(self):
        pending = [self.root]
        visited = 0
        while pending:
            directory = pending.pop()
            entries = []
            for item in directory.iterdir():
                visited += 1
                if visited > MAX_LOADS:
                    raise GateError("INPUT_LIMIT", "Inventory entry limit exceeded.")
                entries.append(item)
            for item in sorted(entries, key=lambda p: p.name):
                if item.name in (".git", ".svn", ".hg"):
                    continue
                path = item.relative_to(self.root).as_posix()
                try:
                    plain_relative(path)
                    info = item.lstat()
                    if is_link(info):
                        raise UnsafePath()
                except UnsafePath:
                    self.report.add("UNSAFE_INVENTORY", "Unsafe inventory entry was not followed.")
                    continue
                if stat.S_ISDIR(info.st_mode):
                    pending.append(item)
                    continue
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    self.report.add("UNSAFE_INVENTORY", "Unsafe inventory entry was not opened.")
                    continue
                candidate = item.suffix.casefold() in ASSETS or (
                    item.suffix.casefold() == ".lua" and any(part.casefold() in ("locale", "locales") for part in Path(path).parts[:-1]))
                if candidate:
                    self.report.counts["inventory_candidates"] += 1
                    if path.casefold() not in self.seen and item.name.casefold() not in self.literal_names:
                        self.report.add("UNREFERENCED_HINT", "No literal filename reference found in the selected load graph; other TOCs and dynamic references are not checked.", path, severity="warning")
        self.report.checks["inventory_hints"] = "CheckedLiteralHints"


def declarations(meta, report, toc):
    variables = {}
    for scope, tag in (("account", "savedvariables"), ("character", "savedvariablespercharacter")):
        for name in re.split(r"[\s,]+", meta.get(tag, "").strip()):
            if not name:
                continue
            if not VAR.fullmatch(name) or name in variables:
                report.add("SAVEDVARIABLE_DECLARATION", "Invalid or repeated SavedVariables declaration.", toc)
            else:
                variables[name] = scope
    report.counts["declared_variables"] = len(variables)
    return variables


def check_contract(root, name, declared, toc, report):
    contract = load_json(root, name)
    require(fields(contract, "schemaVersion variables") and type(contract["schemaVersion"]) is int and
            contract["schemaVersion"] == 1 and isinstance(contract["variables"], dict))
    specs = contract["variables"]
    for variable, spec in specs.items():
        require(VAR.fullmatch(variable) and fields(spec, "scope versionKey version defaults fieldTypes") and
                spec["scope"] in ("account", "character") and isinstance(spec["versionKey"], str) and VAR.fullmatch(spec["versionKey"]) and
                integer(spec["version"], 1, 2147483647) and isinstance(spec["defaults"], dict) and isinstance(spec["fieldTypes"], dict))
        if declared.get(variable) != spec["scope"]:
            report.add("SAVEDVARIABLE_SCOPE", "Contract variable is missing from TOC or declared at another scope.", toc)
        if type(spec["defaults"].get(spec["versionKey"])) is not int or spec["defaults"][spec["versionKey"]] != spec["version"]:
            report.add("SAVEDVARIABLE_VERSION", "Declared inert defaults do not contain the expected schema version.", toc)
        allowed = {"boolean": (bool,), "integer": (int,), "number": (int, float),
                   "string": (str,), "object": (dict,), "array": (list,), "null": (type(None),)}
        for key, kind in spec["fieldTypes"].items():
            require(isinstance(key, str) and 0 < len(key) <= 128 and isinstance(kind, str) and kind in allowed)
            if key not in spec["defaults"] or type(spec["defaults"][key]) not in allowed[kind]:
                report.add("SAVEDVARIABLE_DEFAULT_TYPE", "A declared default is missing or has the wrong top-level type.", toc)
        if set(spec["defaults"]) - set(spec["fieldTypes"]):
            report.add("SAVEDVARIABLE_DEFAULT_UNDECLARED", "A default field is absent from the declared field type contract.", toc)
    if set(declared) - set(specs):
        report.add("SAVEDVARIABLE_CONTRACT_MISSING", "TOC declares variables absent from the selected contract.", toc)
    report.checks["savedvariables_contract"] = "CheckedDeclaredContract"


class Parser(argparse.ArgumentParser):
    def error(self, _):
        raise GateError("INVOCATION", "Invalid audit arguments; see --audit --help.")


def audit_main(argv):
    report = Report()
    parser = Parser(description="Offline WoW declared profile and load-graph audit", add_help=False)
    for flag in ("--root", "--toc", "--profile-root", "--profile"):
        parser.add_argument(flag, required=True)
    parser.add_argument("--schema")
    parser.add_argument("--inventory", action="store_true")
    parser.add_argument("--json", action="store_true")
    json_output = "--json" in argv
    help_text = None
    try:
        if "--help" in argv or "-h" in argv:
            help_text = parser.format_help()
        else:
            args = parser.parse_args(argv)
            root = local_root(args.root)
            profile_root = local_root(args.profile_root)
            # Explicit independent provenance directory; don't permit reading
            # the addon's own unchecked profile files as external evidence.
            if root == profile_root or root in profile_root.parents or profile_root in root.parents:
                raise GateError("PROFILE_ROOT", "Profile root must be separate from the addon root.")
            p = profile_data(profile_root, args.profile, report)
            graph = LoadGraph(root, report)
            meta = graph.load(args.toc, p["interfaceVersion"])
            declared = declarations(meta, report, args.toc)
            if args.schema:
                check_contract(profile_root, args.schema, declared, args.toc, report)
            if args.inventory:
                graph.inventory()
    except GateError as exc:
        # Do not expose arbitrary external evidence paths or raw target data.
        report.add(exc.code, exc.message, severity="error")
    except (UnsafePath, OSError, UnicodeError, ValueError, TypeError, RecursionError):
        report.add("INPUT_ERROR", "Unsafe, malformed or unreadable local input.", severity="error")
    result, code = report.result(help_text)
    if json_output:
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, allow_nan=False))
    elif help_text is not None:
        print(help_text)
    else:
        print(f"WoW offline audit: {result['status']}")
        for item in result["findings"]:
            print(f"{item['severity'].upper()} {item['code']} {item['path']}: {item['message']}")
    return code
