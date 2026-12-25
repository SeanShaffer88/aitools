"""Fixed, synthetic diagnostic-redaction result checker (not a redactor or CLI)."""
import json
from pathlib import Path

_FIXTURE = Path(__file__).resolve().parents[2] / "fixtures/testing/diagnostic-redaction/cases.json"
CASE_IDS = (
    "benign", "unquoted", "double-quoted", "single-quoted", "escaped-double-json",
    "escaped-single", "even-backslashes", "unclosed-quote", "terminal-backslash",
)
MAX_OUTPUT_BYTES = 4096
_MAX_FIXTURE_BYTES = 8192
_MAX_ROWS = 2 * len(CASE_IDS)


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def load_fixture_cases():
    """Read only the fixed, reviewed synthetic corpus beside this harness."""
    try:
        with _FIXTURE.open("rb") as stream:
            raw = stream.read(_MAX_FIXTURE_BYTES + 1)
        if len(raw) > _MAX_FIXTURE_BYTES:
            raise ValueError
        data = json.loads(raw, object_pairs_hook=_unique_fields)
        if type(data) is not dict or set(data) != {"schema", "cases"} or type(data["schema"]) is not int or data["schema"] != 1:
            raise ValueError
        cases = data["cases"]
        if type(cases) is not list or len(cases) != len(CASE_IDS):
            raise ValueError
        for expected, case in zip(CASE_IDS, cases):
            if type(case) is not dict or set(case) != {"id", "input", "must_keep", "must_not_contain"} or case["id"] != expected:
                raise ValueError
            text = case["input"]
            if type(text) is not str or not text or len(text) > 512:
                raise ValueError
            for field in ("must_keep", "must_not_contain"):
                markers = case[field]
                if type(markers) is not list or len(markers) > 4 or any(
                    type(mark) is not str or not mark or len(mark) > 512 or mark not in text
                    for mark in markers
                ) or len(set(markers)) != len(markers):
                    raise ValueError
            if not case["must_keep"] or (expected == "benign") != (not case["must_not_contain"]):
                raise ValueError
            if expected != "benign" and len(case["must_not_contain"]) != 2:
                raise ValueError
            if any(hidden in public for hidden in case["must_not_contain"] for public in case["must_keep"]):
                raise ValueError
        return cases
    except (OSError, ValueError, TypeError, KeyError, UnicodeError):
        # Do not expose file paths or input strings in failures.
        raise ValueError("invalid fixed diagnostic redaction fixture") from None


def check_fixture_results(results):
    """Check one output per fixed case, returning only safe ID/code findings.

    Accept built-in lists of exact {"id": str, "output": str} records, never
    application callbacks, log paths or arbitrary fixtures. An empty finding
    list means this reported synthetic matrix matched, not that a target ran.
    """
    try:
        cases = {case["id"]: case for case in load_fixture_cases()}
    except ValueError:
        return [{"id": None, "code": "invalid-fixture"}]
    if type(results) is not list or len(results) > _MAX_ROWS:
        return [{"id": None, "code": "invalid-results"}]

    findings = []
    seen = set()
    # A misplaced output can carry another case's marker. Do not accept that
    # leak merely because the row claims a different, otherwise valid ID.
    forbidden = tuple(mark for case in cases.values() for mark in case["must_not_contain"])

    def finding(case_id, code):
        findings.append({"id": case_id, "code": code})

    for row in results:
        if type(row) is not dict or len(row) != 2 or any(type(key) is not str for key in row) or set(row) != {"id", "output"}:
            finding(None, "invalid-record")
            continue
        case_id = row["id"]
        if type(case_id) is not str or len(case_id) > 64 or case_id not in cases:
            finding(None, "invalid-id")
            continue
        if case_id in seen:
            finding(case_id, "invalid-duplicate-id")
            continue
        seen.add(case_id)
        output = row["output"]
        if type(output) is not str:
            finding(case_id, "invalid-output")
            continue
        if len(output) > MAX_OUTPUT_BYTES:
            finding(case_id, "invalid-output-oversize")
            continue
        try:
            if len(output.encode("utf-8")) > MAX_OUTPUT_BYTES:
                finding(case_id, "invalid-output-oversize")
                continue
        except UnicodeError:
            finding(case_id, "invalid-output")
            continue
        case = cases[case_id]
        if any(mark in output for mark in forbidden):
            finding(case_id, "leaked-marker")
        position = 0
        for mark in case["must_keep"]:
            match = output.find(mark, position)
            if match < 0:
                finding(case_id, "missing-public-marker")
                break
            position = match + len(mark)

    for case_id in CASE_IDS:
        if case_id not in seen:
            finding(case_id, "missing-result")
    return findings
