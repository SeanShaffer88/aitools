"""Validate userscript metadata and flag common privilege/DOM/CSP hazards."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys
from typing import Any

from .agent_reports import AgentArgumentParser, agent_error, text_report
from .common import MAX_FILES, MAX_FILE_BYTES, emit, finding, read_text, walk_files

OPEN_MARKER = "// ==UserScript=="
CLOSE_MARKER = "// ==/UserScript=="
TAG = re.compile(r"^\s*//\s*@([A-Za-z][A-Za-z0-9_-]*)(?:\s+(.*?))?\s*$")
MATCH = re.compile(r"^(?P<scheme>\*|https?|ftp|file)://(?P<host>[^/]*)(?P<path>/\S*)$")
REQUIRED = ("name", "version", "match", "grant")


def _match_pattern_is_valid(value: str) -> bool:
    if value == "<all_urls>":
        return True
    match = MATCH.fullmatch(value)
    if not match:
        return False
    scheme, host, path = match.group("scheme", "host", "path")
    if scheme == "file":
        return not host and path.startswith("/")
    if not host or any(character.isspace() for character in host):
        return False
    if "*" in host and host not in {"*"} and not host.startswith("*."):
        return False
    if host.startswith("*.") and len(host) <= 2:
        return False
    return bool(path)


def _check_header(relative: str, text: str) -> tuple[list[dict[str, Any]], int]:
    findings: list[dict[str, Any]] = []
    lines = text.splitlines()
    start = next((index for index, line in enumerate(lines[:20]) if line.strip()), None)
    if start is None or lines[start].strip() != OPEN_MARKER:
        return [finding("MissingMetadataBlock", relative, "error",
                        "Userscript metadata block must begin at the first non-empty line.", line=(start or 0) + 1,
                        fix_hint="Add a // ==UserScript== block at the top of the file.")], 0
    end = next((index for index in range(start + 1, min(len(lines), start + 200))
                if lines[index].strip() == CLOSE_MARKER), None)
    if end is None:
        return [finding("UnclosedMetadataBlock", relative, "error",
                        "Userscript metadata block has no // ==/UserScript== terminator.", line=start + 1,
                        fix_hint="Close the metadata header before the JavaScript body.")], 0

    metadata: dict[str, list[tuple[str, int]]] = {}
    for index in range(start + 1, end):
        line = lines[index]
        if not line.strip() or line.lstrip().startswith("//") and not re.match(r"^\s*//\s*@", line):
            continue
        match = TAG.match(line)
        if not match:
            findings.append(finding("InvalidMetadataLine", relative, "error",
                                    "Metadata block contains a line that is not a // @tag value.",
                                    line=index + 1,
                                    fix_hint="Use one // @tag value per metadata line."))
            continue
        key, value = match.group(1).lower(), (match.group(2) or "").strip()
        metadata.setdefault(key, []).append((value, index + 1))

    for key in REQUIRED:
        entries = metadata.get(key, [])
        if not entries:
            findings.append(finding("MissingRequiredMetadata", relative, "error",
                                    f"Required userscript metadata @{key} is missing.", line=start + 1,
                                    fix_hint=f"Add a valid // @{key} value to the metadata block."))
        elif key in {"name", "version"} and len(entries) > 1:
            findings.append(finding("DuplicateScalarMetadata", relative, "error",
                                    f"Metadata @{key} must appear exactly once.", line=entries[1][1],
                                    fix_hint=f"Keep one authoritative // @{key} entry."))
        elif key in {"name", "version"} and not entries[0][0]:
            findings.append(finding("EmptyRequiredMetadata", relative, "error",
                                    f"Required userscript metadata @{key} is empty.", line=entries[0][1],
                                    fix_hint=f"Provide a non-empty // @{key} value."))

    for value, line_no in metadata.get("match", []):
        if not value or not _match_pattern_is_valid(value):
            findings.append(finding("InvalidMatchPattern", relative, "error",
                                    f"Invalid userscript @match pattern: {value!r}.", line=line_no,
                                    fix_hint="Use a browser match pattern such as https://example.com/*."))
        elif value == "<all_urls>" or re.fullmatch(r"(?:\*|\*://\*|https?://\*)/\*", value):
            findings.append(finding("BroadMatchPattern", relative, "warning",
                                    "The script matches a very broad set of pages.", line=line_no,
                                    fix_hint="Narrow @match to the specific hosts and paths required."))

    grants = [value for value, _ in metadata.get("grant", [])]
    if any(not grant for grant in grants):
        line_no = next(line for value, line in metadata.get("grant", []) if not value)
        findings.append(finding("EmptyGrant", relative, "error", "An @grant entry has no value.",
                                line=line_no, fix_hint="Use @grant none or list the exact userscript APIs."))
    if "none" in grants and len(grants) > 1:
        line_no = next(line for value, line in metadata.get("grant", []) if value == "none")
        findings.append(finding("ConflictingGrantMetadata", relative, "error",
                                "@grant none cannot be combined with privileged grants.", line=line_no,
                                fix_hint="Remove @grant none or remove the other grants."))

    for value, line_no in metadata.get("connect", []):
        if value == "*":
            findings.append(finding("BroadConnectGrant", relative, "warning",
                                    "@connect * grants network access to arbitrary hosts.", line=line_no,
                                    fix_hint="List only the exact remote hostnames the script requires."))
    for value, line_no in metadata.get("require", []):
        if value.lower().startswith("http://"):
            findings.append(finding("InsecureRemoteRequire", relative, "warning",
                                    "Remote @require uses HTTP and can be modified in transit.", line=line_no,
                                    fix_hint="Use a trusted HTTPS URL or vendor the reviewed dependency."))
        elif value.lower().startswith(("https://", "//")):
            findings.append(finding("RemoteExecutableDependency", relative, "warning",
                                    "Remote @require code executes with userscript privileges.", line=line_no,
                                    fix_hint="Pin and review the dependency, or keep a reviewed local copy."))

    body_start = end + 1
    body = lines[body_start:]
    rules = (
        (re.compile(r"\beval\s*\("), "DynamicCodeExecution", "Avoid eval; it weakens CSP and makes code harder to audit.",
         "Replace dynamic evaluation with explicit data parsing or fixed function dispatch."),
        (re.compile(r"\bnew\s+Function\s*\("), "DynamicCodeExecution", "Function constructor creates executable code dynamically.",
         "Use ordinary functions and static control flow."),
        (re.compile(r"\bdocument\s*\.\s*write\s*\("), "DocumentWrite", "document.write can replace or block page content.",
         "Use DOM creation and appendChild instead."),
        (re.compile(r"\b(?:innerHTML|outerHTML)\s*="), "UnsafeHtmlSink", "HTML string assignment may enable DOM injection.",
         "Prefer textContent; sanitize and constrain any required markup."),
        (re.compile(r"\bset(?:Timeout|Interval)\s*\(\s*['\"]"), "StringTimer", "String timers execute source text and may be blocked by CSP.",
         "Pass a function callback instead of a code string."),
    )
    for line_no, line in enumerate(body, body_start + 1):
        if line.lstrip().startswith("//"):
            continue
        code = line
        for pattern, rule, message, hint in rules:
            if pattern.search(code):
                findings.append(finding(rule, relative, "warning", message, line=line_no, fix_hint=hint))
        if re.search(r"\bunsafeWindow\b", code) and "unsafeWindow" not in grants:
            findings.append(finding("UnsafeWindowUsage", relative, "warning",
                                    "The body uses unsafeWindow but no matching @grant is declared.",
                                    line=line_no,
                                    fix_hint="Avoid page-context access or declare and review the exact required grant."))

    return findings, end - start + 1


def check_target(target: Path, max_files: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if target.is_symlink():
        raise ValueError("target must not be a symlink")
    resolved = target.resolve(strict=True)
    if resolved.is_file():
        if resolved.suffix.lower() != ".js" or not resolved.name.lower().endswith(".user.js"):
            raise ValueError("single-file input must use the .user.js suffix")
        root = resolved.parent
        paths = [resolved]
    elif resolved.is_dir():
        root = resolved
        paths = [path for path in walk_files(root, {".js"}, max_files=max_files)
                 if path.name.lower().endswith(".user.js")]
    else:
        raise ValueError("target must be a .user.js file or directory")
    if not paths:
        raise ValueError("no .user.js files found")

    findings: list[dict[str, Any]] = []
    records = []
    for path in paths:
        relative = path.relative_to(root).as_posix()
        text = read_text(path, MAX_FILE_BYTES)
        file_findings, header_lines = _check_header(relative, text)
        findings.extend(file_findings)
        records.append({"file": relative, "bytes": path.stat().st_size, "metadataLines": header_lines,
                        "issueCount": len(file_findings)})
    return findings, records


def main(argv: list[str] | None = None) -> int:
    parser = AgentArgumentParser(description=__doc__, report_tool="UserscriptMetadataChecker")
    parser.add_argument("target", type=Path, help="one .user.js file or a directory to scan")
    parser.add_argument("--max-files", type=int, default=MAX_FILES)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="emit standard agent JSON (default)")
    output.add_argument("--text", action="store_true", help="emit a compact human-readable report")
    args = parser.parse_args(argv)

    try:
        if not 1 <= args.max_files <= MAX_FILES:
            raise ValueError(f"--max-files must be from 1 to {MAX_FILES}")
        findings, records = check_target(args.target, args.max_files)
        errors = sum(item["severity"] == "error" for item in findings)
        report = {
            "schemaVersion": 1,
            "tool": "UserscriptMetadataChecker",
            "valid": errors == 0,
            "findingCount": len(findings),
            "findings": findings,
            "filesChecked": len(records),
            "files": records,
            "limitations": [
                "Static metadata checks do not parse JavaScript or prove browser/Tampermonkey/Greasemonkey behavior.",
                "DOM/CSP matches are advisory heuristics; inspect the exact affected code and browser policy.",
                "The scanner does not fetch or execute @require dependencies.",
            ],
        }
        if args.text:
            print(text_report(report))
        else:
            emit(report)
        return 2 if errors else 0
    except (OSError, ValueError, RuntimeError) as exc:
        report = agent_error("UserscriptMetadataChecker", str(exc))
        if args.text:
            print(f"UserscriptMetadataChecker: error: {exc}")
        else:
            print(json.dumps(report, ensure_ascii=False, separators=(",", ":")), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
