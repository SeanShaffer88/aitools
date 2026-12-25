#!/usr/bin/env python3
"""Plan and reconcile one operator-authorized Toolbox queue; never execute it."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

MAX_JSON = 256 * 1024
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
OID = re.compile(r"[0-9a-f]{40}\Z")
RECEIPT = re.compile(r"queue-[0-9a-f]{32}\.json\Z")
ROUTES = {"workstream", "queue", "git"}


class Refused(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise Refused(reason)


def pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def decode(raw):
    require(len(raw) <= MAX_JSON, "JSON exceeds its bound")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                      parse_constant=lambda _: require(False, "invalid JSON number"))


def exact(obj, keys, name):
    require(type(obj) is dict and set(obj) == set(keys.split()), "invalid " + name)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def valid_sha(value):
    return type(value) is str and DIGEST.fullmatch(value) and value != "0" * 64


def local(path, directory=False, allow_hardlinks=False):
    require(type(path) is str and len(path) <= 320 and Path(path).is_absolute(), "absolute local path required")
    p = Path(path)
    if os.name == "nt":
        import ctypes
        require(re.fullmatch(r"[a-zA-Z]:", p.drive) and ":" not in str(p)[2:]
                and ctypes.windll.kernel32.GetDriveTypeW(p.anchor) == 3, "fixed local drive required")
    require(".." not in p.parts, "traversal refused")
    for x in (p, *p.parents):
        s = x.lstat()
        require(not stat.S_ISLNK(s.st_mode) and not getattr(s, "st_file_attributes", 0) & 0x400,
                "redirected path refused")
    s = p.lstat()
    require(stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode) and (allow_hardlinks or s.st_nlink == 1),
            "unexpected file type")
    return p.resolve(strict=True)


def bounded(path, limit=MAX_JSON):
    with local(str(path)).open("rb") as src:
        data = src.read(limit + 1)
    require(len(data) <= limit, "input exceeds bound")
    return data


def file_sha(path, allow_hardlinks=False):
    p = local(str(path), allow_hardlinks=allow_hardlinks)
    require(p.stat().st_size <= 256 * 1024 * 1024, "pin file exceeds bound")
    with p.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def pinned(row, allow_hardlinks=False):
    exact(row, "path sha256", "pin")
    require(valid_sha(row["sha256"]), "invalid pin hash")
    p = local(row["path"], allow_hardlinks=allow_hardlinks)
    require(file_sha(p, allow_hardlinks=allow_hardlinks) == row["sha256"], "reviewed pin differs")
    return p


def call(argv, cwd, timeout=120):
    # Only the fixed broker/Git argv built below calls this adapter.  Do not
    # inherit TOOLBOX_CONFIG (it can select an unreviewed route configuration).
    env = {k: v for k, v in os.environ.items() if k.upper() != "TOOLBOX_CONFIG"
           and not k.upper().startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    if Path(argv[0]).name.lower() == "git.exe":
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            # This is an inspection only; no queue can be launched here.
            # Never signal a PID, delete a lease, or infer it is safe to retry.
            raise Refused("bounded broker wait expired; reconcile existing work before any retry") from None
        out.seek(0); err.seek(0)
        stdout, stderr = out.read(MAX_JSON + 1), err.read(MAX_JSON + 1)
    require(len(stdout) <= MAX_JSON and len(stderr) <= MAX_JSON, "broker output exceeded bound")
    return code, stdout, stderr


class Factory:
    def __init__(self, manifest, reviewed_definition=None, invoke=call):
        self.manifest = local(str(manifest))
        self.raw = bounded(self.manifest)
        require(valid_sha(reviewed_definition) and sha(self.raw) == reviewed_definition,
                "independently reviewed definition SHA required before any process")
        self.doc = decode(self.raw)
        exact(self.doc, "schema root revision tree workstream queue state_dir owner_task pins", "factory definition")
        d = self.doc
        require(d["schema"] == "software-factory/v1" and type(d["revision"]) is str and OID.fullmatch(d["revision"])
                and type(d["tree"]) is str and OID.fullmatch(d["tree"]), "full source commit and tree required")
        self.root, self.state = local(d["root"], True), local(d["state_dir"], True)
        require(self.root != self.state and self.root not in self.state.parents and self.state not in self.root.parents,
                "private output must be separate from project")
        self.work = local(d["workstream"])
        self.queue = local(d["queue"])
        require(all(self.root not in p.parents and self.state not in p.parents for p in
                    (self.manifest, self.work, self.queue)), "reviewed definitions must be separate from checkout and output")
        exact(d["pins"], "pwsh toolbox broker routes", "pin set")
        self.invoke = invoke

    def check_pins(self):
        d = self.doc["pins"]
        self.pwsh, self.toolbox = pinned(d["pwsh"]), pinned(d["toolbox"])
        require(self.pwsh.name.lower() == "pwsh.exe" and self.toolbox.name.lower() == "toolbox.ps1",
                "only the reviewed Toolbox PowerShell entry is allowed")
        require(type(d["broker"]) is list and 1 <= len(d["broker"]) <= 32, "reviewed broker file set required")
        broker = [pinned(x) for x in d["broker"]]
        names = {"Toolbox-contract.ps1", "toolbox.config.json", "contract_safety.json", "toolbox_adapter.py",
                 "toolbox_companions.py", "toolbox_compat_base.ps1", "toolbox_compat_front.ps1",
                 "toolbox_contract.py", "toolbox_evidence.py", "toolbox_groundcontrol.py", "toolbox_index.py",
                 "toolbox_integrity_receipt.py", "toolbox_integrity.py", "toolbox_native.py", "toolbox_pins.py",
                 "toolbox_readiness.py"}
        require(len(broker) == len(names) and {p.name for p in broker} == names and
                len({p.parent for p in broker}) == 1, "incomplete or repeated broker pins")
        broker_dir = broker[0].parent
        require(broker_dir.parent == self.toolbox.parent and
                (str(broker_dir.name) + "\\Toolbox-contract.ps1").encode("ascii") in bounded(self.toolbox),
                "reviewed launcher does not select the pinned broker")
        require(type(d["routes"]) is dict and set(d["routes"]) == ROUTES, "exact route pins required")
        self.routes = {key: pinned(value, allow_hardlinks=key == "git") for key, value in d["routes"].items()}
        require(self.routes["git"].name.lower() == "git.exe", "expected reviewed Git executable")

    def broker(self, route, *args):
        require(route in {"verify-pins", "path", "workstream"}, "factory cannot invoke queue or mutation routes")
        return self.invoke([str(self.pwsh), "-NoLogo", "-NoProfile", "-NonInteractive", "-File",
                            str(self.toolbox), route, *map(str, args)], self.root)

    def verify_routes(self):
        code, raw, err = self.broker("verify-pins")
        require(code == 0 and not err, "Toolbox pin verification refused")
        report = decode(raw)
        require(type(report) is dict and report.get("schema") == 1
                and type(report.get("verified_tools")) is int and report["verified_tools"] > 0
                and type(report.get("verified_child_pins")) is int and report["verified_child_pins"] > 0,
                "unexpected Toolbox integrity result")
        for name, path in self.routes.items():
            code, raw, err = self.broker("path", name)
            require(code == 0 and not err and local(raw.decode("utf-8").strip(), allow_hardlinks=name == "git") == path,
                    "active Toolbox route differs from review")
        return report

    def git(self, *args):
        code, raw, err = self.invoke([str(self.routes["git"]), "--no-optional-locks", "--no-replace-objects",
                                      "-c", "core.fsmonitor=false", "-C", str(self.root), *args], self.root)
        require(code == 0 and not err, "Git inspection refused")
        return raw.decode("utf-8").strip()

    def source(self):
        # Before status, inspect effective local/worktree config keys without
        # expanding includes or invoking any configured hooks or filters.
        code, raw, err = self.invoke([str(self.routes["git"]), "--no-optional-locks", "--no-replace-objects",
                                     "-C", str(self.root), "config", "--no-includes", "--list", "--name-only", "-z"], self.root)
        require(code == 0 and not err, "Git config inspection refused")
        reviewed_git_config(raw)
        require(Path(self.git("rev-parse", "--show-toplevel")).resolve() == self.root, "not exact checkout root")
        require(self.git("rev-parse", "HEAD") == self.doc["revision"] and
                self.git("rev-parse", "HEAD^{tree}") == self.doc["tree"], "source identity changed")
        require(not self.git("status", "--porcelain=v1", "--untracked-files=all", "--ignore-submodules=none"),
                "dirty checkout refused")


    def preview_command(self):
        return [str(self.toolbox), "--apply", "queue", str(self.queue), "--root", str(self.root),
                "--state-dir", str(self.state), "--show-checks"]

    def prepare(self, preview_review=None, reviewed_sha=None):
        require(not any(self.state.iterdir()), "state directory is not fresh; inspect previous evidence")
        self.check_pins()
        integrity = self.verify_routes()
        self.source()
        work_raw = bounded(self.work)
        queue_raw = bounded(self.queue)
        code, raw, err = self.broker("workstream", self.work)
        report = decode(raw)
        require(code == 0 and not err and report.get("schema") == "workstream-report/v1"
                and report.get("status") == "plan-consistent" and report.get("errors") == []
                and report.get("warnings") == [] and report.get("omitted_diagnostics") == 0,
                "Workstream declarations did not pass without warnings")
        w = decode(work_raw)
        matching = [t for t in w["tasks"] if t["id"] == self.doc["owner_task"]]
        require(len(matching) == 1 and not matching[0]["writes"] and not matching[0]["needs"]
                and not matching[0]["consumes"], "V1 queue task must be a root read-only owner")
        task = matching[0]
        trees = [t for t in w["worktrees"] if t["id"] == task["worktree"]]
        require(len(trees) == 1 and local(trees[0]["root"], True) == self.root
                and trees[0]["revision"] == self.doc["revision"], "Workstream checkout differs")
        graph = decode(queue_raw)
        exact(graph, "schema expires_utc stages", "queue definition")
        require(type(graph["schema"]) is int and graph["schema"] == 1 and type(graph["stages"]) is list
                and 1 <= len(graph["stages"]) <= 8 and expiry_valid(graph["expires_utc"]),
                "queue definition expired or exceeds scope")
        inputs = [x["manifest"] for x in graph["stages"]]
        definition = sha(self.raw)
        # The queue plan itself cannot be obtained through the unattended broker.
        # Accept only a separately reviewed operator observation with exact raw bytes.
        q = None
        review_digest = None
        if preview_review is not None:
            review, review_digest = reviewed_json(preview_review, reviewed_sha)
            exact(review, "schema classification definition_sha256 owner command original_exit stdout", "preview review")
            require(review["schema"] == "factory-preview-review/v1" and review["classification"] == "operator-reported"
                    and review["definition_sha256"] == definition and review["owner"] == task["owner"]
                    and review["command"] == self.preview_command() and type(review["original_exit"]) is int
                    and review["original_exit"] == 0, "review does not identify this operator preview")
            q = decode(read_observation(preview_review, review["stdout"]))
            validate_preview(q, graph)
            inputs += [check["file"] for row in q["stages"] for check in row["checks"]]
        else:
            require(reviewed_sha is None, "preview SHA requires its observation")
        for rel in inputs:
            require(type(rel) is str, "invalid reviewed input")
            p = local(str(self.root / rel))
            require(self.root in p.parents, "queue input escapes checkout")
            name = p.relative_to(self.root).as_posix()
            require(self.git("ls-files", "--error-unmatch", "--", name) == name, "queue input not tracked")
        self.check_pins()
        self.source()
        require(bounded(self.manifest) == self.raw and bounded(self.work) == work_raw and bounded(self.queue) == queue_raw,
                "reviewed input changed during inspection")
        plan = {"schema": "software-factory-plan/v1", "scope": "operator_queue_handoff_only",
                "status": "pending-operator-preview" if q is None else "pending-operator-execution",
                "definition_sha256": definition, "revision": self.doc["revision"], "tree": self.doc["tree"],
                "workstream_sha256": sha(work_raw), "queue_definition_sha256": sha(queue_raw),
                "queue_expires_utc": graph["expires_utc"],
                "tool_pins_sha256": sha(canonical(self.doc["pins"])),
                "workstream": report, "queue_task": {"id": task["id"], "owner": task["owner"]},
                "other_tasks": [{"id": t["id"], "owner": t["owner"], "status": "handoff-not-run"}
                                for t in w["tasks"] if t["id"] != task["id"]],
                "toolbox_integrity": integrity, "queue": q, "state_dir": str(self.state),
                "preview_review_sha256": review_digest, "execution_authorization_verified": False,
                "implementation_sha256": file_sha(Path(__file__)),
                "next_operator_command": self.preview_command() if q is None else
                    self.preview_command()[:-1] + ["--execute", "--approve-sha256", q["plan_sha256"]]}
        return {**plan, "plan_sha256": sha(canonical(plan))}


def reviewed_json(path, reviewed_sha):
    data = bounded(path)
    require(valid_sha(reviewed_sha) and sha(data) == reviewed_sha, "independently reviewed file SHA required")
    return decode(data), reviewed_sha


def read_observation(review_path, ref):
    exact(ref, "file sha256", "observation reference")
    name = ref["file"]
    require(type(name) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}", name)
            and valid_sha(ref["sha256"]), "invalid sibling observation")
    data = bounded(Path(review_path).parent / name)
    require(sha(data) == ref["sha256"], "observation bytes changed")
    return data


def reviewed_git_config(raw):
    require(not raw or raw.endswith(b"\0"), "unexpected Git config output")
    keys = raw.decode("utf-8").rstrip("\0").split("\0") if raw else []
    for key in keys:
        name = key.casefold()
        require(name not in {"core.hookspath", "core.fsmonitor", "diff.external"}
                and not name.startswith(("include.", "includeif.", "filter."))
                and not (name.startswith("diff.") and name.endswith((".command", ".textconv")))
                and not (name.startswith("merge.") and name.endswith(".driver")),
                "configured Git extension requires separate review; Factory refused")

def expiry_valid(value):
    from datetime import datetime, timezone
    require(type(value) is str, "invalid queue expiry")
    expiry = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return 0 < (expiry - datetime.now(timezone.utc)).total_seconds() <= 86400


def validate_preview(q, graph):
    exact(q, "schema status originals_modified model_called estimated_seconds expires_utc stages plan_sha256", "queue preview")
    require(q["schema"] == 1 and q["status"] == "planned" and q["originals_modified"] is False
            and q["model_called"] is False and valid_sha(q["plan_sha256"]), "queue preview refused")
    require(q["expires_utc"] == graph["expires_utc"] and expiry_valid(q["expires_utc"]), "queue preview expired or changed")
    rows = q["stages"]
    declared = {x["id"]: x for x in graph["stages"]}
    require(type(rows) is list and len(rows) == len(declared) == len(graph["stages"]), "queue stages differ")
    seen = set()
    for row in rows:
        exact(row, "id needs worker_plan estimate_seconds checks", "queue preview stage")
        d = declared.get(row["id"])
        require(d and row["id"] not in seen and row["needs"] == d["needs"] and set(row["needs"]) <= seen
                and row["estimate_seconds"] == d["estimate_seconds"] and valid_sha(row["worker_plan"]), "invalid preview dependency or worker pin")
        require(type(row["checks"]) is list and 1 <= len(row["checks"]) <= 4, "invalid preview checks")
        for check in row["checks"]:
            exact(check, "kind file", "queue check")
            require(check["kind"] in {"text-check", "python-parse"} and type(check["file"]) is str,
                    "non-read-only queue check refused")
        seen.add(row["id"])
    require(q["estimated_seconds"] == sum(x["estimate_seconds"] for x in rows), "queue estimate differs")

def reconcile(plan, code, raw, state):
    require(type(code) is int and code in (0, 1, 2), "unexpected broker exit or stderr")
    out = decode(raw)
    require(type(out) is dict and out.get("schema") == 1, "invalid queue result")
    if code == 2:
        require(out.get("status") == "refused" and "receipt" not in out, "unexpected refusal")
        return {"status": "refused", "queue_receipt": None, "stages": []}
    exact(out, "schema plan_sha256 originals_modified model_called status elapsed_ms stages receipt", "queue result")
    require(out["originals_modified"] is False and out["model_called"] is False and
            out["plan_sha256"] == plan["queue"]["plan_sha256"], "queue result scope or identity differs")
    name = out["receipt"]
    require(type(name) is str and RECEIPT.fullmatch(name), "invalid queue receipt name")
    data = bounded(state / name)
    require(decode(data) == {k: v for k, v in out.items() if k != "receipt"}, "queue receipt differs from actual output")
    rows = out["stages"]
    expected = plan["queue"]["stages"]
    require(type(rows) is list and len(rows) == len(expected), "missing queue stage")
    seen = {}
    for row, spec in zip(rows, expected):
        exact(row, "id status cached_checks elapsed_ms", "queue stage result")
        require(row["id"] == spec["id"] and row["status"] in {"passed", "failed", "not_run", "expired"}
                and type(row["cached_checks"]) is int and row["cached_checks"] == 0
                and type(row["elapsed_ms"]) is int and row["elapsed_ms"] >= 0, "unexpected queue stage")
        if row["status"] in {"passed", "failed"}:
            require(all(seen[n] == "passed" for n in spec["needs"]), "dependency did not pass")
        seen[row["id"]] = row["status"]
    require(out["status"] in {"passed", "failed", "stale"} and
            (code == 0) == (out["status"] == "passed") and
            (out["status"] != "passed" or all(s == "passed" for s in seen.values())) and
            (out["status"] != "failed" or any(s != "passed" for s in seen.values())), "exit and result disagree")
    require(not (state / "queue.running").exists(), "queue lease remains; reconcile owner")
    return {"status": out["status"], "queue_receipt": {"file": name, "sha256": sha(data)}, "stages": rows}


def status(plan_path, reviewed_plan, observation=None, reviewed_observation=None):
    plan, _ = reviewed_json(plan_path, reviewed_plan)
    require(plan.get("schema") == "software-factory-plan/v1" and plan.get("scope") == "operator_queue_handoff_only"
            and valid_sha(plan.get("plan_sha256")) and sha(canonical({k: v for k, v in plan.items() if k != "plan_sha256"}))
            == plan["plan_sha256"], "reviewed factory plan differs")
    state = local(plan["state_dir"], True)
    if observation is None:
        require(reviewed_observation is None, "execution review SHA requires observation")
        pending = ("blocked-unreconciled-state" if any(state.iterdir()) else
                   plan["status"] if expiry_valid(plan["queue_expires_utc"]) else "blocked-expired")
        return {"status": pending, "execution_verified": False, "next_operator_command":
                plan["next_operator_command"] if pending.startswith("pending-operator-") else None}
    require(plan["status"] == "pending-operator-execution" and type(plan["queue"]) is dict,
            "execution requires a reviewed queue preview")
    review, review_sha = reviewed_json(observation, reviewed_observation)
    exact(review, "schema classification factory_plan_sha256 owner command original_exit stdout receipt_sha256", "execution review")
    require(review["schema"] == "factory-execution-review/v1" and
            review["classification"] in {"operator-reported", "synthetic"} and
            review["factory_plan_sha256"] == plan["plan_sha256"] and review["owner"] == plan["queue_task"]["owner"] and
            review["command"] == plan["next_operator_command"], "execution review does not match plan or owner")
    raw = read_observation(observation, review["stdout"])
    code = review["original_exit"]
    if type(code) is int and code == 3:
        require(review["receipt_sha256"] is None and not any(state.iterdir()), "aborted broker left unresolved state")
        return {"status": "blocked-operator-approval", "queue_status": "not-run",
                "classification": review["classification"], "original_exit": code, "execution_verified": False,
                "execution_authorization_verified": False, "execution_authenticity_verified": False}
    result = reconcile(plan, code, raw, state)
    expected_receipt = result["queue_receipt"]["sha256"] if result["queue_receipt"] else None
    require(review["receipt_sha256"] == expected_receipt, "independently reviewed queue receipt SHA differs")
    result["queue_status"] = result["status"]
    result["status"] = review["classification"] + "-" + result["queue_status"]
    return {**result, "classification": review["classification"], "original_exit": code,
            "execution_review_sha256": review_sha, "factory_plan_sha256": plan["plan_sha256"],
            "owner": review["owner"], "receipt_bytes_verified": result["queue_receipt"] is not None,
            "execution_authorization_verified": False, "execution_authenticity_verified": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", type=Path)
    parser.add_argument("--reviewed-definition-sha256")
    parser.add_argument("--preview-review", type=Path)
    parser.add_argument("--reviewed-preview-sha256")
    parser.add_argument("--status", type=Path, metavar="REVIEWED_PLAN")
    parser.add_argument("--reviewed-plan-sha256")
    parser.add_argument("--execution-review", type=Path)
    parser.add_argument("--reviewed-execution-sha256")
    args = parser.parse_args(argv)
    try:
        if args.status:
            require(not args.manifest and not args.preview_review and not args.reviewed_preview_sha256
                    and not args.reviewed_definition_sha256, "status is read only")
            result = status(args.status, args.reviewed_plan_sha256, args.execution_review, args.reviewed_execution_sha256)
        else:
            require(args.manifest and not args.execution_review and not args.reviewed_execution_sha256
                    and not args.reviewed_plan_sha256, "plan requires a definition; execution is operator-only")
            result = Factory(args.manifest, args.reviewed_definition_sha256).prepare(args.preview_review, args.reviewed_preview_sha256)
        print(json.dumps(result, sort_keys=True))
        # Planning success is not gate success; synthetic results never qualify real work.
        return 0 if result["status"].startswith("pending-operator-") else (0 if result["status"] == "operator-reported-passed" else 1)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        print(json.dumps({"status": "refused", "reason": str(exc) if isinstance(exc, Refused) else "invalid or unavailable input",
                          "execution_verified": False}, sort_keys=True))
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
