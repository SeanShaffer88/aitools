"""Build compact, deterministic context from selected project sources and saved diagnostics."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path, PurePosixPath
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True

from ctxslice_diagnostics import parse_diagnostics
from ctxslice_ledger import record
from ctxslice_symbols import index_source
from toolbox_run_control import audited_external

VERSION = "1.1.0"
SCAN = 64
MAX_FILE = 128 * 1024
MAX_LOG = 4 * 1024 * 1024
MAX_PATCH = 512 * 1024
SOURCE_EXTS = {".py", ".rs"}
GENERATED = {"target", "node_modules", "dist", "build", "bin", "obj", "coverage",
             "__pycache__", "vendor", "generated", ".venv"}
BINARY = {".exe", ".dll", ".so", ".dylib", ".zip", ".7z", ".png", ".jpg", ".mp4",
          ".pdf", ".ico", ".pdb", ".wasm", ".lock"}
PRIVATE_PARTS = {".git", ".ssh", "secrets", "credentials", ".aws"}
PRIVATE_EXTS = {".pem", ".key", ".p12", ".pfx", ".kdbx"}
LOCKS = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "uv.lock",
         "poetry.lock", "gemfile.lock", "cargo.lock", "composer.lock"}
HUNK = re.compile(r"^@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@.*$", re.M)
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def fail(message):
    raise ValueError(message)


def utf8(data, label):
    if b"\x00" in data:
        fail(f"{label} is not a supported text file")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        fail(f"{label} is not UTF-8 text")


def read_limited(path, limit, label):
    if not stat.S_ISREG(path.stat().st_mode):
        fail(f"{label} must be a regular file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        fail(f"{label} exceeds {limit} bytes")
    return data


def relative_name(name):
    name = name.replace("\\", "/")
    raw = PurePosixPath(name)
    if not name or raw.is_absolute() or any(x in {"", ".", ".."} for x in name.split("/")):
        fail("use a normalized workspace-relative source path")
    if any(part.endswith((".", " ")) or ":" in part for part in raw.parts):
        fail("source path has an invalid component")
    if any(ord(c) < 32 or ord(c) == 127 for c in name):
        fail("source path contains a control character")
    return raw.as_posix()


def path_policy(name, explicit):
    parts = PurePosixPath(name).parts
    folded = [p.casefold() for p in parts]
    base = folded[-1]
    ext = PurePosixPath(base).suffix
    if (set(folded) & PRIVATE_PARTS or base.startswith(".env")
            or base in {"id_rsa", "id_ed25519", ".npmrc", ".pypirc"}
            or ext in PRIVATE_EXTS):
        return "sensitive path excluded"
    if not explicit and (set(folded) & GENERATED or base in LOCKS or ext in BINARY
                         or ".generated." in base or base.endswith(".min.js")):
        return "generated or binary path excluded"
    return None


def git(root, argv, limit):
    exe = shutil.which("git")
    if not exe:
        fail("Git is required for this mode")
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1",
               GIT_ALLOW_PROTOCOL="", GIT_NO_REPLACE_OBJECTS="1")
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_EXTERNAL_DIFF",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
                "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS"):
        env.pop(var, None)
    args = [exe, "--no-pager", "--literal-pathspecs", "-c", "core.fsmonitor=false",
            "-C", str(root), *argv]
    with audited_external(args) as event:
        with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, env=env) as proc:
            rows = []
            reader = threading.Thread(target=lambda: rows.append(proc.stdout.read(limit + 1)),
                                      daemon=True)
            reader.start()
            reader.join(12)
            if reader.is_alive():
                proc.kill()
                reader.join(2)
                fail("Git inspection timed out")
            data = rows[0] if rows else b""
            if len(data) > limit:
                proc.kill()
                fail(f"Git output exceeds {limit} bytes; select fewer paths")
            try:
                rc = proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                fail("Git inspection did not finish")
            event.update(status="finished", exit_code=rc)
            if rc:
                fail(f"Git inspection failed (exit {rc})")
            return data


class Packet:
    def __init__(self, root, args):
        self.root = root
        self.args = args
        self.sources = {}
        self.digests = {}
        self.sizes = {}
        self.notes = []
        self.omitted = Counter()
        self.slices = []
        self.diagnostics = []
        self.symbols = []
        self.revision = None
        self.snapshot = None

    def note(self, text, partial=False):
        if text not in self.notes and len(self.notes) < 8:
            self.notes.append(text)
        if partial:
            self.omitted["unavailable"] += 1

    def rel_from_anchor(self, name):
        try:
            if Path(name).is_absolute():
                name = Path(name).resolve().relative_to(self.root).as_posix()
            return relative_name(name)
        except (OSError, ValueError):
            return None

    def committed_source(self, name):
        entry = git(self.root, ["ls-tree", "--full-tree", "-z", self.revision, "--", name], 8192)
        header, sep, path = entry.partition(b"\t")
        fields = header.split()
        if (not sep or path != name.encode("utf-8") + b"\x00" or len(fields) != 3
                or fields[0] not in (b"100644", b"100755") or fields[1] != b"blob"):
            fail("commit path must name one regular file")
        oid = fields[2].decode("ascii")
        if not full_git_id(oid):
            fail("Git did not return a full blob ID")
        return git(self.root, ["cat-file", "blob", oid], MAX_FILE)

    def source(self, name, *, explicit=False, required=False):
        try:
            name = relative_name(name)
            policy = path_policy(name, explicit)
            if policy:
                fail(policy)
            if name in self.sources:
                return self.sources[name]
            if self.snapshot == "index":
                data = git(self.root, ["show", "--no-ext-diff", "--no-textconv", ":" + name], MAX_FILE)
            elif self.snapshot == "commit":
                data = self.committed_source(name)
            else:
                target = (self.root / name).resolve(strict=True)
                resolved = target.relative_to(self.root).as_posix()
                if path_policy(resolved, explicit):
                    fail("resolved path is excluded")
                data = read_limited(target, MAX_FILE, name)
            text = utf8(data, name)
            record = (text.splitlines(), *index_source(name, text))
            self.sources[name] = record
            self.digests[name] = hashlib.sha256(data).hexdigest()
            self.sizes[name] = len(data)
            return record
        except (OSError, ValueError, RuntimeError):
            if required:
                fail(f"target is missing, excluded, oversized, or not UTF-8: {name}")
            return None

    def add_span(self, name, source, first, last, reason, anchor=None):
        if not source or not source[0]:
            return
        lines = source[0]
        if first < 1 or first > len(lines):
            return
        last = min(last, len(lines))
        if any(s["file"] == name and "code" in s and
               s["start_line"] <= first <= last <= s["end_line"] for s in self.slices):
            return
        if len(self.slices) >= 96:
            self.omitted["slices"] += 1
            return
        self.slices.append({"file": name, "start_line": first, "end_line": last,
                            "reason": reason, "code": "\n".join(lines[first - 1:last]),
                            "_anchor": anchor})

    def at_line(self, name, source, line, reason, prefer_declaration=False):
        if prefer_declaration:
            nodes = [d for d in source[1] if d["start_line"] <= line <= d["end_line"]]
            if nodes:
                node = min(nodes, key=lambda d: d["end_line"] - d["start_line"])
                self.add_span(name, source, node["start_line"], node["end_line"], reason, line)
                return node
        if 1 <= line <= len(source[0]):
            self.add_span(name, source, max(1, line - self.args.pad),
                          line + self.args.pad, reason, line)
        return None

    def record_symbol(self, name, node, reason):
        row = {"file": name, "name": node["name"], "kind": node["kind"],
               "line": node["start_line"], "signature": node["signature"][:240],
               "reason": reason}
        if row not in self.symbols and len(self.symbols) < 64:
            self.symbols.append(row)

    def add_imports(self, name, source, node):
        refs = set(node["refs"])
        for imp in source[2]:
            if refs.intersection(imp["names"]):
                self.add_span(name, source, imp["start_line"], imp["end_line"], "referenced import")

    def neighbor_pool(self, names, tracked):
        selected = set(names)
        workspace = [n for n in tracked if PurePosixPath(n).suffix.lower() in SOURCE_EXTS
                     and not path_policy(n, False) and n not in selected]
        parents = {PurePosixPath(n).parent for n in names}
        workspace.sort(key=lambda n: (PurePosixPath(n).parent not in parents, n))
        if len(workspace) > SCAN:
            self.note(f"neighbor scan capped at {SCAN} additional tracked files", True)
        return list(dict.fromkeys([*names, *workspace[:SCAN]]))

    def neighbors(self, seeds, tracked, hops, callers):
        if not seeds or not hops:
            return
        seed_names = list(dict.fromkeys(n for n, _ in seeds))
        indexed = []
        for name in self.neighbor_pool(seed_names, tracked):
            source = self.source(name, explicit=name in seed_names)
            if source:
                indexed.extend((name, source, node) for node in source[1])
        seen = {(n, d["start_line"]) for n, d in seeds}
        layer = seeds
        for depth in range(1, hops + 1):
            definitions = set().union(*(set(d["refs"]) for _, d in layer))
            targets = {d["name"] for _, d in layer}
            matched = []
            for n, source, d in indexed:
                key = (n, d["start_line"])
                if key in seen:
                    continue
                if d["name"] in definitions:
                    reason = f"possible reference, hop {depth}"
                elif callers and targets.intersection(d["refs"]):
                    reason = f"possible caller or type use, hop {depth}"
                else:
                    continue
                seen.add(key)
                matched.append((n, source, d, reason))
            if len(matched) > 12:
                self.note(f"neighbor expansion capped at 12 matches for hop {depth}", True)
            layer = []
            for n, source, d, reason in matched[:12]:
                self.record_symbol(n, d, reason)
                self.add_span(n, source, d["start_line"], d["end_line"], reason)
                layer.append((n, d))
            if not layer:
                break

    def errors(self, logfile):
        root_file = Path(logfile).resolve(strict=True)
        raw = read_limited(root_file, MAX_LOG, "saved log")
        self.digests["@saved-log"] = hashlib.sha256(raw).hexdigest()
        self.sizes["@saved-log"] = len(raw)
        rows = parse_diagnostics(utf8(raw, "saved log"))
        if not rows:
            self.note("no supported diagnostic recognized")
        if len(rows) > 32:
            self.omitted["diagnostics"] += len(rows) - 32
        for item in rows[:32]:
            row = {k: item.get(k) for k in ("code", "count", "message", "file", "line", "column")}
            row["message"] = str(row["message"])[:400]
            if row["file"]:
                name = self.rel_from_anchor(row["file"])
                row["file"] = name
                if name and path_policy(name, False):
                    row["file"] = None
                    self.note("an excluded diagnostic path has no source span", True)
                elif name and row["line"]:
                    source = self.source(name)
                    if source and 1 <= row["line"] <= len(source[0]):
                        self.at_line(name, source, row["line"], f"diagnostic {row['code'] or 'error'}")
                    else:
                        self.note("a diagnostic source line is outside readable workspace text", True)
                elif not name:
                    self.note("an external diagnostic path was not read", True)
            self.diagnostics.append(row)

    def diff(self):
        ensure_git_root(self.root)
        self.revision = utf8(git(self.root, ["rev-parse", "--verify", "--end-of-options",
                                           self.args.base + "^{commit}"], 256), "Git revision").strip()
        chosen = [relative_name(x) for x in self.args.file]
        for name in chosen:
            if path_policy(name, True):
                fail("an explicitly selected diff path is excluded")
        self.snapshot = "working-selected" if self.args.working else "index"
        if self.args.working and not chosen:
            fail("--working requires one or more explicitly selected --file paths")
        args = ["diff", "--cached", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames"]
        changed = (sorted(set(chosen)) if self.args.working else
                   git_paths(self.root, [*args, "--name-only", "-z", self.revision, "--", *chosen]))
        accepted = [n for n in changed if not path_policy(n, n in chosen)]
        if len(changed) != len(accepted):
            self.note(f"{len(changed) - len(accepted)} excluded or generated paths not read")
        if len(accepted) > SCAN:
            self.omitted["paths"] += len(accepted) - SCAN
        seeds = []
        for name in accepted[:SCAN]:
            try:
                if self.args.working:
                    source = self.source(name, explicit=True)
                    baseline = utf8(git(self.root, ["show", "--no-ext-diff", "--no-textconv",
                                                    self.revision + ":" + name], MAX_FILE), name)
                    if not source and (self.root / name).exists():
                        fail("selected working source cannot be read safely")
                    diff = "\n".join(difflib.unified_diff(baseline.splitlines(),
                        source[0] if source else [], fromfile=name, tofile=name,
                        n=self.args.pad, lineterm=""))
                    raw = diff.encode()
                    if not raw:
                        continue
                else:
                    raw = git(self.root, [*args, f"--unified={self.args.pad}", self.revision, "--", name], MAX_PATCH)
                    diff = utf8(raw, "Git diff")
            except ValueError:
                self.note("a diff exceeded read limits or could not be inspected", True)
                continue
            self.digests["@patch:" + name] = hashlib.sha256(raw).hexdigest()
            self.sizes["@patch:" + name] = len(raw)
            hunks = list(HUNK.finditer(diff))
            if not hunks:
                self.note("a binary or non-text change has no hunk")
                continue
            source = self.source(name, explicit=name in chosen)
            for i, match in enumerate(hunks):
                if len(self.slices) >= 96:
                    self.omitted["slices"] += len(hunks) - i
                    break
                start = int(match[3])
                count = int(match[4]) if match[4] is not None else 1
                final = hunks[i + 1].start() if i + 1 < len(hunks) else len(diff)
                body = diff[match.start():final].rstrip("\n")
                self.slices.append({"file": name, "start_line": start or int(match[1]) or 1,
                                    "end_line": max(start + count - 1, start or int(match[1]) or 1),
                                    "reason": "changed hunk", "diff": body, "_anchor": None})
                # Map actual added lines, not just the first context line.
                line = start
                anchors = []
                for part in body.splitlines()[1:]:
                    if part.startswith("+"):
                        if len(anchors) < 32:
                            anchors.append(line)
                        line += 1
                    elif part.startswith(" "):
                        line += 1
                for anchor in list(dict.fromkeys(anchors or [start]))[:32]:
                    if source and count and anchor > 0:
                        node = self.at_line(name, source, anchor, "enclosing changed declaration", True)
                        if node and (name, node) not in seeds:
                            self.record_symbol(name, node, "changed declaration")
                            self.add_imports(name, source, node)
                            seeds.append((name, node))
        if seeds and self.args.hops:
            self.neighbors(seeds, tracked_paths(self.root), self.args.hops, callers=True)

    def symbol(self):
        if self.args.revision is not None:
            if self.args.hops or not full_git_id(self.args.revision):
                fail("commit symbol mode requires a full commit ID and --hops 0")
            ensure_git_root(self.root)
            oid = utf8(git(self.root, ["rev-parse", "--verify", "--end-of-options",
                                       self.args.revision + "^{commit}"], 256), "commit ID").strip()
            if oid != self.args.revision:
                fail("revision must be the exact commit ID, not a tag object")
            self.revision, self.snapshot = oid, "commit"
        name = relative_name(self.args.file)
        source = self.source(name, explicit=True, required=True)
        matches = [d for d in source[1] if d["name"] == self.args.name]
        if not matches:
            fail("target symbol not found in supported source")
        for node in matches:
            self.record_symbol(name, node, "requested symbol")
            self.add_span(name, source, node["start_line"], node["end_line"], "requested symbol")
            self.add_imports(name, source, node)
        tracked = []
        if self.args.hops:
            try:
                ensure_git_root(self.root)
                tracked = tracked_paths(self.root)
            except ValueError:
                self.note("no Git workspace index; neighbors limited to the target file", True)
        self.neighbors([(name, node) for node in matches], tracked, self.args.hops, callers=False)

    def packet(self):
        if self.args.err:
            self.errors(self.args.err)
        selected = list(dict.fromkeys(relative_name(x) for x in self.args.files.split(",")))
        if len(selected) > 24:
            fail("packet accepts at most 24 named files")
        terms = set(x.casefold() for x in IDENT.findall(self.args.goal))
        for name in selected:
            source = self.source(name, explicit=True, required=True)
            nodes = source[1]
            matches = []
            for node in nodes:
                score = len(terms.intersection(x.casefold() for x in [node["name"], *node["refs"]]))
                if score:
                    matches.append((-score, node["start_line"], node))
            for _, _, node in sorted(matches)[:4]:
                self.record_symbol(name, node, "goal match")
                self.add_span(name, source, node["start_line"], node["end_line"], "goal match")
                self.add_imports(name, source, node)
            if not matches and not any(s["file"] == name for s in self.slices):
                if nodes:
                    node = nodes[0]
                    self.record_symbol(name, node, "first indexed declaration")
                    self.add_span(name, source, node["start_line"], node["end_line"], "first indexed declaration")
                else:
                    self.add_span(name, source, 1, self.args.pad + 1, "opening lines of selected file")


def full_git_id(value):
    return re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value) is not None


def ensure_git_root(root):
    value = utf8(git(root, ["rev-parse", "--show-toplevel"], 8192), "Git root").strip()
    # Git can spell an 8.3 Windows path differently from Python.
    try:
        same_root = Path(value).samefile(root)
    except OSError:
        same_root = False
    if not same_root:
        fail("--root must be the top folder of the Git worktree")


def git_paths(root, argv):
    raw = git(root, argv, 2 * 1024 * 1024)
    out = []
    for piece in raw.split(b"\x00"):
        if not piece:
            continue
        try:
            out.append(relative_name(piece.decode("utf-8")))
        except (UnicodeDecodeError, ValueError):
            continue
    return sorted(set(out))


def tracked_paths(root):
    return git_paths(root, ["ls-files", "-z"])


def render(doc, form):
    for _ in range(5):
        if form == "json":
            body = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
        else:
            rows = [f"# ctxslice: {doc['mode']}",
                    f"Estimated tokens: {doc['estimated_tokens']} / {doc['budget_tokens']}",
                    f"Truncated or partial: {'yes' if doc['truncated'] else 'no'}"]
            if doc.get("goal"):
                rows.extend(["", "Goal:", "    " + doc["goal"]])
            if doc.get("revision"):
                label = "Source revision" if doc["snapshot"] == "commit" else "Base revision"
                rows.append(f"{label}: {doc['revision']} ({doc['snapshot']})")
            for issue in doc["diagnostics"]:
                locus = ":".join(str(issue[x]) for x in ("file", "line", "column") if issue.get(x))
                rows.extend(["", "Diagnostic:", f"    {locus} {issue['code'] or 'error'} x{issue['count']}",
                             "    " + str(issue["message"]).replace("\n", "\n    ")])
            for span in doc["slices"]:
                rows.extend(["", f"Source: {span['file']}:{span['start_line']}-{span['end_line']} ({span['reason']})",
                             *("    " + line for line in span.get("code", span.get("diff", "")).splitlines())])
            for item in doc["symbols"]:
                rows.extend(["", f"Symbol: {item['file']}:{item['line']} ({item['reason']})",
                             "    " + item["signature"].replace("\n", "\n    ")])
            rows.extend("\n" + "Note: " + note for note in doc["notes"])
            if doc["omitted"]:
                rows.extend(["", "Omitted: " + ", ".join(f"{k}={v}" for k, v in doc["omitted"].items())])
            body = "\n".join(rows)
        raw = (body + "\n").encode("utf-8")
        estimate = (len(raw) + 3) // 4
        if estimate == doc["estimated_tokens"]:
            return raw
        doc["estimated_tokens"] = estimate
    raise AssertionError("estimate did not converge")


def smaller(span, length):
    data = dict(span)
    key = "code" if "code" in data else "diff"
    lines = data[key].splitlines()
    if len(lines) <= length:
        return data
    omitted = len(lines) - length
    anchor = data.get("_anchor")
    offset = min(max((anchor - data["start_line"]) - length // 2, 0), omitted) if anchor else 0
    if key == "diff":
        # Never publish a cropped hunk as an apply-ready patch.
        data["reason"] = "changed hunk excerpt (not a patch)"
    else:
        data["start_line"] += offset
        data["end_line"] = data["start_line"] + length - 1
    data[key] = "\n".join([*lines[offset:offset + length], f"[truncated: {omitted} lines omitted]"])
    data["omitted_lines"] = omitted
    return data


def budget(packet):
    args = packet.args
    ceiling = args.budget * 4
    doc = {"schema": 1, "mode": args.mode, "budget_tokens": args.budget, "estimated_tokens": 0,
           "truncated": False, "diagnostics": [], "slices": [], "symbols": [], "notes": [],
           "omitted": {}}
    if getattr(args, "goal", None):
        doc["goal"] = args.goal
    if packet.revision:
        doc["revision"] = packet.revision
        doc["snapshot"] = packet.snapshot
    counts = Counter(packet.omitted)
    pending = Counter(diagnostics=len(packet.diagnostics), slices=len(packet.slices),
                      symbols=len(packet.symbols), notes=len(packet.notes))

    def fits():
        # Reserve space for items we may still have to mark as omitted.
        doc["omitted"] = dict(sorted((counts + pending).items()))
        doc["truncated"] = True
        return len(render(doc, args.format)) <= ceiling

    if not fits() and "goal" in doc:
        del doc["goal"]
        counts["goal"] += 1

    for group in ("diagnostics", "slices", "symbols", "notes"):
        for original in getattr(packet, group):
            pending[group] -= 1
            item = dict(original) if isinstance(original, dict) else original
            if group == "slices":
                item.pop("_anchor", None)
            doc[group].append(item)
            if fits():
                continue
            doc[group].pop()
            if group == "slices":
                key = "code" if "code" in original else "diff"
                initial = len(original[key].splitlines())
                take = min(16, initial // 2)
                while take >= 1:
                    trimmed = smaller(original, take)
                    trimmed.pop("_anchor", None)
                    counts["slice_lines"] += trimmed["omitted_lines"]
                    doc[group].append(trimmed)
                    if fits():
                        break
                    doc[group].pop()
                    counts["slice_lines"] -= trimmed["omitted_lines"]
                    take //= 2
                if take >= 1:
                    continue
            counts[group] += 1

    doc["omitted"] = {k: v for k, v in sorted(counts.items()) if v}
    doc["truncated"] = bool(doc["omitted"])
    raw = render(doc, args.format)
    if len(raw) > ceiling:
        # "false" can shift the byte boundary by one even after reservation.
        doc["omitted"]["budget"] = 1
        doc["truncated"] = True
        for group in ("notes", "symbols", "slices", "diagnostics"):
            while doc[group] and len(render(doc, args.format)) > ceiling:
                doc[group].pop()
                doc["omitted"][group] = doc["omitted"].get(group, 0) + 1
        raw = render(doc, args.format)
    if len(raw) > ceiling:
        fail("budget is too small for the output envelope")
    return raw, 1 if doc["truncated"] else 0


def reparse(path):
    attrs = getattr(path.lstat(), "st_file_attributes", 0)
    return path.is_symlink() or bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def cache(packet, started):
    args = packet.args
    if not args.cache_dir or args.no_cache:
        return budget(packet)
    directory = args.cache_dir.absolute()
    if not directory.is_dir() or any(reparse(p) for p in [directory, *directory.parents]):
        fail("use an existing private cache directory without symlinks or junctions")
    key_data = {"version": VERSION, "root": str(packet.root),
                "options": {k: str(v) for k, v in vars(args).items()
                            if k not in {"cache_dir", "no_cache", "verbose"}},
                "hashes": packet.digests, "notes": packet.notes,
                "omitted": packet.omitted, "revision": packet.revision,
                "symbol_keys": [(x["file"], x["line"], x["name"]) for x in packet.symbols]}
    key = hashlib.sha256(json.dumps(key_data, sort_keys=True).encode()).hexdigest()
    cache_file = directory / (key + ".json")

    def finish(raw, code, hit):
        if args.mode == "errors":
            baseline = packet.sizes.get("@saved-log", 0)
        elif args.mode == "symbol":
            baseline = packet.sizes.get(relative_name(args.file), 0)
        elif args.mode == "packet":
            targets = {relative_name(x) for x in args.files.split(",")}
            baseline = sum(packet.sizes.get(name, 0) for name in targets)
            baseline += packet.sizes.get("@saved-log", 0)
        else:
            baseline = sum(packet.sizes.get(name[7:], size) for name, size in packet.sizes.items()
                           if name.startswith("@patch:"))
        event = {"ts": datetime.now(timezone.utc).isoformat(), "mode": args.mode, "key": key,
                 "cache_hit": hit, "raw_bytes": baseline, "emitted_bytes": len(raw),
                 "raw_tokens": (baseline + 3) // 4, "emitted_tokens": (len(raw) + 3) // 4,
                 "elapsed_ms": round((time.monotonic() - started) * 1000), "model_calls": 0}
        try:
            record(directory, event)
        except (OSError, ValueError):
            if args.verbose:
                print("ctxslice: ledger append unavailable", file=sys.stderr)
        if args.verbose:
            print("ctxslice: cache " + ("hit" if hit else "miss"), file=sys.stderr)
        return raw, code

    try:
        cached = cache_file.exists() and not reparse(cache_file)
    except OSError:
        cached = False
    if cached:
        try:
            entry = json.loads(read_limited(cache_file, args.budget * 8 + 4096, "cache entry"))
            raw = entry["data"].encode()
            if (entry["key"] == key and entry["exit"] in (0, 1)
                    and hashlib.sha256(raw).hexdigest() == entry["sha256"]
                    and len(raw) <= args.budget * 4):
                return finish(raw, entry["exit"], True)
        except (KeyError, TypeError, ValueError, AttributeError, OSError):
            pass
    raw, code = budget(packet)
    entry = {"key": key, "exit": code, "sha256": hashlib.sha256(raw).hexdigest(), "data": raw.decode()}
    temp_path = None
    try:
        fd, name = tempfile.mkstemp(dir=directory, prefix=".ctxslice-", suffix=".tmp")
        temp_path = Path(name)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(entry, stream, ensure_ascii=False)
        os.replace(temp_path, cache_file)
    except OSError:
        if args.verbose:
            print("ctxslice: cache write unavailable", file=sys.stderr)
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
    return finish(raw, code, False)


def bounded(low, high):
    def parse(text):
        value = int(text)
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"must be in {low}..{high}")
        return value
    return parse


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"ctxslice {VERSION}")
    opts = argparse.ArgumentParser(add_help=False)
    opts.add_argument("--root", type=Path, default=Path.cwd(), help="containing project worktree")
    opts.add_argument("--budget", type=bounded(128, 12000), default=4000, metavar="TOKENS")
    opts.add_argument("--format", choices=("json", "md"), default="json")
    opts.add_argument("--pad", type=bounded(0, 20), default=4, metavar="LINES")
    opts.add_argument("--cache-dir", type=Path, help="existing private, opt-in cache directory")
    opts.add_argument("--no-cache", action="store_true")
    opts.add_argument("--verbose", action="store_true", help="report private cache status on stderr")
    sub = parser.add_subparsers(dest="mode", required=True)
    change = sub.add_parser("diff", parents=[opts], help="inspect staged changes, or explicit working files, from a Git base")
    change.add_argument("--base", default="HEAD")
    change.add_argument("--file", action="append", default=[], metavar="PATH")
    change.add_argument("--working", action="store_true", help="compare named files without Git filters")
    change.add_argument("--hops", type=bounded(0, 2), default=1)
    symbol = sub.add_parser("symbol", parents=[opts], help="find one Python or Rust declaration")
    symbol.add_argument("--file", required=True)
    symbol.add_argument("--name", required=True)
    symbol.add_argument("--hops", type=bounded(0, 2), help="default 1; commit mode requires 0")
    symbol.add_argument("--revision", help="full local Git commit ID; read only the named committed file")
    errors = sub.add_parser("errors", parents=[opts], help="read a saved UTF-8 build or test log")
    errors.add_argument("--log", required=True, type=Path)
    combined = sub.add_parser("packet", parents=[opts], help="combine a goal, selected files and a saved log")
    combined.add_argument("--goal", required=True)
    combined.add_argument("--files", required=True, help="comma-separated workspace-relative files")
    combined.add_argument("--err", type=Path)
    args = parser.parse_args(argv)
    started = time.monotonic()
    try:
        root = args.root.resolve(strict=True)
        if not root.is_dir():
            fail("--root must be a project directory")
        if getattr(args, "goal", None) is not None and (
                not args.goal.strip() or len(args.goal.encode()) > 400
                or any(ord(c) < 32 or ord(c) == 127 for c in args.goal)):
            fail("goal must be a single nonempty line of up to 400 UTF-8 bytes")
        if args.mode == "diff" and (len(args.file) > SCAN or len(args.base) > 256):
            fail("select at most 64 paths and one short Git base")
        if args.mode == "symbol" and args.hops is None:
            args.hops = 1 if args.revision is None else 0
        item = Packet(root, args)
        if args.mode == "errors":
            item.errors(args.log)
        else:
            getattr(item, args.mode)()
        raw, code = cache(item, started)
        sys.stdout.buffer.write(raw)
        return code
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ctxslice: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
