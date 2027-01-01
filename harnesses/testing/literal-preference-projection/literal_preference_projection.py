"""Bounded in-memory projection of reviewed literal preference records.

No filesystem, network, evaluation, process inspection or authority checks.
"""
import json
import re

MAX_BYTES = 1024 * 1024
MAX_LINES = 8192
MAX_ROW_BYTES = 4096
MAX_KEYS = 32
MAX_ENUM_VALUES = 16
_KEY = re.compile(r"[A-Za-z0-9_.-]{1,128}\Z")
_ENUM = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")
# The record consists entirely of a JSON string key and one JSON-like scalar.
# Validate strict string escape shape separately from literal decoding.
_STRING = r'"(?:[^"\\\x00-\x1f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"'
_ROW = re.compile(
    r'[ \t]*user_pref[ \t]*\([ \t]*(' + _STRING + r')[ \t]*,[ \t]*('
    + _STRING + r'|true|false|-?(?:0|[1-9][0-9]{0,10}))[ \t]*\);[ \t]*\Z'
)


def _hold(code):
    return {"status": "held", "code": code}


def _allowed(value):
    return (
        type(value) is str and _ENUM.fullmatch(value) is not None
        or type(value) is int and -(2**31) <= value < 2**31
    )


def _valid_contract(contract):
    if type(contract) is not dict or not 1 <= len(contract) <= MAX_KEYS:
        return False
    for key, rule in contract.items():
        if type(key) is not str or not _KEY.fullmatch(key):
            return False
        if type(rule) is str and rule in ("bool", "presence-string"):
            continue
        if type(rule) is not tuple or not 1 <= len(rule) <= MAX_ENUM_VALUES:
            return False
        if not all(_allowed(value) for value in rule):
            return False
        if len(set(rule)) != len(rule) or len({type(v) for v in rule}) != 1:
            return False
    return True


def project(raw, contract):
    """Return only trusted contract keys and finite values, or a fixed hold code.

    A contract is reviewed caller-owned data: key -> 'bool', 'presence-string',
    or a homogeneous tuple of allowed signed 32-bit ints or ASCII enum tokens.
    Unknown valid literal records are ignored. All malformed records and all
    duplicate decoded keys refuse the entire observation; no partial output.
    """
    if not _valid_contract(contract):
        return _hold("invalid-contract")
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_BYTES:
        return _hold("input-size-or-type")
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeError:
        return _hold("invalid-encoding")
    # Explicit newlines only; do not let splitlines reclassify Unicode values or
    # control characters as line separators.
    lines = text.split("\n")
    if len(lines) > MAX_LINES:
        return _hold("line-limit")
    values = {key: {"state": "absent"} for key in contract}
    seen = set()
    for line in lines:
        if line.endswith("\r"):
            line = line[:-1]
        if len(line.encode("utf-8")) > MAX_ROW_BYTES:
            return _hold("row-limit")
        trimmed = line.strip(" \t")
        if not trimmed or trimmed.startswith("//"):
            continue
        match = _ROW.fullmatch(line)
        if match is None:
            return _hold("invalid-record")
        try:
            key = json.loads(match[1])
            value = json.loads(match[2])
        except (ValueError, UnicodeError):
            return _hold("invalid-record")
        # Decode before duplicate and allowlist comparison. Escaped aliases
        # must not conceal a known key; no key or value appears in a hold.
        if not key or len(key) > 512 or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in key):
            return _hold("invalid-record")
        if type(value) is int and not -(2**31) <= value < 2**31:
            return _hold("invalid-record")
        if type(value) is str and any(0xD800 <= ord(c) <= 0xDFFF for c in value):
            return _hold("invalid-record")
        if key in seen:
            return _hold("duplicate-key")
        seen.add(key)
        if key not in contract:
            continue
        rule = contract[key]
        if rule == "presence-string":
            if type(value) is not str:
                return _hold("invalid-selected-value")
            values[key] = {"state": "present"}
        elif rule == "bool":
            if type(value) is not bool:
                return _hold("invalid-selected-value")
            values[key] = {"state": "present", "value": value}
        else:
            if type(value) is not type(rule[0]) or value not in rule:
                return _hold("invalid-selected-value")
            values[key] = {"state": "present", "value": value}
    return {"status": "observed", "values": values}
