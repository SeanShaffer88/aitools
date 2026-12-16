#!/usr/bin/env python3
"""Plan or run one allowlisted, offline evidence check."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parent
CATALOG = HERE.parents[1] / "fixtures" / "testing" / "local-helper-handoff" / "recipes.json"
REQUEST_BYTES = 8192
OUTPUT_BYTES = 65536
INPUT_BYTES = 8 * 1024 * 1024
TOKEN = re.compile(r"[a-z0-9][a-z0-9-]{0,39}", re.ASCII)
DOS_NAME = re.compile(r"(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])", re.IGNORECASE)
SEGMENT = re.compile(r"[A-Za-z0-9 _.-]{1,100}", re.ASCII)
HANDLERS = {
    "junit-evidence": ("check-junit-evidence.py", {"report", "required"}),
    "gate-failure-brief": ("failure-brief.py", {"run", "log", "revision"}),
}


def unique(pairs):
    value = dict(pairs)
    if len(pairs) != len(value):
        raise ValueError("duplicate request field")
    return value


def request(path):
    with path.open("rb") as stream:
        raw = stream.read(REQUEST_BYTES + 1)
    if len(raw) > REQUEST_BYTES:
        raise ValueError("request too large")
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if (not isinstance(value, dict)
            or set(value) != {"version", "job_kind", "platform", "scope", "inputs"}
            or type(value["version"]) is not int or value["version"] != 1
            or not isinstance(value["inputs"], dict)
            or not all(isinstance(value[k], str) and TOKEN.fullmatch(value[k])
                       for k in ("job_kind", "platform", "scope"))):
        raise ValueError("use a version 1 request with exact selectors and input fields")
    return value


def input_file(root, value):
    if not isinstance(value, str) or len(value) > 512:
        raise ValueError("input must be a short relative file path")
    path = PurePosixPath(value)
    parts = value.split("/")
    if path.is_absolute() or not all(
        SEGMENT.fullmatch(part) and part not in {".", ".."}
        and not DOS_NAME.fullmatch(part.split(".", 1)[0].rstrip())
        and not part.endswith((" ", ".")) for part in parts
    ):
        raise ValueError("input must stay beside the request; links and traversal are refused")
    target = root
    for part in parts:
        target /= part
        info = target.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("linked input is not supported")
    if not target.resolve().is_relative_to(root) or not stat.S_ISREG(info.st_mode):
        raise ValueError("input must be a regular file beside the request")
    if info.st_size > INPUT_BYTES:
        raise ValueError("input file is too large")
    return str(target)


def child(name, *args):
    # No PATH search, shell, request-supplied script, or inherited credentials.
    env = {k: os.environ[k] for k in ("SystemRoot", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR")
           if k in os.environ}
    result = subprocess.run([sys.executable, "-I", str(HERE / name), *args],
                            cwd=HERE, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=20, check=False)
    if len(result.stdout) + len(result.stderr) > OUTPUT_BYTES:
        raise ValueError("helper response too large")
    return result


def handoff(path, run):
    req = request(path)
    dispatch = child("tool-dispatcher.py", "--catalog", str(CATALOG),
                     "--job-kind", req["job_kind"], "--platform", req["platform"],
                     "--scope", req["scope"], "--bench", "offline")
    plan = json.loads(dispatch.stdout)
    if plan.get("status") != "recommended":
        return 2, {"status": plan.get("status", "invalid-plan"), "executed": False}
    name = plan["recipe_id"]
    if name not in HANDLERS:
        raise ValueError("recipe has no runnable adapter")
    script, keys = HANDLERS[name]
    items = req["inputs"]
    if set(items) != keys:
        raise ValueError("input fields do not match the selected recipe")
    root = path.resolve().parent
    if name == "junit-evidence":
        argv = [input_file(root, items[k]) for k in ("report", "required")]
    else:
        sha = items["revision"]
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-fA-F]{40}", sha) or not int(sha, 16):
            raise ValueError("supply a full caller-verified Git commit")
        argv = ["--run", input_file(root, items["run"]), "--log", input_file(root, items["log"]),
                "--revision", sha, "--format", "json"]
    receipt = {"recipe": name, "helper": script, "executed": run,
               "scope": "offline evidence only; no project or release approval"}
    if not run:
        return 0, {**receipt, "status": "planned"}
    result = child(script, *argv)
    if result.returncode not in (0, 1, 2):
        raise ValueError("helper did not complete normally")
    text = result.stdout.decode("utf-8", errors="replace").strip()
    error = result.stderr.decode("utf-8", errors="replace").strip()
    if result.returncode:
        return 1, {**receipt, "status": "check-did-not-pass", "exit_code": result.returncode,
                   "diagnostic": (error or text)[:3000]}
    # A brief describes a failure; running the brief tool does not pass the failed step.
    return 0, {**receipt, "status": "evidence-matched" if name == "junit-evidence" else "brief-ready",
               "exit_code": result.returncode, "result": text if name == "junit-evidence" else json.loads(text)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("request", type=Path)
    parser.add_argument("--run", action="store_true", help="run the selected read-only check, not just plan")
    args = parser.parse_args()
    try:
        code, result = handoff(args.request, args.run)
    except subprocess.TimeoutExpired:
        code, result = 1, {"status": "timeout"}
    except (OSError, ValueError, KeyError, RecursionError, TypeError) as exc:
        code, result = 2, {"status": "invalid-or-unavailable", "reason": str(exc)[:300]}
    print(json.dumps({"version": 1, **result}, ensure_ascii=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
