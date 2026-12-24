#!/usr/bin/env python3
"""Compose a bounded local agent onboarding packet from explicitly reviewed evidence."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import threading

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "godot")]
try:
    from gamegate import (GateError, UnsafePath, fields, integer, local_root,
                          plain_relative, read_regular, require, unique_pairs, reject_constant)
    from opsforge import parse_diff, Report, Parser
except (ImportError, OSError, SyntaxError):
    print('{"counts":{"findings":1},"findings":[{"code":"TOOL_DEPENDENCY","path":".","line":null,"rule":null,"message":"Reviewed sibling tool unavailable."}],"ok":false}' if "--json" in sys.argv else "agent-handoff: reviewed sibling tool unavailable.")
    raise SystemExit(2)

REQUEST_LIMIT = 64 * 1024
TEXT_LIMIT = 64 * 1024
CONTEXT_LIMIT = 48 * 1024
DIFF_LIMIT = 128 * 1024
OUTPUT_LIMIT = 256 * 1024
TOTAL_READ_LIMIT = 64 * 1024 * 1024
ARTIFACT_LIMIT = 16 * 1024 * 1024
MAX_SELECTED = 24
MAX_RULES = 32
MAX_GATES = 12
MAX_ARTIFACTS = 16
OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
SHA = re.compile(r"[0-9a-f]{64}")
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
PRIVATE = {".git", ".ssh", ".aws", ".gnupg", ".azure", ".kube", ".config", "credentials",
           "credential", "secrets", "secret", "tokens", "token", "passwords", "password"}
PRIVATE_EXT = {".pem", ".key", ".p12", ".pfx", ".kdbx", ".ppk"}
PRIVATE_NAMES = {".npmrc", ".pypirc", ".netrc", "_netrc", "id_rsa", "id_ed25519",
                 "credentials.json", "secrets.json", "token.json", "tokens.json", "password.txt"}


def allowed_path(value):
    parts = plain_relative(value)
    folded = [p.casefold() for p in parts]
    if (any(p in PRIVATE or p.startswith(".env") or p in PRIVATE_NAMES
            or PurePosixPath(p).stem in PRIVATE or PurePosixPath(p).suffix in PRIVATE_EXT for p in folded)):
        raise GateError("PRIVATE_PATH", "A sensitive path was refused before reading.")
    return value


def is_oid(value):
    return isinstance(value, str) and OID.fullmatch(value) is not None and any(c != "0" for c in value)


def is_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def object_schema(value, names):
    require(fields(value, names), ".", "Unexpected fields in versioned input.")


def bounded_list(value, maximum, minimum=0):
    require(isinstance(value, list) and minimum <= len(value) <= maximum, ".", "Unexpected list size.")


def printable(value, maximum, allow_empty=False):
    require(isinstance(value, str) and (allow_empty or bool(value.strip())) and
            len(value) <= maximum and all(c in "\n\r\t" or c.isprintable() for c in value),
            ".", "Expected bounded printable text.")


def decode_json(raw):
    try:
        result = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_pairs,
                            parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise GateError("INVALID_JSON", "Invalid UTF-8 JSON or duplicate object key.") from None
    return result


def json_bytes(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class Reads:
    """Keep a global byte allowance across evidence and checkout reads."""
    def __init__(self):
        self.total = 0

    def get(self, root, name, maximum):
        name = allowed_path(name)
        if self.total >= TOTAL_READ_LIMIT:
            raise GateError("INPUT_LIMIT", "Combined local evidence exceeds its byte allowance.")
        content = read_regular(root, name, min(maximum, TOTAL_READ_LIMIT - self.total))
        self.total += len(content)
        return content

    def pinned(self, root, descriptor, maximum, report, label):
        object_schema(descriptor, "path sha256")
        name = allowed_path(descriptor["path"])
        require(is_sha(descriptor["sha256"]), ".", "Expected a full lowercase SHA-256.")
        try:
            raw = self.get(root, name, maximum)
        except FileNotFoundError:
            report.add("EVIDENCE_MISSING", name, f"{label} is missing.")
            return None, {"path": name, "state": "missing"}
        actual = digest(raw)
        state = "bytes-match" if actual == descriptor["sha256"] else "hash-mismatch"
        result = {"path": name, "sha256": actual, "bytes": len(raw), "state": state}
        if state != "bytes-match":
            report.add("EVIDENCE_MISMATCH", name, f"{label} does not match its reviewed byte hash.")
            return None, result
        return raw, result


class LocalGit:
    """Only fixed metadata commands. Never inspect worktree status through Git."""
    def __init__(self, root, evidence):
        self.root = root
        binary = "git.exe" if os.name == "nt" else "git"
        for entry in os.get_exec_path():
            folder = Path(entry.strip('"'))
            if not folder.is_absolute() or str(folder).startswith(("//", "\\\\")):
                continue
            try:
                # Check the volume before probing an executable on it.
                folder = local_root(str(folder))
                if folder.is_relative_to(root) or folder.is_relative_to(evidence):
                    continue
                probe = (folder / binary).resolve(strict=True)
                if not probe.is_relative_to(root) and not probe.is_relative_to(evidence) and probe.is_file() and os.access(probe, os.X_OK):
                    self.exe = probe
                    break
            except (OSError, UnsafePath, ValueError, RuntimeError):
                continue
        else:
            raise GateError("GIT_MISSING", "Trusted Git executable outside both selected data folders is required.")
        prefix = self._call(["rev-parse", "--show-prefix"], 4096)
        if prefix.strip() or self._call(["rev-parse", "--is-inside-work-tree"], 256).strip() != b"true":
            raise GateError("GIT_ROOT", "Select the checkout root, not a nested directory.")

    def _call(self, args, limit):
        env = {k: os.environ[k] for k in ("SystemRoot", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR",
                                          "HOME", "USERPROFILE", "LOCALAPPDATA") if k in os.environ}
        env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1",
                   GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_PROTOCOL_FROM_USER="0",
                   GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        command = [str(self.exe), "--no-pager", "--literal-pathspecs", "-C", str(self.root),
                   "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull,
                   "-c", "core.untrackedCache=false", "-c", "maintenance.auto=false",
                   "-c", "gc.auto=0", *args]
        with subprocess.Popen(command, cwd=self.exe.parent, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            assert proc.stdout is not None
            output = []
            def drain():
                try:
                    output.append(proc.stdout.read(limit + 1))
                except OSError:
                    pass
            reader = threading.Thread(target=drain, daemon=True)
            reader.start()
            reader.join(8)
            if reader.is_alive():
                proc.kill()
                reader.join(2)
                raise GateError("GIT_TIMEOUT", "Local Git metadata did not answer within its time limit.")
            if not output or len(output[0]) > limit:
                proc.kill()
                raise GateError("GIT_LIMIT", "Local Git metadata exceeds the bounded response.")
            try:
                result = proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise GateError("GIT_TIMEOUT", "Local Git metadata did not finish.") from None
            if result:
                raise GateError("GIT_METADATA", "Cannot read expected local Git metadata.")
            return output[0]

    def oid(self, reference):
        # Only literals HEAD/HEAD^{tree} or validated full commit ID.
        data = self._call(["rev-parse", "--verify", "--end-of-options", reference], 256)
        value = data.decode("ascii").strip()
        if not is_oid(value):
            raise GateError("GIT_METADATA", "Git returned an invalid object identity.")
        return value

    def index_bytes(self, oid):
        if not is_oid(oid):
            raise GateError("GIT_METADATA", "Invalid index blob identity.")
        return self._call(["cat-file", "blob", oid], DIFF_LIMIT)

    def index(self, name):
        data = self._call(["ls-files", "--stage", "-z", "--", name], 8192)
        if not data:
            return None, None
        records = data.rstrip(b"\0").split(b"\0")
        if len(records) != 1:
            return None, "conflicted"
        meta, _, actual = records[0].partition(b"\t")
        parts = meta.decode("ascii").split(" ")
        if len(parts) != 3 or actual.decode("utf-8") != name:
            raise GateError("GIT_METADATA", "Unexpected local index record.")
        mode, blob, stage = parts
        if mode not in ("100644", "100755") or stage != "0" or not is_oid(blob):
            return None, "unsupported"
        return blob, mode


def scope_data(value):
    object_schema(value, "base head tree mode selected")
    require(all(is_oid(value[k]) for k in ("base", "head", "tree")) and
            value["mode"] in ("index", "working-selected"), ".", "Invalid source identity or snapshot mode.")
    bounded_list(value["selected"], MAX_SELECTED, 1)
    rows = []
    for row in value["selected"]:
        object_schema(row, "path index_oid index_sha256 working_sha256")
        name = allowed_path(row["path"])
        require(is_oid(row["index_oid"]) and is_sha(row["index_sha256"]) and is_sha(row["working_sha256"]), ".",
                "Existing selected files require reviewed index and working-file identities.")
        rows.append({"path": name, "index_oid": row["index_oid"], "index_sha256": row["index_sha256"], "working_sha256": row["working_sha256"]})
    require(len({r["path"].casefold() for r in rows}) == len(rows), ".", "Duplicate selected source.")
    return {**value, "selected": sorted(rows, key=lambda r: r["path"])}


def observe_scope(scope, git, root, reader, report):
    # Metadata and selected-file observations only; no full-worktree status.
    head, tree = git.oid("HEAD^{commit}"), git.oid("HEAD^{tree}")
    if git.oid(scope["base"] + "^{commit}") != scope["base"]:
        report.add("BASE_MISMATCH", message="Expected base is not the exact local commit.")
    if (head, tree) != (scope["head"], scope["tree"]):
        report.add("HEAD_STALE", message="Current HEAD or tree differs from the reviewed source identity.")
    result, selected_text = [], {}
    for row in scope["selected"]:
        name = row["path"]
        blob, mode = git.index(name)
        index_raw = git.index_bytes(blob) if blob else None
        index_sha = digest(index_raw) if index_raw is not None else None
        if blob != row["index_oid"] or index_sha != row["index_sha256"]:
            report.add("INDEX_STALE", name, "Selected index object or its raw bytes differ or are unavailable.")
        try:
            working_raw = reader.get(root, name, DIFF_LIMIT)
            sha = digest(working_raw)
        except FileNotFoundError:
            working_raw, sha = None, None
        if sha != row["working_sha256"]:
            report.add("WORKING_STALE", name, "Selected working bytes differ or are unavailable.")
        match = blob == row["index_oid"] and index_sha == row["index_sha256"] and sha == row["working_sha256"]
        if match:
            selected_raw = index_raw if scope["mode"] == "index" else working_raw
            assert selected_raw is not None
            if b"\0" in selected_raw:
                raise GateError("SELECTED_TEXT", "Selected source is not supported UTF-8 text.", name)
            selected_text[name] = selected_raw.decode("utf-8-sig").splitlines()
        result.append({"path": name, "index_oid": blob, "index_sha256": index_sha, "mode": mode, "working_sha256": sha,
                       "match": match})
    if (git.oid("HEAD^{commit}"), git.oid("HEAD^{tree}")) != (head, tree):
        report.add("HEAD_CHANGED", message="HEAD changed during packet assembly.")
    return {"expected": scope, "observed": {"head": head, "tree": tree, "selected": result},
            "selection_sha256": digest(json_bytes(scope)), "full_worktree": "not-inspected",
            "reconstructable": False}, selected_text


def state_summary(raw, scope, report):
    if raw is None:
        return None
    value = decode_json(raw)
    require(isinstance(value, dict) and "head" in value and "changes" in value,
            ".", "Expected a saved ProjectDesk resume JSON summary.")
    changes = value["changes"]
    object_schema(changes, "clean staged unstaged untracked_entries conflicted")
    require(type(changes["clean"]) is bool and all(integer(changes[k], 0, 1000000) for k in
            ("staged", "unstaged", "untracked_entries", "conflicted")), ".", "Invalid saved change counts.")
    require(changes["clean"] == (not any(changes[k] for k in
            ("staged", "unstaged", "untracked_entries", "conflicted"))), ".", "Inconsistent reported status.")
    require(is_oid(value["head"]), ".", "Saved status must include an exact HEAD.")
    stale = value["head"] != scope["head"]
    if stale:
        report.add("STATUS_STALE", message="Saved ProjectDesk summary refers to a different HEAD.")
    if (changes["untracked_entries"] or changes["conflicted"] or
            changes["staged"] > len(scope["selected"]) or changes["unstaged"] > len(scope["selected"])):
        report.add("STATUS_INCOMPLETE", message="Saved state reports untracked, conflicted or extra changed entries; selection is not complete.")
    if changes["clean"] and scope["base"] == scope["head"]:
        report.add("STATUS_CONTRADICTORY", message="Saved clean status conflicts with the required selected diff against HEAD.")
    # Do not carry forward 'clean' as a current fact.
    return {"reported_head": value["head"], "reported_counts": {k: v for k, v in changes.items() if k != "clean"},
            "reported_clean": changes["clean"], "state": "stale" if stale else "reported-only"}


def rule_candidates(root, paths):
    names = set()
    for name in paths:
        parts = plain_relative(name)
        for i in range(len(parts)):
            candidate = "/".join(parts[:i] + ["AGENTS.md"])
            # Metadata check only; no recursive discovery. Selected ordinary
            # files were already guarded, so their ancestors are known local.
            p = root.joinpath(*plain_relative(candidate))
            try:
                p.lstat()
                names.add(candidate)
            except FileNotFoundError:
                pass
    return names


def rules_packet(reader, root, descriptors, paths, report):
    bounded_list(descriptors, MAX_RULES)
    candidates = rule_candidates(root, paths)
    names, output = set(), []
    for descriptor in descriptors:
        object_schema(descriptor, "path sha256")
        name = allowed_path(descriptor["path"])
        require(name.casefold() not in {n.casefold() for n in names} and PurePosixPath(name).name == "AGENTS.md", ".", "Duplicate or non-AGENTS rule input.")
        names.add(name)
        parent = PurePosixPath(name).parent
        require(any(PurePosixPath(path).is_relative_to(parent) for path in paths),
                ".", "AGENTS rule is not an ancestor of a selected source.")
        raw, evidence = reader.pinned(root, descriptor, TEXT_LIMIT, report, "AGENTS rule")
        if raw is not None:
            content = raw.decode("utf-8-sig")
            printable(content, TEXT_LIMIT, allow_empty=True)
            evidence["text"] = content
        output.append(evidence)
    if not candidates:
        report.add("RULES_UNKNOWN", message="No selected-source ancestor AGENTS.md was found; external instructions are not inspected.")
    for omitted in sorted(candidates - names):
        report.add("RULE_OMITTED", omitted, "An ancestor AGENTS.md exists but was not selected.")
    return sorted(output, key=lambda r: r["path"])


def context_packet(raw, scope, paths, selected_text, added_by_path, report):
    if raw is None:
        return None
    packet = decode_json(raw)
    expected = "schema mode budget_tokens estimated_tokens truncated diagnostics slices symbols notes omitted revision snapshot"
    object_schema(packet, expected)
    require(packet["schema"] == 1 and type(packet["schema"]) is int and packet["mode"] == "diff"
            and integer(packet["budget_tokens"], 128, 12000) and integer(packet["estimated_tokens"], 0, packet["budget_tokens"])
            and type(packet["truncated"]) is bool and is_oid(packet["revision"])
            and packet["snapshot"] in ("index", "working-selected"), ".", "Expected a bounded ctxslice diff packet.")
    require(len(raw) <= packet["budget_tokens"] * 4, ".", "Context exceeds its stated byte budget.")
    require(packet["diagnostics"] == [], ".", "Diff context must not import diagnostic paths.")
    bounded_list(packet["slices"], 96)
    bounded_list(packet["symbols"], 64)
    bounded_list(packet["notes"], 8)
    require(isinstance(packet["omitted"], dict) and len(packet["omitted"]) <= 32 and
            all(isinstance(k, str) and IDENT.fullmatch(k) and integer(v, 1, 1000000) for k, v in packet["omitted"].items()),
            ".", "Invalid context omission counts.")
    if packet["revision"] != scope["base"] or packet["snapshot"] != scope["mode"]:
        report.add("CONTEXT_STALE", message="Ctxslice revision or snapshot mode differs.")
    if packet["truncated"] or packet["omitted"] or packet["notes"]:
        report.add("CONTEXT_INCOMPLETE", message="Ctxslice reports truncation, omissions or notes; review before handoff.")
    covered = set()
    for row in packet["slices"]:
        require(isinstance(row, dict), ".", "Invalid context slice.")
        content_keys = set(row) & {"code", "diff"}
        require(len(content_keys) == 1 and set(row) - content_keys in (
            {"file", "start_line", "end_line", "reason"},
            {"file", "start_line", "end_line", "reason", "omitted_lines"}), ".", "Unexpected slice fields.")
        name = allowed_path(row["file"])
        require(name in paths and integer(row["start_line"], 1, 10**9) and
                integer(row["end_line"], row["start_line"], 10**9), ".", "Unselected or invalid context slice.")
        printable(row["reason"], 256)
        printable(row[next(iter(content_keys))], CONTEXT_LIMIT, allow_empty=True)
        if "omitted_lines" in row:
            require(integer(row["omitted_lines"], 1, 10**9), ".", "Invalid omitted-line count.")
            report.add("CONTEXT_INCOMPLETE", name, "A context slice omits lines.")
        if "diff" in row:
            covered.add(name)
            if "omitted_lines" in row:
                continue
            # Compare excerpt additions with the reviewed canonical patch
            # and observed selected target lines; no patch is applied.
            lines = row["diff"].splitlines()
            hunk = re.match(r"^@@ -[0-9]+(?:,[0-9]+)? \+([0-9]+)(?:,[0-9]+)? @@(?: .*)?$", lines[0]) if lines else None
            require(hunk is not None, ".", "Context diff excerpt has no canonical hunk header.")
            pos = int(hunk.group(1))
            for line in lines[1:]:
                if line.startswith("+"):
                    if name in added_by_path and (pos, line[1:]) not in added_by_path[name]:
                        report.add("CONTEXT_DIFF_MISMATCH", name, "Context addition differs from the saved canonical diff.")
                        break
                    pos += 1
                elif line.startswith(" "):
                    pos += 1
                elif line.startswith("-") or line == r"\ No newline at end of file":
                    continue
                else:
                    require("omitted_lines" in row, ".", "Unexpected context diff line.")
        elif name in selected_text and "omitted_lines" not in row:
            observed = "\n".join(selected_text[name][row["start_line"] - 1:row["end_line"]])
            if row["code"] != observed:
                report.add("CONTEXT_SOURCE_MISMATCH", name, "Context excerpt differs from selected source bytes.")
    for row in packet["symbols"]:
        object_schema(row, "file name kind line signature reason")
        require(allowed_path(row["file"]) in paths and integer(row["line"], 1, 10**9),
                ".", "Unselected or invalid context symbol.")
        for k in ("name", "kind", "signature", "reason"):
            printable(row[k], 256, allow_empty=True)
    for note in packet["notes"]:
        printable(note, 512)
    for name in sorted(paths - covered):
        report.add("CONTEXT_SCOPE", name, "No context diff excerpt for selected source.")
    return packet


def load_gate_view():
    # V1 does not need the new dependency. V2 consumes the same already
    # bounded bytes and envelope validator as Failure Brief, never a subprocess.
    path = HERE / "failure-brief.py"
    try:
        spec = importlib.util.spec_from_file_location("_handoff_gate_view", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if not callable(getattr(module, "gate_view_bytes", None)):
            raise ImportError()
        return module
    except (OSError, ImportError, SyntaxError, AttributeError):
        raise GateError("TOOL_DEPENDENCY", "Reviewed saved-gate validator is unavailable.") from None


def reviewed_execution(execution):
    object_schema(execution, "owner instance kind definition_sha256 environment_sha256 "
                  "input_sha256 subject_sha256 original_exit stdout stderr")
    require(all(isinstance(execution[key], str) and IDENT.fullmatch(execution[key])
                for key in ("owner", "instance"))
            and execution["kind"] in ("softgate", "gamegate", "opsforge")
            and all(is_sha(execution[key]) for key in ("definition_sha256", "environment_sha256",
                                                        "input_sha256", "subject_sha256"))
            and type(execution["original_exit"]) is int and execution["original_exit"] in (0, 1, 2),
            ".", "Invalid reviewed known-gate execution identity.")
    for key in ("stdout", "stderr"):
        object_schema(execution[key], "path sha256")
        allowed_path(execution[key]["path"])
        require(is_sha(execution[key]["sha256"]), ".", "Invalid reviewed stream digest.")
    require(execution["stdout"]["path"].casefold() != execution["stderr"]["path"].casefold(),
            ".", "Raw stdout and stderr must be distinct files.")
    return execution


def checked_execution(reader, evidence_root, expected, receipt, result, report, view):
    reviewed_execution(receipt["execution"])
    if expected != receipt["execution"]:
        report.add("GATE_EXECUTION_MISMATCH", result["receipt"]["path"],
                   "Reported owner, identity, exit or stream descriptor differs from reviewed request.")
        return
    result["execution"] = dict(expected)
    stdout, out = reader.pinned(evidence_root, expected["stdout"], ARTIFACT_LIMIT, report, "Raw gate stdout")
    _, err = reader.pinned(evidence_root, expected["stderr"], ARTIFACT_LIMIT, report, "Raw gate stderr")
    result["execution"]["stdout"] = out
    result["execution"]["stderr"] = err
    if stdout is None or err["state"] != "bytes-match":
        return
    try:
        bounded = json.loads(view.gate_view_bytes(stdout, expected["kind"], expected["original_exit"],
                                                   expected["stdout"]["sha256"], receipt["head"]))
    except view.Invalid:
        report.add("GATE_REPORT_INVALID", out["path"],
                   "Raw gate report does not validate against its reviewed original exit.")
        return
    status = {0: "pass", 1: "fail", 2: "error"}[expected["original_exit"]]
    if receipt["status"] != status:
        report.add("GATE_EXIT_MISMATCH", out["path"],
                   "Reported gate status differs from the reviewed original exit.")
    result["execution"]["reported_findings"] = bounded["findings_total"]
    result["execution"]["report_state"] = "validated-envelope"
    if expected["original_exit"] != 0:
        report.add("GATE_NOT_PASS", out["path"], "Reviewed original gate exit is nonzero.")


def gates_packet(reader, evidence_root, descriptors, scope, selection_sha, report, version=1):
    bounded_list(descriptors, MAX_GATES, 1)
    output, ids, executions = [], set(), set()
    view = load_gate_view() if version == 2 else None
    for entry in descriptors:
        object_schema(entry, "id receipt execution" if version == 2 else "id receipt")
        name = entry["id"]
        require(isinstance(name, str) and IDENT.fullmatch(name) and name not in ids,
                ".", "Invalid or repeated gate identifier.")
        ids.add(name)
        expected = None
        if version == 2:
            expected = reviewed_execution(entry["execution"])
            identity = (scope["head"], scope["tree"], selection_sha, expected["kind"],
                        expected["definition_sha256"], expected["environment_sha256"],
                        expected["input_sha256"], expected["subject_sha256"], expected["instance"])
            require(identity not in executions, ".", "Repeated reviewed execution identity.")
            executions.add(identity)
        raw, proof = reader.pinned(evidence_root, entry["receipt"], REQUEST_LIMIT, report, "Gate receipt")
        result = {"id": name, "receipt": proof, "reported_status": "unknown", "artifacts": [],
                  "interpretation": "caller-reported; byte matching does not authenticate execution"}
        if raw is not None:
            receipt = decode_json(raw)
            object_schema(receipt, "schema id head tree selection_sha256 status artifacts execution"
                          if version == 2 else "schema id head tree selection_sha256 status artifacts")
            require(type(receipt["schema"]) is int and receipt["schema"] == version and receipt["id"] == name
                    and is_oid(receipt["head"]) and is_oid(receipt["tree"]) and is_sha(receipt["selection_sha256"])
                    and receipt["status"] in (("pass", "fail", "error") if version == 2
                                               else ("pass", "fail", "skipped", "unknown")),
                    ".", "Invalid reviewed gate receipt schema.")
            result["reported_status"] = receipt["status"]
            if (receipt["head"], receipt["tree"], receipt["selection_sha256"]) != (scope["head"], scope["tree"], selection_sha):
                report.add("GATE_STALE", proof["path"], "Gate receipt refers to different source or selection.")
            if receipt["status"] != "pass":
                report.add("GATE_NOT_PASS", proof["path"], "Required gate is reported failed, skipped or unknown.")
            bounded_list(receipt["artifacts"], MAX_ARTIFACTS, 1)
            seen = set()
            for item in receipt["artifacts"]:
                object_schema(item, "path sha256")
                artifact = allowed_path(item["path"])
                require(artifact.casefold() not in seen, ".", "Duplicate gate artifact.")
                seen.add(artifact.casefold())
                _, matched = reader.pinned(evidence_root, item, ARTIFACT_LIMIT, report, "Gate artifact")
                result["artifacts"].append(matched)
            result["artifacts"].sort(key=lambda r: r["path"])
            if version == 2:
                if not any(row["state"] == "bytes-match" and row.get("sha256") == expected["subject_sha256"]
                           for row in result["artifacts"]):
                    report.add("GATE_SUBJECT_MISMATCH", proof["path"],
                               "No matched gate artifact binds the reviewed execution subject.")
                checked_execution(reader, evidence_root, expected, receipt, result, report, view)
        output.append(result)
    return sorted(output, key=lambda r: r["id"])


def build(args, report):
    target = local_root(args.root)
    evidence = local_root(args.evidence_root)
    require(not evidence.is_relative_to(target) and not target.is_relative_to(evidence), ".",
            "Use a separate evidence directory, not the checkout or its ancestor.")
    reader = Reads()
    req_raw = reader.get(evidence, args.request, REQUEST_LIMIT)
    req = decode_json(req_raw)
    object_schema(req, "schema source state diff context rules gates blockers next_task")
    require(type(req["schema"]) is int and req["schema"] in (1, 2), ".", "Unsupported handoff request version.")
    if req["schema"] == 2:
        require(is_sha(args.request_sha256) and digest(req_raw) == args.request_sha256,
                ".", "Version 2 requires matching caller-reviewed request SHA-256.")
    elif args.request_sha256 is not None:
        require(False, ".", "Reviewed request SHA is only supported for version 2.")
    scope = scope_data(req["source"])
    paths = {r["path"] for r in scope["selected"]}
    bounded_list(req["blockers"], 16)
    for item in req["blockers"]:
        printable(item, 600)
    printable(req["next_task"], 1000)
    git = LocalGit(target, evidence)
    source, selected_text = observe_scope(scope, git, target, reader, report)
    state_raw, state = reader.pinned(evidence, req["state"], REQUEST_LIMIT, report, "Saved ProjectDesk state")
    state["summary"] = state_summary(state_raw, scope, report)
    diff_raw, diff = reader.pinned(evidence, req["diff"], DIFF_LIMIT, report, "Selected saved diff")
    added_by_path = {}
    if diff_raw is not None:
        rows = parse_diff(evidence, diff["path"])
        changes = {allowed_path(row["path"]) for row in rows}
        require(changes <= paths, ".", "Saved diff includes an unselected source.")
        for missing in sorted(paths - changes):
            report.add("DIFF_SCOPE", missing, "No canonical diff hunk for selected source.")
        for row in rows:
            name = row["path"]
            added = {(pos, txt) for hunk in row["hunks"] for pos, txt in hunk["added"]}
            added_by_path[name] = added
            if name in selected_text and any(not 1 <= pos <= len(selected_text[name]) or
                    selected_text[name][pos - 1] != txt for pos, txt in added):
                report.add("DIFF_SOURCE_MISMATCH", name, "Saved diff additions do not match observed selected source lines.")
        # Do not emit whole patch: bounded context contains reviewed excerpts.
        diff["changes"] = [{"path": r["path"], "status": r["status"], "added": r["added"], "deleted": r["deleted"]} for r in rows]
        diff["interpretation"] = "reviewed saved bytes; not a reconstructed patch or proof of diff origin"
        if digest(reader.get(evidence, diff["path"], DIFF_LIMIT)) != diff["sha256"]:
            report.add("DIFF_CHANGED", diff["path"], "Saved diff changed during validation.")
    context_raw, context = reader.pinned(evidence, req["context"], CONTEXT_LIMIT, report, "Selected ctxslice diff")
    context["packet"] = context_packet(context_raw, scope, paths, selected_text, added_by_path, report)
    rules = rules_packet(reader, target, req["rules"], paths, report)
    gates = gates_packet(reader, evidence, req["gates"], scope, source["selection_sha256"], report, req["schema"])
    # Reobserve exact small source selection after reading evidence, not the
    # whole worktree. A concurrent malicious writer is outside this model.
    if (git.oid("HEAD^{commit}"), git.oid("HEAD^{tree}")) != (source["observed"]["head"], source["observed"]["tree"]):
        report.add("HEAD_CHANGED", message="HEAD changed while assembling evidence.")
    for row in source["observed"]["selected"]:
        name = row["path"]
        actual, mode = git.index(name)
        try:
            sha = digest(reader.get(target, name, DIFF_LIMIT))
        except FileNotFoundError:
            sha = None
        index_sha = digest(git.index_bytes(actual)) if actual else None
        if (actual, index_sha, mode, sha) != (row["index_oid"], row["index_sha256"], row["mode"], row["working_sha256"]):
            report.add("SELECTION_CHANGED", name, "Selected source changed during packet assembly.")
    report.counts.update(selected=len(paths), rules=len(rules), gates=len(gates), blockers=len(req["blockers"]))
    report.data.update(schema=req["schema"], request_sha256=digest(req_raw), source=source, saved_state=state,
                       diff=diff, context=context, rules=rules, gates=gates,
                       blockers=req["blockers"], next_task=req["next_task"],
                       limits=["No full working-tree, remote, ignored-file, or submodule inspection.",
                               "Saved status and gate execution outcomes are caller-reported, not live verification.",
                               "Only selected index identities, ordinary file hashes and receipt bytes are checked.",
                               "Review all packet text for embedded secrets and private data before sharing.",
                               "A successful packet does not pass a build, native test or release gate."])


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    machine = "--json" in argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--root", required=True, help="local Git checkout root")
    parser.add_argument("--evidence-root", required=True, help="separate local reviewed input folder")
    parser.add_argument("--request", required=True, help="relative versioned request JSON")
    parser.add_argument("--request-sha256", help="required caller-reviewed exact request SHA-256 for schema 2")
    report = Report()
    try:
        args = [v for v in argv if v != "--json"]
        if machine and args in (["--help"], ["-h"]):
            report.data["help"] = parser.format_help()
        else:
            if machine and any(v in ("--help", "-h") for v in args):
                raise GateError("INVOCATION", "Use --help alone with --json.")
            build(parser.parse_args(args), report)
    except GateError as exc:
        report.fail(exc.code, exc.file, exc.message, exc.line)
        report.data.clear()
    except UnsafePath:
        report.fail("UNSAFE_INPUT", ".", "Input is not an ordinary local path.")
        report.data.clear()
    except (OSError, ValueError, UnicodeError, RecursionError, MemoryError):
        report.fail("IO", ".", "Unable to read or decode selected evidence safely.")
        report.data.clear()
    result, code = report.finish()
    data = json_bytes(result)
    if len(data) + 1 > OUTPUT_LIMIT:
        report = Report()
        report.fail("OUTPUT_LIMIT", message="Assembled packet exceeds the output allowance; select fewer or smaller inputs.")
        result, code = report.finish()
        data = json_bytes(result)
    if machine:
        print(data.decode("ascii"))
    else:
        print("agent-handoff: " + ("packet" if code == 0 else "incomplete" if code == 1 else "error"))
        for row in result["findings"]:
            print(f"{row['path']} [{row['code']}] {row['message']}")
        print(json.dumps({k: v for k, v in result.items() if k != "findings"}, ensure_ascii=True, sort_keys=True, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
