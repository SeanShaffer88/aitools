#!/usr/bin/env python3
"""Gamegate: deterministic, local-only, read-only game evidence checks."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_TEXT = 2 * 1024 * 1024
MAX_ENTRIES = 10000
MAX_ARTIFACT_BYTES = 16 * 1024**3
IGNORED = {".git", ".godot", ".import"}
RESERVED = re.compile(r"(?i)^(?:con|prn|aux|nul|conin\$|conout\$|com[1-9\u00b9\u00b2\u00b3]|lpt[1-9\u00b9\u00b2\u00b3])(?:\.|$)")
ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
HASH = re.compile(r"^[0-9a-f]{64}$")
QUOTED = r'"(?:\\.|[^"\\])*"'
HEADER = re.compile(r"^\[([a-z_]+)(?:\s+(.+))?\]$")
REFS = re.compile(r'(?P<ref>\b(?:ExtResource|SubResource)\s*\(\s*(' + QUOTED + r')\s*\))|' + QUOTED + r'|;.*$')


class GateError(Exception):
    def __init__(self, code, message, file=".", line=None):
        self.code, self.message, self.file, self.line = code, message, file, line


class UnsafePath(Exception):
    """A path is not a plain local path under the selected root."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse's default error includes raw argument strings and stderr.
        raise GateError("INVOCATION", "Invalid arguments; see --help.")


class Report:
    def __init__(self):
        self.findings = []
        self.counts = {}
        self.error = False
        self.outcome = None

    def add(self, file, line, code, message, node=None, error=False):
        self.findings.append(
            {"file": file, "line": line, "node": node, "code": code, "message": message}
        )
        self.error |= error

    def finish(self):
        self.findings.sort(key=lambda f: (
            f["file"], f["line"] or 0, f["node"] or "", f["code"], f["message"]
        ))
        status = "error" if self.error else "fail" if self.findings else "pass"
        self.counts["findings"] = len(self.findings)
        result = {"status": status, "counts": self.counts, "findings": self.findings}
        if self.outcome is not None:
            result["outcome"] = self.outcome
        return result, 2 if self.error else 1 if self.findings else 0


def plain_relative(value):
    # One portable path grammar for Windows/Linux. Reject aliases and NTFS ADS.
    if not isinstance(value, str) or not value or len(value) > 1024:
        raise UnsafePath()
    parts = value.split("/")
    if any(
        not p or p in (".", "..") or p.endswith((" ", ".")) or RESERVED.match(p)
        or any(ord(c) < 32 or ord(c) == 127 or c in '\\:<>"|?*' for c in p)
        for p in parts
    ):
        raise UnsafePath()
    return parts


def is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def local_root(value):
    if value.startswith(("//", "\\\\")):
        raise UnsafePath()
    candidate = Path(value)
    if os.name == "nt" and candidate.drive and not candidate.is_absolute():
        raise UnsafePath()
    root = Path(os.path.abspath(value))
    if str(root).startswith(("//", "\\\\")):
        raise UnsafePath()
    if os.name == "nt":
        # GetDriveTypeW is a local volume query; reject mapped remote drives
        # and unknown roots before examining any directory.
        import ctypes
        drive_type = ctypes.windll.kernel32.GetDriveTypeW(root.anchor)
        if drive_type not in (2, 3, 5, 6):
            raise UnsafePath()
    # Validate each ancestor rather than resolving a symlink to its target.
    for part in [*reversed(root.parents), root]:
        info = part.lstat()
        if is_link(info) or not stat.S_ISDIR(info.st_mode):
            raise UnsafePath()
    return root


def checked(root, name):
    parts = plain_relative(name)
    current = root
    for index, part in enumerate(parts):
        current = current / part
        info = current.lstat()
        if is_link(info):
            raise UnsafePath()
        if index < len(parts) - 1:
            if not stat.S_ISDIR(info.st_mode):
                raise UnsafePath()
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise UnsafePath()
    return current, info


def read_regular(root, name, maximum, digest=False):
    file, before = checked(root, name)
    if before.st_size > maximum:
        raise GateError("INPUT_LIMIT", "Input exceeds the documented size limit.", name)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(file, flags)
    with os.fdopen(fd, "rb") as handle:
        opened = os.fstat(handle.fileno())
        if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or not os.path.samestat(before, opened):
            raise UnsafePath()
        if digest:
            sha = hashlib.sha256()
            size = 0
            while chunk := handle.read(1024 * 1024):
                size += len(chunk)
                if size > maximum:
                    raise GateError("INPUT_LIMIT", "Artifact exceeds the documented size limit.", name)
                sha.update(chunk)
            result = size, sha.hexdigest()
        else:
            result = handle.read(maximum + 1)
            if len(result) > maximum:
                raise GateError("INPUT_LIMIT", "Input exceeds the documented size limit.", name)
        after = os.fstat(handle.fileno())
        _, final = checked(root, name)
        if (opened.st_size, opened.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or not os.path.samestat(after, final):
            raise GateError("FILE_CHANGED", "File changed during the check.", name)
    return result


def text_file(root, name):
    try:
        return read_regular(root, name, MAX_TEXT).decode("utf-8-sig")
    except UnicodeError:
        raise GateError("UTF8", "Input is not valid UTF-8.", name) from None


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def reject_constant(_):
    raise ValueError("non-finite number")


def json_file(root, name):
    try:
        return json.loads(text_file(root, name), object_pairs_hook=unique_pairs, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        raise GateError("INVALID_JSON", "Invalid JSON or duplicate object key.", name) from None


def require(ok, file, message):
    if not ok:
        raise GateError("SCHEMA", message, file)


def fields(value, keys):
    return isinstance(value, dict) and set(value) == set(keys.split())


def integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def scene_files(root, report):
    result = []
    todo = [root]
    visited = 0
    while todo:
        directory = todo.pop()
        for entry in sorted(directory.iterdir(), key=lambda p: p.name):
            if entry.name in IGNORED:
                continue
            visited += 1
            if visited > MAX_ENTRIES:
                raise GateError("INPUT_LIMIT", "Project scan exceeds the entry limit.")
            name = entry.relative_to(root).as_posix()
            try:
                plain_relative(name)
            except UnsafePath:
                report.add(".", None, "UNSAFE_PATH", "Project contains a non-portable path.")
                continue
            info = entry.lstat()
            if is_link(info):
                report.add(name, None, "UNSAFE_PATH", "Link or reparse point was not followed.")
            elif stat.S_ISDIR(info.st_mode):
                todo.append(entry)
            elif stat.S_ISREG(info.st_mode):
                if entry.suffix in (".tscn", ".tres"):
                    result.append(name)
            else:
                report.add(name, None, "UNSAFE_PATH", "Special file was not opened.")
    return sorted(result)


def attr_values(raw, file, line):
    # Consume key=value fields including quoted text and balanced
    # constructors, e.g. PackedStringArray("a", "b").
    values = {}
    cursor = 0
    key_pattern = re.compile(r"([A-Za-z_][A-Za-z_0-9]*)=")
    while cursor < len(raw):
        match = key_pattern.match(raw, cursor)
        if match is None or match.group(1) in values:
            raise GateError("SCENE_HEADER", "Malformed or repeated section attribute.", file, line)
        key = match.group(1)
        cursor = match.end()
        start = cursor
        quote = escaped = False
        depth = 0
        while cursor < len(raw):
            ch = raw[cursor]
            if quote:
                if escaped:
                    escaped = False
                elif ch == chr(92):
                    escaped = True
                elif ch == '"':
                    quote = False
            elif ch == '"':
                quote = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth < 0:
                    break
            elif ch.isspace() and depth == 0:
                break
            cursor += 1
        if quote or depth or cursor == start:
            raise GateError("SCENE_HEADER", "Unbalanced or empty section attribute.", file, line)
        value = raw[start:cursor]
        if value.startswith('"'):
            try:
                value = json.loads(value)
            except ValueError:
                raise GateError("SCENE_HEADER", "Invalid quoted section attribute.", file, line) from None
        values[key] = value
        while cursor < len(raw) and raw[cursor].isspace():
            cursor += 1
    return values


def check_scene(root, file, report):
    try:
        lines = text_file(root, file).splitlines()
    except UnsafePath:
        report.add(file, None, "UNSAFE_PATH", "Scene is not a plain local file.")
        return
    ids = {"ext_resource": set(), "sub_resource": set()}
    nodes = set()
    roots = 0
    refs = []
    first = True
    scene = file.endswith(".tscn")
    for line_no, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        # Only complete single-line section headers are in scope. A standalone
        # '[' may open a multiline variant array, not a section.
        if re.match(r"^\[[a-z_]+(?:\s|])", line):
            header = HEADER.fullmatch(line)
            if not header:
                raise GateError("SCENE_HEADER", "Malformed section header.", file, line_no)
            kind, attributes = header.groups()
            attrs = attr_values(attributes or "", file, line_no)
            if first:
                wanted = "gd_scene" if scene else "gd_resource"
                if kind != wanted or attrs.get("format") != "3":
                    raise GateError("SCENE_FORMAT", "Expected Godot 4 text format 3 header.", file, line_no)
            elif kind in ("gd_scene", "gd_resource"):
                report.add(file, line_no, "DUP_HEADER", "Repeated document header.")
            if kind in ids:
                resource_id = attrs.get("id")
                if not resource_id:
                    raise GateError("SCENE_HEADER", "Resource section has no ID.", file, line_no)
                if resource_id in ids[kind]:
                    report.add(file, line_no, "DUP_RESOURCE_ID", "Resource ID is repeated.")
                ids[kind].add(resource_id)
                if kind == "ext_resource":
                    report.counts["external_refs"] += 1
                    path = attrs.get("path", "")
                    try:
                        if not path.startswith("res://"):
                            raise UnsafePath()
                        checked(root, path[6:])
                    except FileNotFoundError:
                        report.add(file, line_no, "MISSING_RESOURCE", "External resource path is missing.")
                    except UnsafePath:
                        report.add(file, line_no, "UNSAFE_RESOURCE", "External path is not a plain project file.")
            elif kind == "node":
                report.counts["nodes"] += 1
                name = attrs.get("name", "")
                parent = attrs.get("parent")
                try:
                    if len(plain_relative(name)) != 1:
                        raise UnsafePath()
                except UnsafePath:
                    raise GateError("SCENE_HEADER", "Node name is invalid.", file, line_no) from None
                if parent is None:
                    roots += 1
                    if roots > 1:
                        report.add(file, line_no, "MULTIPLE_ROOTS", "Scene contains more than one root node.")
                    node = "."
                else:
                    # Parent order and inherited nodes cannot be proved by this
                    # static checker; the exact local declared path is checked.
                    if parent != ".":
                        try:
                            plain_relative(parent)
                        except UnsafePath:
                            report.add(file, line_no, "UNKNOWN_PARENT", "Parent path is not a safe local node path.")
                            continue
                    node = name if parent == "." else parent + "/" + name
                    if parent not in nodes:
                        report.add(file, line_no, "UNKNOWN_PARENT", "Parent is not a previously declared local node.", node)
                if node in nodes:
                    report.add(file, line_no, "DUP_NODE_PATH", "Node path is repeated.", node)
                nodes.add(node)
        elif first:
            raise GateError("SCENE_FORMAT", "Missing Godot text document header.", file, line_no)
        first = False
        # Match only resource calls outside strings and semicolon comments.
        for match in REFS.finditer(line):
            if match.group("ref") is not None:
                category = "ext_resource" if match.group("ref").startswith("ExtResource") else "sub_resource"
                try:
                    refs.append((line_no, category, json.loads(match.group(2))))
                except ValueError:
                    raise GateError("SCENE_HEADER", "Invalid quoted resource ID.", file, line_no) from None
    if first:
        raise GateError("SCENE_FORMAT", "Empty Godot text document.", file)
    if scene and roots == 0:
        report.add(file, None, "NO_ROOT", "Scene contains no local root node.")
    for line_no, kind, resource_id in refs:
        if resource_id not in ids[kind]:
            report.add(file, line_no, "UNKNOWN_RESOURCE_ID", "Resource call references an undeclared ID.")


def check_scenes(args, report):
    root = local_root(args.root)
    report.counts.update(files=0, nodes=0, external_refs=0)
    # Require a valid project marker. It is not executed or parsed.
    try:
        checked(root, "project.godot")
    except (FileNotFoundError, UnsafePath):
        raise GateError("PROJECT_ROOT", "Expected a plain project.godot file at the project root.") from None
    names = scene_files(root, report)
    if not names:
        report.add(".", None, "NO_SCENES", "No textual scene or resource files found.")
    for name in names:
        report.counts["files"] += 1
        try:
            check_scene(root, name, report)
        except GateError as exc:
            report.add(exc.file, exc.line, exc.code, exc.message, error=True)
        except OSError:
            report.add(name, None, "IO", "Cannot read the project file.", error=True)


def verify_build(args, report):
    root = local_root(args.root)
    name = args.manifest
    plain_relative(name)
    manifest = json_file(root, name)
    require(fields(manifest, "schema artifacts") and type(manifest["schema"]) is int and manifest["schema"] == 1,
            name, "Expected schema 1 build manifest.")
    rows = manifest["artifacts"]
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_ENTRIES, name, "Artifact list must be nonempty and bounded.")
    seen = set()
    report.counts.update(artifacts=len(rows), verified=0)
    for row in rows:
        require(fields(row, "path size sha256") and isinstance(row["path"], str)
                and integer(row["size"], 0, MAX_ARTIFACT_BYTES)
                and isinstance(row["sha256"], str) and HASH.fullmatch(row["sha256"]),
                name, "Expected artifact path, bounded integer size and lowercase SHA256.")
        path = row["path"]
        try:
            plain_relative(path)
        except UnsafePath:
            # Never reflect a raw rejected path or a sensitive absolute input.
            report.add(name, None, "UNSAFE_ARTIFACT", "Artifact path is not a safe portable relative path.")
            continue
        key = path.casefold()
        if key == name.casefold():
            report.add(path, None, "UNSAFE_ARTIFACT", "Manifest cannot list itself.")
            continue
        if key in seen:
            report.add(path, None, "DUP_ARTIFACT", "Artifact path occurs more than once (case-insensitive).")
            continue
        seen.add(key)
        try:
            size, sha = read_regular(root, path, MAX_ARTIFACT_BYTES, digest=True)
        except FileNotFoundError:
            report.add(path, None, "MISSING_ARTIFACT", "Artifact file does not exist.")
            continue
        except UnsafePath:
            report.add(path, None, "UNSAFE_ARTIFACT", "Artifact is a link, reparse point, hardlink or special file.")
            continue
        except OSError:
            report.add(path, None, "IO", "Cannot read artifact.", error=True)
            continue
        if size != row["size"]:
            report.add(path, None, "SIZE_MISMATCH", "Artifact size differs from manifest.")
        if sha != row["sha256"]:
            report.add(path, None, "HASH_MISMATCH", "Artifact SHA256 differs from manifest.")
        if size == row["size"] and sha == row["sha256"]:
            report.counts["verified"] += 1


def sim_combat(args, report):
    root = local_root(args.root)
    name = args.fixture
    plain_relative(name)
    data = json_file(root, name)
    require(fields(data, "schema max_rounds actors expected") and type(data["schema"]) is int and data["schema"] == 1,
            name, "Expected schema 1 combat fixture.")
    require(integer(data["max_rounds"], 1, 1000), name, "max_rounds must be 1..1000.")
    rows = data["actors"]
    expected = data["expected"]
    require(isinstance(rows, list) and 2 <= len(rows) <= 64, name, "Expected 2..64 actors.")
    require(fields(expected, "winner rounds remaining_hp") and expected["winner"] in ("A", "B", "draw")
            and integer(expected["rounds"], 0, 1000) and isinstance(expected["remaining_hp"], dict),
            name, "Expected winner, rounds and remaining_hp mapping.")
    actors = {}
    for row in rows:
        require(fields(row, "id team hp power guard speed") and isinstance(row["id"], str) and ID.fullmatch(row["id"])
                and row["id"] not in actors and row["team"] in ("A", "B")
                and all(integer(row[k], 1 if k == "hp" else 0, 1000000) for k in ("hp", "power", "guard", "speed")),
                name, "Invalid actor fields or repeated actor ID.")
        actors[row["id"]] = dict(row)
    require({a["team"] for a in actors.values()} == {"A", "B"}, name, "Both teams need actors.")
    require(set(expected["remaining_hp"]) == set(actors) and all(integer(v, 0, 1000000) for v in expected["remaining_hp"].values()),
            name, "Expected remaining_hp must name every actor with bounded integers.")
    initial_hp = {k: a["hp"] for k, a in actors.items()}
    turns = sorted(actors, key=lambda k: (-actors[k]["speed"], k))
    rounds = actions = 0

    def living_teams():
        return {a["team"] for a in actors.values() if a["hp"] > 0}

    while rounds < data["max_rounds"] and len(living_teams()) == 2:
        rounds += 1
        for key in turns:
            actor = actors[key]
            if actor["hp"] == 0:
                continue
            opponents = [a for a in actors.values() if a["team"] != actor["team"] and a["hp"] > 0]
            if not opponents:
                break
            target = min(opponents, key=lambda a: (a["hp"], a["id"]))
            target["hp"] = max(0, target["hp"] - max(1, actor["power"] - target["guard"]))
            actions += 1
    alive = living_teams()
    winner = next(iter(alive)) if len(alive) == 1 else "draw"
    remaining = {k: a["hp"] for k, a in actors.items()}
    report.counts.update(actors=len(actors), rounds=rounds, actions=actions, living=sum(v > 0 for v in remaining.values()))
    report.outcome = {"winner": winner, "rounds": rounds, "remaining_hp": remaining}
    if any(not 0 <= value <= initial_hp[k] for k, value in remaining.items()) or actions > rounds * len(actors):
        report.add(name, None, "SIM_INVARIANT", "Bounded HP or action invariant failed.")
    if winner != expected["winner"]:
        report.add(name, None, "EXPECTED_WINNER", "Fixture winner differed from expected outcome.")
    if rounds != expected["rounds"]:
        report.add(name, None, "EXPECTED_ROUNDS", "Fixture round count differed from expected outcome.")
    if remaining != expected["remaining_hp"]:
        report.add(name, None, "EXPECTED_HP", "Fixture remaining HP differed from expected outcome.")


def parser_for_cli():
    parser = Parser(prog="gamegate", description=__doc__, allow_abbrev=False)
    subs = parser.add_subparsers(dest="command", required=True)
    for command, handler, help_text, extra in (
        ("check-scenes", check_scenes, "Check Godot 4 textual project references and hierarchy", None),
        ("sim-combat", sim_combat, "Run synthetic deterministic numeric combat fixture", "fixture"),
        ("verify-build", verify_build, "Verify listed local build artifact sizes and hashes", "manifest"),
    ):
        sub = subs.add_parser(command, help=help_text, allow_abbrev=False)
        sub.add_argument("--root", required=True, help="Explicit local directory root")
        if extra:
            sub.add_argument("--" + extra, required=True, help="Safe path relative to root")
        sub.set_defaults(handler=handler)
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    machine = "--json" in argv
    report = Report()
    args = [a for a in argv if a != "--json"]
    parser = parser_for_cli()
    help_text = None
    try:
        if machine and any(a in ("-h", "--help") for a in args):
            # No argparse stdout; even help is a single machine envelope.
            if args not in (["--help"], ["-h"]) and not (
                len(args) == 2 and args[0] in ("check-scenes", "sim-combat", "verify-build") and args[1] in ("-h", "--help")
            ):
                raise GateError("INVOCATION", "Invalid arguments; see --help.")
            help_text = parser.format_help()
        else:
            parsed = parser.parse_args(args)
            parsed.handler(parsed, report)
    except GateError as exc:
        report.add(exc.file, exc.line, exc.code, exc.message, error=True)
    except UnsafePath:
        report.add(".", None, "UNSAFE_INPUT", "Root or input path is not a plain local path.", error=True)
    except (OSError, ValueError, RecursionError, UnicodeError):
        report.add(".", None, "IO", "Cannot read or decode the requested local input.", error=True)
    result, code = report.finish()
    if machine:
        if help_text is not None:
            result["help"] = help_text
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, separators=(",", ":")))
    else:
        print(f"gamegate: {result['status']} ({len(report.findings)} findings)")
        for field, value in sorted(report.counts.items()):
            print(f"  {field}: {value}")
        if report.outcome is not None:
            print("  outcome: " + json.dumps(report.outcome, ensure_ascii=True, sort_keys=True))
        for finding in result["findings"]:
            line = f":{finding['line']}" if finding["line"] else ""
            print(f"{finding['file']}{line} [{finding['code']}] {finding['message']}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
