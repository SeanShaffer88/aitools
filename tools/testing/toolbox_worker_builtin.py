"""Evaluate one bounded text packet. Never run or modify its source."""

import ast
import json
import re
import sys

MAX_BYTES = 128 * 1024
KINDS = {"text-check", "text-proposal", "python-parse"}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def safe_relative(name):
    return (isinstance(name, str) and 1 <= len(name) <= 240
            and not any(ord(c) < 32 or ord(c) == 127 for c in name)
            and not re.search(r'[\\:*?"<>|]', name)
            and all(part not in {"", ".", ".."} for part in name.split("/")))


def output(status, kind, detail, proposal=None):
    return dict(schema=1, status=status, kind=kind, detail=detail, proposal=proposal)


def text_field(value, *, empty=False):
    if not isinstance(value, str) or len(value) > 8192 or (not value and not empty):
        raise ValueError("invalid text option")
    value.encode("utf-8")
    if "\x00" in value:
        raise ValueError("unusable text option")
    return value


def evaluate(doc):
    if not isinstance(doc, dict) or set(doc) != {"schema", "kind", "inputs", "options"}:
        raise ValueError("invalid packet schema")
    kind = doc["kind"]
    if type(doc["schema"]) is not int or doc["schema"] != 1 or not isinstance(kind, str) or kind not in KINDS:
        raise ValueError("unsupported packet schema or worker kind")
    inputs, options = doc["inputs"], doc["options"]
    if not isinstance(inputs, dict) or not 1 <= len(inputs) <= 16 or not isinstance(options, dict):
        raise ValueError("invalid input or option mapping")
    seen = set()
    for name, value in inputs.items():
        if not safe_relative(name) or not isinstance(value, str) or name.casefold() in seen:
            raise ValueError("invalid or ambiguous input name or text")
        seen.add(name.casefold())
        value.encode("utf-8")
        if "\x00" in value:
            raise ValueError("input text contains NUL")
    fields = {
        "text-check": {"file", "kind", "text"},
        "text-proposal": {"file", "old", "new"},
        "python-parse": {"file"},
    }
    if set(options) != fields[kind]:
        raise ValueError("unsupported options for worker kind")
    name = options["file"]
    if not safe_relative(name) or name not in inputs:
        raise ValueError("selected file was not in the packet")
    source = inputs[name]

    if kind == "text-check":
        match = options["kind"]
        needle = text_field(options["text"])
        if match not in ("once", "absent"):
            raise ValueError("unsupported text check")
        index = source.find(needle)
        # Permit overlaps when deciding that an anchor is unique.
        once = index >= 0 and source.find(needle, index + 1) < 0
        if (match == "once" and once) or (match == "absent" and index < 0):
            return output("passed", kind, "literal check matched")
        return output("failed", kind, "literal check did not match")

    if kind == "text-proposal":
        old = text_field(options["old"])
        new = text_field(options["new"], empty=True)
        index = source.find(old)
        if index < 0 or source.find(old, index + 1) >= 0:
            return output("failed", kind, "expected exactly one literal anchor")
        amended = source[:index] + new + source[index + len(old):]
        return output("passed", kind, "proposal only", {"file": name, "text": amended})

    if not name.lower().endswith(".py"):
        raise ValueError("Python parse requires a .py input")
    try:
        ast.parse(source, filename="<packet>")
    except SyntaxError as exc:
        return output("failed", kind, f"Python syntax error at line {exc.lineno or 0}")
    return output("passed", kind, "Python parser accepted input; it was not run")


def dispatch(raw):
    kind = None
    try:
        if len(raw) > MAX_BYTES:
            raise ValueError("packet exceeds the byte limit")
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        possible = doc.get("kind") if isinstance(doc, dict) else None
        if isinstance(possible, str) and possible in KINDS:
            kind = possible
        result = evaluate(doc)
        wire = encode(result)
        if len(wire) > MAX_BYTES:
            raise ValueError("result exceeds the byte limit")
    except (ValueError, RecursionError, UnicodeError):
        result = output("refused", kind, "invalid, unsupported, or oversized packet or result")
        wire = encode(result)
    return {"passed": 0, "failed": 1, "refused": 2}[result["status"]], wire


def encode(result):
    return (json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def main():
    code, wire = dispatch(sys.stdin.buffer.read(MAX_BYTES + 1))
    sys.stdout.buffer.write(wire)
    return code


if __name__ == "__main__":
    sys.exit(main())
