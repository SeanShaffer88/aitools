#!/usr/bin/env python3
"""Check required JUnit test results offline. Run with --help."""
import argparse
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

LIMIT = 8 * 1024 * 1024
OUTCOMES = {"skipped", "failure", "error"}


def read(path):
    with path.open("rb") as source:
        data = source.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("Input exceeds 8 MiB")
    return data.decode("utf-8-sig")


def check(report, requirements):
    if not isinstance(requirements, list) or not requirements:
        raise ValueError("Expected a nonempty requirements array")
    required = set()
    for pair in requirements:
        if (not isinstance(pair, list) or len(pair) != 2
                or not all(isinstance(part, str) and part.strip() for part in pair)):
            raise ValueError("Expected [classname, name] pairs")
        key = tuple(pair)
        if key in required:
            raise ValueError("Duplicate requirement")
        required.add(key)

    if re.search(r"<!\s*(DOCTYPE|ENTITY)", report, re.IGNORECASE):
        raise ValueError("XML document type and entity declarations are not supported")
    root = ET.fromstring(report)
    if root.tag not in {"testsuites", "testsuite"}:
        raise ValueError("Expected a JUnit testsuite or testsuites root")

    seen = set()
    passed = set()
    problems = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.tag in {"testsuite", "testsuites"}:
            for field in ("failures", "errors", "skipped", "disabled"):
                if field in node.attrib and node.attrib[field] != "0":
                    problems.append(f"Nonzero or invalid suite {field} count")
            for child in node:
                if child.tag in {"testsuite", "testsuites", "testcase"}:
                    if child.tag == "testcase" and node.tag != "testsuite":
                        raise ValueError("Test case outside a testsuite")
                    stack.append(child)
                elif child.tag not in {"properties", "system-out", "system-err"}:
                    raise ValueError("Unsupported element in suite")
        else:
            key = (node.get("classname"), node.get("name"))
            if not all(part and part.strip() for part in key):
                raise ValueError("Every test case needs classname and name")
            if key in seen:
                problems.append(f"Duplicate case: {key!r}")
            seen.add(key)
            tags = {child.tag for child in node}
            if tags - OUTCOMES - {"properties", "system-out", "system-err"}:
                raise ValueError("Unsupported element in case")
            if tags & OUTCOMES or node.get("status", "passed") not in {"passed", "run"}:
                problems.append(f"Non-passing case: {key!r}")
            else:
                passed.add(key)
    for key in sorted(required - passed):
        problems.append(f"Missing passing result: {key!r}")
    return len(required), problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="UTF-8 JUnit XML report")
    parser.add_argument("required", type=Path, help="JSON array of [classname, name] pairs")
    args = parser.parse_args()
    try:
        count, issues = check(read(args.report), json.loads(read(args.required)))
    except (OSError, ValueError, ET.ParseError, RecursionError) as exc:
        print(f"Invalid evidence: {exc}", file=sys.stderr)
        return 1
    if issues:
        for issue in issues[:30]:
            print(issue, file=sys.stderr)
        if len(issues) > 30:
            print(f"{len(issues) - 30} more issues", file=sys.stderr)
        return 1
    print(f"Evidence check passed: {count} required cases reported as passing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
