#!/usr/bin/env python3
"""Validate the shape of one synthetic Move trace. Never moves or deletes files."""
import argparse
import json
from pathlib import Path
import re
import stat
import sys

LIMIT = 16384
TOKEN = re.compile(r"[A-Za-z0-9_-]{1,40}", re.ASCII)
DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)


class Invalid(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise Invalid(reason)


def fields(record, names):
    require(type(record) is dict and record.keys() == set(names.split()), "unexpected fields")


def token(value):
    return isinstance(value, str) and TOKEN.fullmatch(value) is not None


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, "duplicate JSON key")
        obj[key] = value
    return obj


def replay(data):
    require(0 < len(data) <= LIMIT, "empty or oversized trace")
    require(data.endswith(b"\n"), "possible torn final record")
    lines = data.decode("utf-8").split("\n")[:-1]
    require(1 <= len(lines) <= 40, "bad record count")
    step, seen = "plan", set()
    for seq, line in enumerate(lines, 1):
        try:
            rec = json.loads(line, object_pairs_hook=unique_object)
            require(type(rec) is dict and type(rec.get("seq")) is int
                    and rec["seq"] == seq, "missing, duplicate or reordered sequence")
            kind = rec.get("event")
            if seq == 1:
                fields(rec, "schema job seq event source targets sha256")
                require(kind == "plan" and type(rec["schema"]) is int
                        and rec["schema"] == 1 and token(rec["job"]), "invalid plan")
                job, source, targets, digest = (rec[k] for k in ("job", "source", "targets", "sha256"))
                require(token(source) and type(targets) is list and 1 <= len(targets) <= 16
                        and all(token(x) for x in targets), "invalid identities")
                ids = set(targets)
                require(len(ids) == len(targets) and source not in ids, "identity alias")
                require(isinstance(digest, str) and DIGEST.fullmatch(digest), "invalid digest")
                step = "target"
                continue
            require(rec.get("job") == job, "wrong job")
            if step == "target" and kind == "verified":
                fields(rec, "job seq event target sha256")
                dest = rec["target"]
                require(token(dest) and dest in ids and dest not in seen and rec["sha256"] == digest,
                        "unknown, duplicate or mismatched target")
                seen.add(dest)
                if seen == ids:
                    step = "recheck"
            elif step == "recheck" and kind == "recheck":
                fields(rec, "job seq event source targets sha256")
                require(rec["source"] == source and rec["targets"] == targets
                        and rec["sha256"] == digest, "changed identity, order or digest")
                step = "intent"
            elif step == "intent" and kind == "intent":
                fields(rec, "job seq event")
                step = "acknowledgement"
            elif step == "acknowledgement" and kind == "acknowledgement":
                fields(rec, "job seq event")
                step = "observation"
            elif step == "observation" and kind == "observation":
                fields(rec, "job seq event source_absent targets sha256")
                require(rec["source_absent"] is True and rec["targets"] == targets
                        and rec["sha256"] == digest, "disposition not confirmed or destination changed")
                step = "complete"
            else:
                raise Invalid("unexpected transition")
        except (ValueError, RecursionError) as error:
            # Do not echo imported text, paths, credentials, or control codes.
            message = str(error) if isinstance(error, Invalid) else "invalid JSON"
            raise Invalid(f"record {seq}: {message}") from None
    return {"schema": 1, "synthetic": True, "status": "complete" if step == "complete" else "incomplete",
            "next_expected": None if step == "complete" else step}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    try:
        if not stat.S_ISREG(args.trace.stat().st_mode):
            raise Invalid("trace is not a regular file")
        with args.trace.open("rb") as stream:
            result = replay(stream.read(LIMIT + 1))
    except (OSError, ValueError) as error:
        message = str(error) if isinstance(error, Invalid) else "could not read or decode trace"
        print(json.dumps({"schema": 1, "synthetic": True, "status": "invalid", "reason": message}))
        return 2
    print(json.dumps(result))
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
