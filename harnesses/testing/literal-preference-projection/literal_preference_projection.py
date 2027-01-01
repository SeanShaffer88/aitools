"""Bounded in-memory projection of reviewed literal preference records.

No filesystem, network, evaluation, process inspection or authority checks.
"""
from dataclasses import dataclass
import hashlib
import json
import re

MAX_BYTES = 1024 * 1024
MAX_LINES = 8192
MAX_ROW_BYTES = 4096
MAX_KEYS = 32
MAX_ENUM_VALUES = 16
MAX_JSON_DEPTH = 32
MAX_LIST_ITEMS = 512
MAX_ITEM_CHARS = 256
MAX_PATH_COMPONENTS = 8
_KEY = re.compile(r"[A-Za-z0-9_.-]{1,128}\Z")
_ENUM = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")
# The record consists entirely of a JSON string key and one JSON-like scalar.
# Validate strict string escape shape separately from literal decoding.
_STRING = r'"(?:[^"\\\x00-\x1f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"'
_ROW = re.compile(
    r'[ \t]*user_pref[ \t]*\([ \t]*(' + _STRING + r')[ \t]*,[ \t]*('
    + _STRING + r'|true|false|-?(?:0|[1-9][0-9]{0,10}))[ \t]*\);[ \t]*\Z'
)


@dataclass(frozen=True)
class JsonListRule:
    """Reviewed exact object-key path and one known synthetic list ID.

    The optional digest fingerprints the entire decoded JSON string; enable
    only if that digest is separately approved for disclosure.
    """
    path: tuple[str, ...]
    target: str
    include_digest: bool = False


def _valid_list_rule(rule):
    return (
        type(rule) is JsonListRule
        and type(rule.path) is tuple
        and 1 <= len(rule.path) <= MAX_PATH_COMPONENTS
        and all(type(part) is str and _KEY.fullmatch(part) for part in rule.path)
        and type(rule.target) is str
        and _ENUM.fullmatch(rule.target) is not None
        and type(rule.include_digest) is bool
    )


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("non-finite literal")


# Numbers are only syntax-validated by the JSON parser. We never project
# numbers from embedded JSON, so do not convert huge integers or infinity.
_JSON_NUMBER = object()


def _number_token(_):
    return _JSON_NUMBER


def _bounded_json_depth(text):
    depth = 0
    quoted = False
    escape = False
    for ch in text:
        if quoted:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                quoted = False
        elif ch == '"':
            quoted = True
        elif ch in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise ValueError("depth")
        elif ch in "]}":
            depth -= 1
            if depth < 0:
                raise ValueError("depth")
    if quoted or depth != 0:
        raise ValueError("framing")


def _validate_json_strings(node):
    # Validate all strings, including unknown fields and object keys, so an
    # unpaired surrogate cannot hide in content outside the selected path.
    pending = [node]
    while pending:
        item = pending.pop()
        if type(item) is str:
            item.encode("utf-8", errors="strict")
        elif type(item) is dict:
            pending.extend(item.keys())
            pending.extend(item.values())
        elif type(item) is list:
            pending.extend(item)


def _project_list(value, rule):
    if type(value) is not str:
        raise ValueError("type")
    raw_json = value.encode("utf-8", errors="strict")
    if not 1 <= len(raw_json) <= MAX_ROW_BYTES:
        raise ValueError("size")
    _bounded_json_depth(value)
    node = json.loads(
        value, object_pairs_hook=_unique_object,
        parse_constant=_reject_constant,
        parse_int=_number_token, parse_float=_number_token,
    )
    _validate_json_strings(node)
    for part in rule.path:
        if type(node) is not dict or part not in node:
            raise ValueError("path")
        node = node[part]
    if type(node) is not list or len(node) > MAX_LIST_ITEMS:
        raise ValueError("list")
    seen = set()
    index = -1
    for i, item in enumerate(node):
        if (type(item) is not str or not 1 <= len(item) <= MAX_ITEM_CHARS
                or any(ord(ch) < 32 for ch in item) or item in seen):
            raise ValueError("item")
        seen.add(item)
        if item == rule.target:
            index = i
    result = {
        "state": "present", "list_count": len(node),
        "target_count": int(index >= 0), "target_index": index,
        "target_first": index == 0,
        "target_last": index >= 0 and index == len(node) - 1,
    }
    if rule.include_digest:
        result["sha256"] = hashlib.sha256(raw_json).hexdigest()
    return result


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
        if _valid_list_rule(rule):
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
    a homogeneous tuple of allowed signed 32-bit ints or ASCII enum tokens,
    or a reviewed JsonListRule for a string containing bounded strict JSON.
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
        elif type(rule) is JsonListRule:
            try:
                values[key] = _project_list(value, rule)
            except (ValueError, UnicodeError, RecursionError):
                return _hold("invalid-selected-json-list")
        else:
            if type(value) is not type(rule[0]) or value not in rule:
                return _hold("invalid-selected-value")
            values[key] = {"state": "present", "value": value}
    return {"status": "observed", "values": values}
