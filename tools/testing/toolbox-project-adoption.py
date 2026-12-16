"""Inspect Toolbox onboarding files in explicitly approved projects."""
import argparse
import json
import os
from pathlib import Path
import re
import stat

from toolbox_run_control import real_path

BEGIN = "<!-- toolbox-contract:begin -->"
END = "<!-- toolbox-contract:end -->"
GUIDE = "https://github.com/SeanShaffer88/aitools/blob/main/docs/LOCAL-TOOLBOX.md"
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(" + re.escape(GUIDE) + r"\)")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
PART = re.compile(r"[A-Za-z0-9_. -]{1,80}")
DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])", re.I)


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def load(path):
    with real_path(path).open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("inventory exceeds 64 KiB")
    cfg = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if (type(cfg) is not dict or set(cfg) != {"schema", "projects"}
            or type(cfg["schema"]) is not int or cfg["schema"] != 1
            or not isinstance(cfg["projects"], list) or not 1 <= len(cfg["projects"]) <= 128):
        raise ValueError("expected schema 1 and 1 to 128 projects")
    names = set()
    for row in cfg["projects"]:
        if not isinstance(row, dict) or set(row) not in (
                {"name", "root"}, {"name", "root", "gate"}):
            raise ValueError("project requires a name and root, with optional gate")
        name, root = row["name"], row["root"]
        if (not isinstance(name, str) or not NAME.fullmatch(name)
                or name.casefold() in names):
            raise ValueError("invalid or duplicate project name")
        names.add(name.casefold())
        if (not isinstance(root, str) or not Path(root).is_absolute()
                or ".." in Path(root).parts
                or (os.name == "nt" and (Path(root).drive.startswith("\\\\") or ":" in root[2:]))):
            raise ValueError("project root must be an absolute local path")
        if "gate" in row:
            gate = row["gate"]
            if (not isinstance(gate, str) or len(gate) > 250
                    or not all(PART.fullmatch(x) and not x.startswith(" ")
                               and not x.endswith((" ", "."))
                               and not DEVICE.fullmatch(x.split(".", 1)[0].rstrip())
                               for x in gate.split("/"))):
                raise ValueError("gate must be an exact relative file path without traversal")
    return cfg["projects"]


def filespec(root, parts):
    path = root
    for i, name in enumerate(parts):
        path /= name
        try:
            info = path.lstat()
        except FileNotFoundError:
            return "absent", None
        except OSError:
            return "unknown", None
        kind = stat.S_ISREG if i == len(parts) - 1 else stat.S_ISDIR
        if (not kind(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
                or (i == len(parts) - 1 and info.st_nlink != 1)):
            return "unknown", None
    return "present", path


def handoff(root):
    state, path = filespec(root, ("AGENTS.md",))
    if state != "present":
        return state
    try:
        with path.open("rb") as stream:
            raw = stream.read(262145)
        if len(raw) > 262144:
            return "unknown"
        lines = raw.decode("utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return "unknown"
    if lines.count(BEGIN) != 1 or lines.count(END) != 1:
        return "absent"
    start, stop = lines.index(BEGIN), lines.index(END)
    if start >= stop or not LINK.search("\n".join(lines[start + 1:stop])):
        return "absent"
    return "present"


def inspect(row):
    report = {"project": row["name"], "handoff": "unknown", "gate_file": "unknown",
              "gate_executed": False, "gate_passed": None}
    try:
        root = real_path(row["root"], directory=True)
    except (ValueError, OSError):
        return report
    report["handoff"] = handoff(root)
    if "gate" in row:
        report["gate_file"] = filespec(root, row["gate"].split("/"))[0]
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--inventory", required=True, type=Path)
    args = p.parse_args()
    try:
        projects = load(args.inventory)
    except (OSError, ValueError, RecursionError) as exc:
        reason = "inventory unavailable" if isinstance(exc, OSError) else "invalid inventory; see schema"
        print(json.dumps({"schema": 1, "status": "refused", "reason": reason}))
        return 2
    print(json.dumps({"schema": 1, "status": "inspected", "projects": [inspect(x) for x in projects]},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
