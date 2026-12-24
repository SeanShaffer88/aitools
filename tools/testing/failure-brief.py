#!/usr/bin/env python3
"""Summarize saved GateRunner evidence or a supported gate finding envelope."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

MAX_RESULT = 256 * 1024
MAX_LOG = 4 * 1024 * 1024
MAX_LINE = 16 * 1024
MAX_EXCERPT = 240
MAX_GATE_REPORT = 16 * 1024 * 1024
MAX_GATE_FINDINGS = 10000
MAX_GATE_SHOWN = 20
MAX_GATE_VIEW = 8192
GATE_KINDS = ("softgate", "gamegate", "opsforge")
GATE_LIMIT = ("Saved report and caller-supplied exit/revision; not execution proof or gate verdict. "
              "Findings total counts reported rows only, not exhaustive on exit 2 or an evaluation cap. "
              "Findings omitted from this view still count; review the original private report.")
# Fixed generic counter names from the supported gates. Never emit arbitrary
# keys or fixture-specific seed values; other counters stay in the raw report.
GATE_COUNTERS = {
    "gamegate": frozenset("findings files nodes external_refs artifacts verified actors rounds actions living".split()),
    "softgate": frozenset("findings sources declaration_exports symbols added removed changed updated "
                         "python_sources literal_only_sources rules mapped_tests tests_present listed "
                         "required present verified cases complete_cases checked passed".split()),
    "opsforge": frozenset("findings files hunks added deleted affected_tests reference_files reverse_matches "
                         "rules original_items evaluations reduced_items accepted_reductions entries "
                         "appended unchanged matches returned".split()),
}
LIMIT = "Redaction is best effort. Review before sharing. Not a gate verdict."
START = re.compile(r"^\[step (\d+)/(\d+) [-\u2014] [^]\n]{1,80}\] ")
ERROR = re.compile(
    r"^(?:error(?:\[[A-Z0-9]+\])?(?:[ :]|$)|fatal(?: error)?(?:[ :]|$)"
    r"|(?:E\s+)?(?:[A-Za-z.]+(?:Error|Exception)|AssertionError):"
    r"|.{1,220}?:\d+(?::\d+)?:\s*(?:fatal )?error:"
    r"|.{1,220}?\(\d+(?:,\d+)?\)\s*:\s*(?:fatal )?error(?:\s|:)"
    r"|FAILED\s+\S|(?:\S+\s*:\s*)?(?:error|fatal error)\s+(?:MSB|CS|C|LNK|NU)\d+:)", re.I
)
SECRET = re.compile(
    r"\b(?:authorization|proxy[-_]authorization|bearer|basic|password|passwd|pwd|passphrase"
    r"|(?:[a-z0-9]{1,48}[-_]){0,6}(?:token|secret|api[-_]key|private[-_]key|access[-_]key|client[-_]secret))"
    r"""(?:["']?\s*(?:[:=]|\s+(?=\S))|(?<=[a-z])\s*$)"""
    r"|\b(?:gh[pousr]_|github_pat_|glpat-|xox[baprs]-|sk-(?:proj-)?|AKIA|ASIA)[A-Za-z0-9_-]+"
    r"|-----BEGIN .{0,64}PRIVATE KEY-----"
    r"|[a-z][a-z0-9+.-]*://\S+"
    r"|\b(?:cookie|set-cookie)\s*:",
    re.I,
)


class Invalid(ValueError):
    """Invalid input, with a fixed message that does not echo its contents."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse can echo option values usefully, but these may be private.
        self.exit(2, "error: invalid arguments; use --help\n")


def read_text(path, maximum, kind):
    if str(path).startswith(("\\", "//")):
        raise Invalid(f"{kind} must not be a network or device path")
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise Invalid(f"{kind} must be a regular local file")
        with path.open("rb") as stream:
            data = stream.read(maximum + 1)
    except OSError:
        raise Invalid(f"cannot read {kind}") from None
    if not data or len(data) > maximum:
        raise Invalid(f"{kind} is empty or exceeds its byte limit")
    try:
        value = data.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeError:
        raise Invalid(f"{kind} must be UTF-8 text") from None
    if any(not char.isprintable() and char not in "\t\n" for char in value):
        raise Invalid(f"{kind} contains unsupported control characters")
    return value


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise Invalid("duplicate key in run result")
        result[key] = value
    return result


def invalid_constant(_value):
    raise Invalid("nonstandard number in run result")


def read_run(path):
    try:
        run = json.loads(read_text(path, MAX_RESULT, "run result"),
                         object_pairs_hook=unique_object, parse_constant=invalid_constant)
    except (json.JSONDecodeError, RecursionError):
        raise Invalid("invalid GateRunner JSON") from None
    if (not isinstance(run, dict) or type(run.get("version")) is not int
            or run["version"] != 1 or run.get("dry_run") is not False
            or not isinstance(run.get("steps"), list) or not 1 <= len(run["steps"]) <= 256):
        raise Invalid("expected a GateRunner v1 result from an executed run")
    names = set()
    for step in run["steps"]:
        if not isinstance(step, dict):
            raise Invalid("invalid step in run result")
        name, duration = step.get("name"), step.get("duration")
        if (not isinstance(name, str) or not 1 <= len(name) <= 160
                or not name.isprintable() or name != name.strip() or "[" in name or "]" in name
                or name in names or step.get("result") not in ("FAIL", "TIMEOUT", "PASS", "SKIP")
                or type(step.get("required")) is not bool or type(duration) not in (float, int)
                or not (0 <= duration <= 1e9)):
            raise Invalid("invalid or duplicate step in run result")
        names.add(name)
    return run["steps"]


def log_excerpt(path, steps, selected):
    lines = read_text(path, MAX_LOG, "progress log").split("\n")
    if any(len(line) > MAX_LINE for line in lines):
        raise Invalid("progress log contains an oversized line")
    summary = [i for i, line in enumerate(lines) if line == "Summary:"]
    headers = [(i, START.match(line)) for i, line in enumerate(lines) if START.match(line)]
    ran = [(i, step) for i, step in enumerate(steps, 1) if step["result"] != "SKIP"]
    if len(summary) != 1 or len(headers) != len(ran) or not headers or headers[-1][0] >= summary[0]:
        raise Invalid("run and progress log do not form one complete run")
    for (line_no, header), (i, step) in zip(headers, ran):
        if (header[1] != str(i) or header[2] != str(len(steps))
                or not lines[line_no][header.end():].startswith(step["name"] + ": ")):
            raise Invalid("step order or name does not match the progress log")
        if step["result"] not in ("FAIL", "TIMEOUT"):
            continue
        end = next((n for n, _ in headers if n > line_no), summary[0])
        action = ("required) {dash} stopping gate." if step["required"]
                  else "optional) {dash} continuing.")
        finish = f"Step '{step['name']}' {step['result']} ({action}"
        valid = {finish.format(dash=dash) for dash in ("-", "\u2014")}
        if sum(line in valid for line in lines[line_no + 1:end]) != 1:
            raise Invalid("failed-step result does not match the progress log")
    target = next(i for i, (_, step) in enumerate(ran) if step is selected)
    start = headers[target][0] + 1
    end = headers[target + 1][0] if target + 1 < len(headers) else summary[0]
    prefix = f"[{selected['name']}] "
    for index in range(start, end):
        if not lines[index].startswith(prefix):
            continue
        original = lines[index][len(prefix):].strip()
        normalized = unicodedata.normalize("NFKC", original)
        if ERROR.match(normalized):
            return {"line": index + 1, "excerpt": excerpt(normalized)}
    return None


def excerpt(value):
    # Cut at the earliest recognized credential marker before truncating. Do
    # not guess where a value ends (it can span spaces, quotes or parameters).
    match = SECRET.search(value[:MAX_EXCERPT + 256])
    if match:
        return value[:match.start()].rstrip(' \t\"\'-')[:MAX_EXCERPT - 11] + " [REDACTED]"
    if len(value) > MAX_EXCERPT:
        return value[:MAX_EXCERPT - 3] + "..."
    return value



def ordinary_report(path):
    """Read one explicitly named local file without following aliases."""
    if str(path).startswith(("\\", "//")) or ".." in path.parts:
        raise Invalid("report must be a regular local file")
    target = path.absolute()
    if any(":" in part for part in target.parts[1:]):
        raise Invalid("report path contains a stream alias")

    def inspect(candidate, directory=False):
        info = candidate.lstat()
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & 0x400):
            raise Invalid("report path contains an alias")
        if directory:
            if not stat.S_ISDIR(info.st_mode):
                raise Invalid("report parent is not a directory")
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise Invalid("report must be a regular single-link local file")
        return info

    def identity(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
                info.st_nlink, info.st_mode)

    try:
        for parent in reversed(target.parents):
            inspect(parent, True)
        before = inspect(target)
        if not 1 <= before.st_size <= MAX_GATE_REPORT:
            raise Invalid("report is empty or exceeds its byte limit")
        with target.open("rb") as stream:
            if identity(os.fstat(stream.fileno())) != identity(before):
                raise Invalid("report changed before reading")
            raw = stream.read(MAX_GATE_REPORT + 1)
            if identity(os.fstat(stream.fileno())) != identity(before):
                raise Invalid("report changed during reading")
        if (len(raw) != before.st_size or
                identity(inspect(target)) != identity(before)):
            raise Invalid("report changed during reading")
        for parent in reversed(target.parents):
            inspect(parent, True)
    except OSError:
        raise Invalid("cannot read report") from None
    return raw


def gate_text(value, maximum, nullable=False):
    if value is None and nullable:
        return True
    return (isinstance(value, str) and 1 <= len(value) <= maximum
            and all(c.isprintable() for c in value))


def finding_pointer(row, kind, index):
    # The exact index is the primary pointer, even if location is not displayed.
    # No reported message, arbitrary data, private absolute path or symbol/node
    # text is copied. A safe, bounded portable relative path is convenience only.
    if kind == "softgate":
        keys = {"code", "path", "symbol", "message"}
        location = "path"
        label = row.get("symbol")
    elif kind == "gamegate":
        keys = {"code", "file", "line", "node", "message"}
        location = "file"
        label = row.get("node")
    else:
        keys = {"code", "path", "line", "rule", "message"}
        location = "path"
        label = row.get("rule")
    if (set(row) != keys or not gate_text(row["message"], 8192)
            or not gate_text(row[location], 1024)
            or not gate_text(label, 1024, nullable=True)
            or not isinstance(row["code"], str)
            or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", row["code"])):
        raise Invalid("malformed finding row")
    line = row.get("line")
    if line is not None and (type(line) is not int or not 1 <= line <= 10**10):
        raise Invalid("malformed finding line")
    path = row[location]
    # Safe root-relative paths may still identify local files. Keep view local
    # and review before sharing; omit all nonportable or potentially sensitive
    # path values, without guessing a replacement or losing the exact index.
    show_path = (len(path) <= 180 and (path == "." or all(
        re.fullmatch(r"[A-Za-z0-9_. -]{1,80}", part)
        and part not in (".", "..") and not part.endswith((" ", "."))
        and not part.startswith(".") for part in path.split("/")))
        and not SECRET.search(path)
        and not any(part.casefold() in {"private", "secrets", "credentials", "logs"}
                    for part in path.split("/")))
    return {"index": index, "code": row["code"], "path": path if show_path else None,
            "line": line, "location_omitted": not show_path or label is not None}


def gate_view(path, kind, supplied_exit, expected_sha, revision):
    return gate_view_bytes(ordinary_report(path), kind, supplied_exit, expected_sha, revision)


def gate_view_bytes(raw, kind, supplied_exit, expected_sha, revision):
    """Validate a saved report already read by a reviewed bounded local caller."""
    if (not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_GATE_REPORT
            or kind not in GATE_KINDS or type(supplied_exit) is not int
            or supplied_exit not in (0, 1, 2)):
        raise Invalid("invalid saved gate report input")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_sha:
        raise Invalid("report SHA-256 does not match the supplied identity")
    try:
        text = raw.decode("utf-8-sig")
        data = json.loads(text, object_pairs_hook=unique_object,
                          parse_constant=invalid_constant)
    except (UnicodeError, ValueError, RecursionError):
        raise Invalid("invalid gate JSON") from None
    if not isinstance(data, dict):
        raise Invalid("expected one gate report object")
    common = {"counts", "findings"}
    if kind == "gamegate":
        required = common | {"status"}
        extras = {"outcome"}
        statuses = {0: "pass", 1: "fail", 2: "error"}
        consistent = data.get("status") == statuses[supplied_exit]
    elif kind == "softgate":
        required = common | {"ok"}
        extras = set()
        consistent = data.get("ok") is (supplied_exit == 0)
    else:
        required = common | {"ok"}
        extras = {"changes", "affected_tests", "references", "repro", "minimality", "entries"}
        consistent = data.get("ok") is (supplied_exit == 0)
    if not required <= set(data) <= required | extras or not consistent:
        raise Invalid("report shape or status does not match supplied gate exit")
    counts, findings = data["counts"], data["findings"]
    if (not isinstance(counts, dict) or not 1 <= len(counts) <= 64
            or any(not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", k)
                   or type(v) is not int or not 0 <= v <= 10**15 for k, v in counts.items())
            or not isinstance(findings, list)
            or len(findings) > (1024 if kind == "opsforge" else MAX_GATE_FINDINGS)
            or counts.get("findings") != len(findings)
            or (supplied_exit == 0) != (len(findings) == 0)
            or (supplied_exit == 0 and len(counts) < 2)):
        raise Invalid("finding counts or report completeness do not match")
    # Only the known envelope/rows are interpreted. Optional payloads stay
    # exclusively in the original report; no arbitrary content is copied.
    for key in set(data) & extras:
        want = str if key == "minimality" else dict if key in ("outcome", "repro") else list
        if not isinstance(data[key], want):
            raise Invalid("malformed optional gate payload")
    selected = []
    for index, row in enumerate(findings):
        if not isinstance(row, dict):
            raise Invalid("malformed finding row")
        pointer = finding_pointer(row, kind, index)
        if index < MAX_GATE_SHOWN:
            selected.append(pointer)
    shown_counts = {key: counts[key] for key in sorted(counts) if key in GATE_COUNTERS[kind]}
    view = {"version": 1, "kind": kind, "revision": revision.lower(),
            "report_sha256": digest, "reported_gate_exit": supplied_exit,
            "reported_evaluation_complete": supplied_exit != 2,
            "reported_counts": shown_counts,
            "reported_counts_omitted": len(counts) - len(shown_counts),
            "findings_total": len(findings), "shown": len(selected),
            "omitted": len(findings) - len(selected), "findings": selected,
            "limits": GATE_LIMIT}
    def serialize():
        return json.dumps(view, ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n"
    result = serialize()
    while len(result) > MAX_GATE_VIEW and selected:
        selected.pop()
        view["shown"] = len(selected)
        view["omitted"] = len(findings) - len(selected)
        result = serialize()
    if len(result) > MAX_GATE_VIEW:
        raise Invalid("gate view exceeds output allowance")
    return result


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--run", type=Path, help="GateRunner v1 JSON result file")
    parser.add_argument("--report", type=Path, help="already saved complete gate JSON (new view mode)")
    parser.add_argument("--report-kind", choices=GATE_KINDS)
    parser.add_argument("--report-sha256", help="trusted SHA-256 of the exact saved report bytes")
    parser.add_argument("--gate-exit", type=int, choices=(0, 1, 2), help="actual separately saved gate exit")
    parser.add_argument("--log", type=Path, help="UTF-8 saved GateRunner progress file")
    parser.add_argument("--revision", required=True, help="full Git SHA supplied from trusted build evidence")
    parser.add_argument("--step", help="exact failed step name (required when multiple steps failed)")
    parser.add_argument("--format", choices=("json", "text"), default="text")
    arg = parser.parse_args(argv)
    if not re.fullmatch(r"[a-fA-F0-9]{40}", arg.revision) or set(arg.revision) == {"0"}:
        parser.error("invalid revision")
    report_mode = any(x is not None for x in (arg.report, arg.report_kind, arg.report_sha256, arg.gate_exit))
    if report_mode:
        if (arg.run is not None or arg.log is not None or arg.step is not None
                or arg.report is None or arg.report_kind is None or arg.gate_exit is None
                or arg.report_sha256 is None or not re.fullmatch(r"[a-fA-F0-9]{64}", arg.report_sha256)
                or arg.format != "json"):
            parser.error("invalid saved gate report mode")
        try:
            raw = gate_view(arg.report, arg.report_kind, arg.gate_exit,
                            arg.report_sha256.lower(), arg.revision)
        except Invalid as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        sys.stdout.buffer.write(raw)
        return 0
    if arg.run is None or arg.log is None:
        parser.error("run and log are required")
    try:
        steps = read_run(arg.run)
        failed = [step for step in steps if step["result"] in ("FAIL", "TIMEOUT")]
        selected = [step for step in failed if arg.step is None or step["name"] == arg.step]
        if len(selected) != 1:
            raise Invalid("select one failed step; use --step when multiple steps failed")
        match = log_excerpt(arg.log, steps, selected[0])
    except Invalid as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    brief = {
        "version": 1,
        "revision": arg.revision.lower(),
        "revision_source": "caller-supplied; not inferred or bound to these files",
        "step": excerpt(unicodedata.normalize("NFKC", selected[0]["name"])),
        "result": selected[0]["result"],
        "first_error": match,
        "limits": LIMIT,
    }
    if arg.format == "json":
        print(json.dumps(brief, ensure_ascii=True, separators=(",", ":")))
    else:
        diagnostic = (f"Line {match['line']}: {match['excerpt']}" if match
                      else "No recognized error in the failed step.")
        # ASCII-only output works even in legacy Windows pipes.
        rendered = (f"{brief['step']}: {brief['result']}\n"
                    f"Revision: {brief['revision']} ({brief['revision_source']})\n"
                    f"{diagnostic}\n{LIMIT}")
        print(rendered.encode("ascii", "backslashreplace").decode("ascii"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
