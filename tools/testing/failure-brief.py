#!/usr/bin/env python3
"""Summarize an explicit GateRunner v1 JSON result and its saved progress log."""
import argparse
import json
from pathlib import Path
import re
import stat
import sys
import unicodedata

MAX_RESULT = 256 * 1024
MAX_LOG = 4 * 1024 * 1024
MAX_LINE = 16 * 1024
MAX_EXCERPT = 240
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


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--run", required=True, type=Path, help="GateRunner v1 JSON result file")
    parser.add_argument("--log", required=True, type=Path, help="UTF-8 saved GateRunner progress file")
    parser.add_argument("--revision", required=True, help="full Git SHA supplied from trusted build evidence")
    parser.add_argument("--step", help="exact failed step name (required when multiple steps failed)")
    parser.add_argument("--format", choices=("json", "text"), default="text")
    arg = parser.parse_args(argv)
    if not re.fullmatch(r"[a-fA-F0-9]{40}", arg.revision) or set(arg.revision) == {"0"}:
        parser.error("invalid revision")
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
