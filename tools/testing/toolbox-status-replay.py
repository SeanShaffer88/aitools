"""Replay one bounded local workstream history. Never execute or authorize work."""
import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

MAX_BYTES = 256 * 1024
MAX_EVENTS = 512
MAX_MILESTONES = 32
SHA = re.compile(r"[0-9a-f]{64}\Z")
REV = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}\Z")
CONTEXT = {"checkout_sha256", "source_revision", "plan_sha256"}
BASE = CONTEXT | {"seq", "attempt", "kind"}
EXTRAS = {
    "queue": set(), "start": set(), "block": set(), "cancel": set(),
    "stale": set(), "restart": set(),
    "verify": {"evidence_sha256"},
    "request": {"decision_id", "proposal_sha256"},
    "approve": {"decision_id", "proposal_sha256", "evidence_sha256"},
    "reject": {"decision_id", "proposal_sha256", "evidence_sha256"},
}
TRANSITIONS = {
    "start": ({"queued"}, "running"),
    "block": ({"running"}, "blocked"),
    "cancel": ({"queued", "running", "blocked"}, "cancelled"),
    "stale": ({"queued", "running", "blocked", "verified"}, "stale"),
    "verify": ({"running"}, "verified"),
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def match(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def context(obj):
    require(isinstance(obj, dict) and CONTEXT <= obj.keys(), "invalid_context")
    result = {k: obj[k] for k in sorted(CONTEXT)}
    require(match(SHA, result["checkout_sha256"])
            and match(SHA, result["plan_sha256"])
            and match(REV, result["source_revision"]), "invalid_context")
    return result


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate_key")
        result[key] = value
    return result


def bad_constant(_):
    raise ValueError("invalid_json_constant")


def load(raw):
    require(len(raw) <= MAX_BYTES, "ledger_limit")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs,
                          parse_constant=bad_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("invalid_json") from exc


def milestone_pins(items, required):
    """Parse independently reviewed per-attempt observation pins."""
    require(len(items) <= MAX_EVENTS, "milestone_pin_limit")
    pins = {}
    for item in items:
        require(isinstance(item, str), "invalid_milestone_pin")
        parts = item.split(":", 2)
        require(len(parts) == 3 and re.fullmatch(r"[1-9][0-9]{0,2}", parts[0])
                and int(parts[0]) <= MAX_EVENTS and parts[1] in required
                and match(SHA, parts[2]), "invalid_milestone_pin")
        key = (int(parts[0]), parts[1])
        require(key not in pins, "duplicate_milestone_pin")
        pins[key] = parts[2]
    require(len(set(pins.values())) == len(pins), "duplicate_milestone_evidence")
    return pins


def replay(document, expected, reviewed_evidence, required_milestones=(),
           reviewed_milestones=()):
    """Return only a derived display state for independently pinned inputs."""
    expected = context(expected)
    require(all(match(SHA, d) for d in reviewed_evidence), "invalid_evidence_pin")
    require(isinstance(document, dict) and document.keys() == {"schema", "events"}
            and document["schema"] in ("local-status/v1", "local-status/v2"),
            "invalid_schema")
    milestone_mode = document["schema"] == "local-status/v2"
    require(isinstance(required_milestones, (tuple, list))
            and isinstance(reviewed_milestones, (tuple, list)), "invalid_milestone_policy")
    required = tuple(required_milestones)
    require((milestone_mode and 1 <= len(required) <= MAX_MILESTONES
             and all(match(ID, name) for name in required)
             and len(set(required)) == len(required))
            or (not milestone_mode and not required and not reviewed_milestones),
            "invalid_milestone_policy")
    pins = milestone_pins(reviewed_milestones, required)
    require(set(pins.values()).isdisjoint(reviewed_evidence), "duplicate_evidence_pin")
    events = document["events"]
    require(isinstance(events, list) and 1 <= len(events) <= MAX_EVENTS,
            "invalid_event_count")
    state, current, attempt = None, None, 0
    decisions = {}
    verification = None
    used_evidence = set()
    observations = []
    used_pins = set()

    def reviewed(value, allowed=reviewed_evidence):
        require(match(SHA, value) and value in allowed,
                "missing_reviewed_evidence")
        require(value not in used_evidence, "duplicate_evidence")
        used_evidence.add(value)

    def expire():
        for item in decisions.values():
            item["status"] = "stale"

    for seq, event in enumerate(events, 1):
        require(isinstance(event, dict), "invalid_event")
        kind = event.get("kind")
        allowed_fields = EXTRAS.get(kind) if isinstance(kind, str) else None
        if milestone_mode and kind == "observe":
            allowed_fields = {"milestone_id", "evidence_sha256"}
        require(allowed_fields is not None
                and event.keys() == BASE | allowed_fields, "invalid_event_fields")
        require(type(event["seq"]) is int and event["seq"] == seq,
                "invalid_sequence")
        require(type(event["attempt"]) is int, "invalid_attempt")
        observed = context(event)
        if kind in {"queue", "restart"}:
            require((kind == "queue" and seq == 1) or (
                kind == "restart" and state in {"blocked", "cancelled", "stale", "verified"}),
                "invalid_restart")
            require(event["attempt"] == attempt + 1, "invalid_attempt")
            expire()
            observations.clear()
            current, attempt, state, verification = observed, attempt + 1, "queued", None
            continue
        require(event["attempt"] == attempt and current is not None,
                "invalid_attempt")
        require(current == observed, "foreign_or_stale_context")
        if kind == "observe":
            require(state == "running", "inactive_milestone")
            index = len(observations)
            name = event["milestone_id"]
            require(index < len(required) and name == required[index],
                    "unexpected_milestone")
            pin = pins.get((attempt, name))
            require(pin is not None and event["evidence_sha256"] == pin,
                    "missing_or_wrong_milestone_pin")
            reviewed(event["evidence_sha256"], {pin})
            used_pins.add((attempt, name))
            observations.append(name)
        elif kind in TRANSITIONS:
            allowed, target = TRANSITIONS[kind]
            require(state in allowed, "invalid_transition")
            if kind == "verify":
                require(not milestone_mode or tuple(observations) == required,
                        "required_milestones_incomplete")
                reviewed(event["evidence_sha256"])
                verification = event["evidence_sha256"]
            if kind in {"stale", "cancel"}:
                expire()
                verification = None
                observations.clear()
            state = target
        else:
            require(state in {"queued", "running", "blocked"}, "inactive_decision")
            name = event["decision_id"]
            proposal = event["proposal_sha256"]
            require(match(ID, name) and match(SHA, proposal), "invalid_decision")
            if kind == "request":
                require(name not in decisions, "duplicate_decision")
                decisions[name] = {"status": "pending", "attempt": attempt,
                                   "proposal_sha256": proposal}
            else:
                item = decisions.get(name)
                require(item is not None and item["status"] == "pending"
                        and item["attempt"] == attempt
                        and item["proposal_sha256"] == proposal, "stale_or_wrong_decision")
                reviewed(event["evidence_sha256"])
                item["status"] = "approved" if kind == "approve" else "rejected"
                item["evidence_sha256"] = event["evidence_sha256"]

    require(used_pins == set(pins), "unused_milestone_pin")
    current_match = current == expected
    if not current_match:
        state, verification = "stale", None
        expire()
        observations.clear()
    result = {"schema": "local-status-view/v2" if milestone_mode else "local-status-view/v1",
            "state": state,
            "context_matches": current_match, "attempt": attempt, "event_count": len(events),
            "decisions": decisions, "verification_sha256": verification,
            "authority": "none", "classification": "reviewed-reported-evidence"}
    if milestone_mode:
        result.update(required_milestones=list(required),
                      observed_milestones=observations,
                      milestones_complete=tuple(observations) == required)
    return result


def checked_path(path):
    """Inspect ancestors in root-first order without resolving links."""
    path = Path(path)
    require(path.is_absolute() and ".." not in path.parts, "invalid_local_path")
    if os.name == "nt":
        require(re.fullmatch(r"[A-Za-z]:", path.drive) is not None
                and all(":" not in part and not part.endswith((".", " "))
                        and not re.fullmatch(
                            r"(?i)(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\..*)?", part)
                        for part in path.parts[1:]), "invalid_local_path")
        # Fixed drives only: refuse UNC, mapped network and removable roots.
        import ctypes
        drive_type = ctypes.windll.kernel32.GetDriveTypeW
        drive_type.argtypes = [ctypes.c_wchar_p]
        drive_type.restype = ctypes.c_uint
        require(drive_type(path.anchor) == 3, "invalid_local_path")
    for part in reversed(path.parents):
        info = part.lstat()
        require(stat.S_ISDIR(info.st_mode) and not reparse(info), "invalid_ancestor")
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not reparse(info), "invalid_file")
    return path, info


def reparse(info):
    return bool(getattr(info, "st_file_attributes", 0)
                & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def read_ledger(path):
    path, expected = checked_path(path)
    require(expected.st_size <= MAX_BYTES, "ledger_limit")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and not reparse(before), "invalid_file")
        require(before.st_size <= MAX_BYTES, "ledger_limit")
        identity = lambda info: (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        require(identity(expected) == identity(before), "ledger_changed")
        raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
        _, observed = checked_path(path)
        require(len(raw) <= MAX_BYTES, "ledger_limit")
        require(len(raw) == before.st_size and identity(before) == identity(after)
                and identity(after) == identity(observed), "ledger_changed")
    return raw


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger", type=Path)
    p.add_argument("--reviewed-ledger-sha256", required=True)
    p.add_argument("--expected-checkout-sha256", required=True)
    p.add_argument("--expected-source-revision", required=True)
    p.add_argument("--expected-plan-sha256", required=True)
    p.add_argument("--reviewed-evidence-sha256", action="append", default=[])
    p.add_argument("--required-milestone", action="append", default=[])
    p.add_argument("--reviewed-milestone", action="append", default=[],
                   metavar="ATTEMPT:ID:SHA256")
    a = p.parse_args()
    try:
        raw = read_ledger(a.ledger)
        require(match(SHA, a.reviewed_ledger_sha256)
                and hashlib.sha256(raw).hexdigest() == a.reviewed_ledger_sha256,
                "ledger_digest_mismatch")
        result = replay(load(raw), {
            "checkout_sha256": a.expected_checkout_sha256,
            "source_revision": a.expected_source_revision,
            "plan_sha256": a.expected_plan_sha256,
        }, set(a.reviewed_evidence_sha256), a.required_milestone,
            a.reviewed_milestone)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc) if isinstance(exc, ValueError) else "read_error",
                          "authority": "none"}))
        return 2
    print(json.dumps(result, sort_keys=True))
    if result["schema"] == "local-status-view/v2":
        return 0 if (result["context_matches"] and result["state"] == "verified"
                     and result["milestones_complete"]) else 1
    return 0 if result["context_matches"] and result["state"] != "stale" else 1


if __name__ == "__main__":
    sys.exit(main())
