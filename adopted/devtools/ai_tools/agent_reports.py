"""Shared, dependency-free agent report envelope for AI-facing CLI tools."""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

REPORT_STATUSES = {"pass", "issues", "fail", "error", "unknown", "not_run"}
SEVERITIES = {"error", "warning", "info"}


class AgentArgumentParser(argparse.ArgumentParser):
    """Emit a JSON input-error envelope for new agent-facing command parsers."""

    def __init__(self, *args, report_tool: str = "DevTools", **kwargs):
        self.report_tool = report_tool
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> None:
        print(json.dumps(agent_error(self.report_tool, message), ensure_ascii=False,
                         separators=(",", ":")), file=sys.stderr)
        raise SystemExit(1)


def _message(record: Any) -> str:
    if isinstance(record, str):
        return record
    if not isinstance(record, dict):
        return str(record)
    for key in ("message", "detail", "rendered", "error"):
        value = record.get(key)
        if isinstance(value, str) and value:
            return value
    return json.dumps(record, ensure_ascii=False, sort_keys=True)


def normalize_issue(record: Any) -> dict[str, Any]:
    """Translate a legacy finding/diagnostic into the stable agent issue shape."""
    if not isinstance(record, dict):
        record = {"message": _message(record)}
    severity = str(record.get("severity", record.get("level", "info"))).lower()
    if severity in {"fatal", "critical", "fail"}:
        severity = "error"
    elif severity in {"warn", "note", "help", "notice"}:
        severity = "warning" if severity == "warn" else "info"
    if severity not in SEVERITIES:
        severity = "info"

    file_value = record.get("file", record.get("path"))
    if not isinstance(file_value, str) or not file_value:
        file_value = None
    line_value = record.get("line", record.get("lineNumber"))
    if isinstance(line_value, bool) or not isinstance(line_value, int) or line_value < 1:
        line_value = None

    rule = record.get("rule", record.get("code", record.get("id", "UnclassifiedFinding")))
    if not isinstance(rule, str) or not rule:
        rule = str(rule) if rule is not None else "UnclassifiedFinding"
    fix_hint = next((record[key] for key in ("fix_hint", "fixHint", "remediation", "suggestion", "hint")
                     if isinstance(record.get(key), str) and record[key]), None)

    issue: dict[str, Any] = {
        "file": file_value,
        "line": line_value,
        "rule": rule,
        "severity": severity,
        "message": _message(record),
        "fix_hint": fix_hint,
    }
    canonical = {"file", "path", "line", "lineNumber", "rule", "code", "id", "severity", "level",
                 "message", "detail", "rendered", "error", "fix_hint", "fixHint", "remediation",
                 "suggestion", "hint"}
    details = {key: value for key, value in record.items() if key not in canonical}
    if details:
        issue["details"] = details
    return issue


def _legacy_issues(report: dict[str, Any]) -> list[Any]:
    findings = report.get("findings")
    if isinstance(findings, list) and findings:
        return list(findings)

    issues: list[Any] = []
    broken = report.get("brokenResourcePaths")
    if isinstance(broken, list):
        for item in broken:
            if isinstance(item, dict):
                row = {"code": "MissingResource", "severity": "error", **item}
                row.setdefault("message", f"Missing resource: {item.get('path', '')}")
            else:
                row = {"code": "MissingResource", "severity": "error",
                       "message": f"Missing resource: {item}"}
            issues.append(row)

    engine_errors = report.get("engineErrors")
    if isinstance(engine_errors, list):
        issues.extend({"code": "EngineError", "severity": "error", "message": str(item)}
                      for item in engine_errors)
    result_error = report.get("resultError")
    if isinstance(result_error, str) and result_error:
        issues.append({"code": "ResultContractError", "severity": "error", "message": result_error})

    checks = report.get("checks")
    if isinstance(checks, list):
        for check in checks:
            if not isinstance(check, dict):
                continue
            diagnostics = check.get("diagnostics", [])
            if isinstance(diagnostics, list):
                issues.extend(diagnostics)
            has_error = any(
                isinstance(item, dict)
                and str(item.get("severity", item.get("level", ""))).lower() in {"error", "fatal", "critical"}
                for item in diagnostics
            ) if isinstance(diagnostics, list) else False
            if check.get("timedOut"):
                issues.append({"code": "CommandTimeout", "severity": "error",
                               "message": f"Command timed out: {check.get('command', '')}"})
            elif check.get("exitCode") not in (None, 0) and not has_error:
                issues.append({"code": "CommandFailed", "severity": "error",
                               "message": f"Command exited {check.get('exitCode')}: {check.get('command', '')}"})
    return issues


def normalize_report(value: dict[str, Any]) -> dict[str, Any]:
    """Add stable status/summary/issues fields while retaining legacy fields."""
    report = dict(value)
    if report.get("schemaVersion") != 1:
        return report

    raw_issues = report.get("issues")
    if not isinstance(raw_issues, list):
        raw_issues = _legacy_issues(report)
    issues = [normalize_issue(item) for item in raw_issues]
    has_error_issue = any(issue["severity"] == "error" for issue in issues)
    if report.get("timedOut") and not any(issue["rule"] == "CommandTimeout" for issue in issues):
        issues.append(normalize_issue({"code": "CommandTimeout", "severity": "error",
                                       "message": "The command timed out; inspect the bounded output fields."}))
        has_error_issue = True
    if report.get("error") and not has_error_issue:
        issues.append(normalize_issue({"code": "ExecutionError", "severity": "error",
                                       "message": report["error"]}))
        has_error_issue = True
    failure_reported = report.get("valid") is False or report.get("passed") is False
    explicit_status = report.get("status")
    if not isinstance(explicit_status, str):
        explicit_status = None
    if ((failure_reported or explicit_status in {"fail", "error"}) and not has_error_issue):
        code = "ExecutionError" if explicit_status == "error" or report.get("error") else "ReportedFailure"
        message = report.get("error") or "The tool reported failure; inspect its detailed result fields."
        issues.append(normalize_issue({"code": code, "severity": "error", "message": message}))
        has_error_issue = True
    report["issues"] = issues

    previous_status = explicit_status
    if report.get("timedOut"):
        status = "unknown"
    elif report.get("error"):
        status = "error"
    elif failure_reported or has_error_issue:
        status = "fail"
    elif explicit_status in REPORT_STATUSES:
        status = "issues" if explicit_status == "pass" and issues else explicit_status
    elif issues:
        status = "issues"
    else:
        status = "pass"
    report["status"] = status
    status_changed = previous_status in REPORT_STATUSES and previous_status != status

    existing_summary = report.get("summary")
    if status_changed and isinstance(existing_summary, str) and existing_summary:
        report["summaryDetails"] = existing_summary
        existing_summary = None
    if not isinstance(existing_summary, str) or not existing_summary:
        if existing_summary is not None:
            report["summaryDetails"] = existing_summary
        counts = {severity: sum(issue["severity"] == severity for issue in issues)
                  for severity in ("error", "warning", "info")}
        tool = str(report.get("tool", "DevTools tool"))
        if issues:
            summary = (f"{tool}: {len(issues)} issue(s) — {counts['error']} error(s), "
                       f"{counts['warning']} warning(s), {counts['info']} info.")
        elif report["status"] == "pass":
            summary = f"{tool}: completed with no reported issues."
        elif report["status"] == "unknown":
            summary = f"{tool}: result is unknown or incomplete."
        else:
            summary = f"{tool}: {report['status']} result."
        report["summary"] = summary
    return report


def text_report(value: dict[str, Any]) -> str:
    """Render the canonical envelope for a person without changing JSON output."""
    report = normalize_report(value)
    lines = [report["summary"]]
    for issue in report["issues"]:
        location = issue["file"] or "-"
        if issue["line"] is not None:
            location += f":{issue['line']}"
        lines.append(f"{issue['severity'].upper():7} {location} [{issue['rule']}] {issue['message']}")
        if issue["fix_hint"]:
            lines.append(f"        Fix: {issue['fix_hint']}")
    return "\n".join(lines)


def agent_error(tool: str, message: str) -> dict[str, Any]:
    """Build a standard runtime/input error report for a new agent-aware CLI."""
    return normalize_report({
        "schemaVersion": 1,
        "tool": tool,
        "status": "error",
        "summary": message,
        "valid": False,
        "error": message,
        "findings": [{"code": "ExecutionError", "severity": "error", "message": message}],
    })
