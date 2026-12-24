"""Typed read-only installer/portable observation comparison for qualification."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat

import qualification as q

MAX_ENTRIES = 512
MAX_REGISTRY = 64
MAX_OUTPUT = 128 * 1024
ROLES = ("install", "installer-state", "user-state", "portable-old", "portable-new")
STAGES = ("before", "installed", "upgraded", "uninstalled", "portable-old", "portable-relocated")
OPERATIONS = ("inspect", "install-baseline", "running-upgrade", "uninstall", "portable-run-close", "portable-relocate-run-close")
DIMENSIONS = ("clean-install", "clean-install", "upgrade", "uninstall", "portable", "portable")
PACKAGE_ROLES = ("baseline", "baseline", "candidate", "candidate", "portable", "portable")
REG_TYPES = {"REG_SZ", "REG_EXPAND_SZ", "REG_DWORD", "REG_QWORD", "REG_BINARY", "REG_MULTI_SZ"}
PRIVATE = {"credentials", "credential", "secrets", "secret", "tokens", "token", "password", "passwords",
           ".git", ".ssh", ".aws", ".gnupg", ".kube"}
PRIVATE_EXT = {".pem", ".key", ".p12", ".pfx", ".kdbx", ".ppk"}
PART = re.compile(r"[A-Za-z0-9_. -]{1,100}\Z")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")


class EvidenceMismatch(ValueError):
    """Reviewed bytes are absent or do not match an independent identity."""


def check(ok, why):
    q.require(ok, why)


def text_id(value):
    check(type(value) is str and ID.fullmatch(value) is not None, "Invalid lifecycle identifier")
    return value


def posint(value, maximum, minimum=0):
    check(type(value) is int and minimum <= value <= maximum, "Invalid bounded integer")
    return value


def path_name(value):
    check(type(value) is str and 0 < len(value) <= 480, "Invalid relative scope path")
    for part in value.split("/"):
        base = part.casefold().split(".")[0]
        check(PART.fullmatch(part) is not None and part not in (".", "..") and
              not part.endswith((" ", ".")) and part.split(".")[0].upper() not in q.RESERVED
              and not part.casefold().startswith(".env") and part.casefold() not in PRIVATE
              and base not in PRIVATE and Path(part).suffix.casefold() not in PRIVATE_EXT,
              "Unsafe or sensitive relative scope path")
    return value


def input_name(value):
    name = q.filename(value)
    path_name(name)
    return name


def bound_list(value, maximum, minimum=0):
    check(type(value) is list and minimum <= len(value) <= maximum, "Invalid bounded list")


def file_info(path):
    q.ordinary(path, False)
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Input must be an ordinary single-link file")
    return info


def opened(path, maximum):
    """Read bounded ordinary file, reject mutation during read."""
    before = file_info(path)
    check(before.st_size <= maximum, "Input exceeds byte bound")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        start = os.fstat(stream.fileno())
        check(stat.S_ISREG(start.st_mode) and start.st_nlink == 1 and os.path.samestat(start, before),
              "Input identity changed before read")
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
        final = file_info(path)
        check(len(raw) <= maximum and len(raw) == start.st_size and
              (start.st_size, start.st_mtime_ns) == (after.st_size, after.st_mtime_ns) and
              os.path.samestat(after, final), "Input changed during read")
    return raw


def hash_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def json_pin(root, filename, expected):
    name = input_name(filename)
    q.digest(expected)
    try:
        raw = opened(root / name, q.MAX_JSON)
    except FileNotFoundError:
        raise EvidenceMismatch("Reviewed evidence input is missing") from None
    if hash_bytes(raw) != expected:
        raise EvidenceMismatch("Reviewed JSON hash mismatch")
    return q.bounded_json(root / name, raw)


class Report:
    def __init__(self):
        self.findings = []
        self.stages = []
        self.context = {}
        self.error = False

    def add(self, code, stage=None, role=None, item=None, message=""):
        check(len(self.findings) < 4096, "Finding bound exceeded")
        self.findings.append({"code": code, "stage": stage, "role": role, "item": item, "message": message})

    def finish(self):
        self.findings.sort(key=lambda r: (r["stage"] or "", r["role"] or "", r["item"] or "", r["code"], r["message"]))
        code = 2 if self.error else 1 if self.findings else 0
        result = {"schema": 1, "ok": code == 0, "counts": {"findings": len(self.findings),
                  "stages": len(self.stages)}, "findings": self.findings, "stages": self.stages,
                  **self.context}
        return result, code


def snapshot_roots(value, policy=False):
    check(type(value) is dict and set(value) == set(ROLES), "All five explicit root roles required")
    normalized = {}
    total = 0
    for role in ROLES:
        root = value[role]
        q.exact_keys(root, ("scope_sha256", "state", "entries"))
        scope_sha = q.digest(root["scope_sha256"])
        state = root["state"]
        check(state in (("present", "absent") if policy else ("present", "absent", "unobserved")), "Invalid root observation")
        bound_list(root["entries"], MAX_ENTRIES)
        total += len(root["entries"])
        check(total <= MAX_ENTRIES, "Combined root inventory too large")
        check(state == "present" or not root["entries"], "Absent/unobserved root cannot contain entries")
        found = {}
        for item in root["entries"]:
            check(type(item) is dict, "Invalid root entry")
            kind = item.get("kind")
            if kind == "file":
                q.exact_keys(item, ("path", "kind", "size", "sha256"))
                posint(item["size"], q.MAX_BYTES)
                q.digest(item["sha256"])
            elif kind == "dir":
                q.exact_keys(item, ("path", "kind"))
            elif kind == "generated-file" and policy and role == "installer-state":
                # Engine receipt/journal bytes may include runtime-generated
                # metadata. Only this exact named file/size bound is allowed;
                # actual raw SHA is still observed, never invented in advance.
                q.exact_keys(item, ("path", "kind", "max_bytes", "reason"))
                posint(item["max_bytes"], q.MAX_JSON, 1)
                reason = item["reason"]
                check(type(reason) is str and 0 < len(reason.strip()) <= 256 and
                      all(c.isprintable() for c in reason), "Explicit bounded generated-state reason required")
            else:
                raise ValueError("Only ordinary file/directory observations are supported")
            name = path_name(item["path"])
            if kind == "generated-file":
                check(Path(name).suffix.casefold() == ".json", "Only explicitly named JSON engine metadata may use a generated-file rule")
            folded = name.casefold()
            check(folded not in found, "Duplicate or aliased root entry")
            found[folded] = item
        # Explicit ancestor directory entries prevent ambiguous partial tree.
        for item in found.values():
            parts = item["path"].split("/")
            for n in range(1, len(parts)):
                parent = found.get("/".join(parts[:n]).casefold())
                check(parent is not None and parent["kind"] == "dir", "Missing explicit parent directory")
        normalized[role] = {"scope_sha256": scope_sha, "state": state, "entries": found}
    return normalized


def registry_scope(value):
    bound_list(value, MAX_REGISTRY, 1)
    scopes, locations = {}, set()
    for item in value:
        q.exact_keys(item, ("id", "key", "value", "retention"))
        name = text_id(item["id"])
        key = path_name(item["key"])
        check(key.startswith("HKCU/Software/") and len(key.split("/")) >= 3, "Only explicit HKCU Software scope supported")
        val = item["value"]
        check(val == "@" or (type(val) is str and PART.fullmatch(val) is not None
              and "/" not in val and val.casefold() not in PRIVATE and not val.casefold().startswith(
                  (".env", "password", "passwd", "secret", "credential", "token", "api_key", "api-key",
                   "apikey", "authorization", "cookie"))),
              "Invalid or sensitive selected registry value name")
        check(item["retention"] in ("owned-registration", "retained-user", "unchanged"), "Invalid registry retention policy")
        loc = (key.casefold(), val.casefold())
        check(name.casefold() not in {x.casefold() for x in scopes} and loc not in locations, "Duplicate registry scope")
        locations.add(loc)
        scopes[name] = item
    check(any(v["retention"] == "owned-registration" for v in scopes.values()), "Owned registration must be scoped explicitly")
    return scopes


def registry_snapshot(value, scopes, policy=False):
    bound_list(value, MAX_REGISTRY)
    found = {}
    for item in value:
        q.exact_keys(item, ("id", "scope_sha256", "state", "type", "sha256"))
        name = text_id(item["id"])
        check(name in scopes and name not in found, "Unknown or duplicate registry observation")
        q.digest(item["scope_sha256"])
        if policy:
            expected_scope = hash_bytes(json.dumps({"key": scopes[name]["key"], "value": scopes[name]["value"]},
                ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii"))
            check(item["scope_sha256"] == expected_scope, "Registry scope hash differs from declared key/value")
        state = item["state"]
        check(state in (("present", "absent") if policy else ("present", "absent", "unobserved")), "Invalid registry observation state")
        if state == "present":
            check(type(item["type"]) is str and item["type"] in REG_TYPES, "Unexpected selected registry value type")
            q.digest(item["sha256"])
        else:
            check(item["type"] is None and item["sha256"] is None, "Absent registry value cannot carry data")
        found[name] = item
    if policy:
        check(set(found) == set(scopes), "Policy must describe every selected registry value")
    return found


def payload_expected(snapshot, role, path, artifact):
    row = snapshot[role]["entries"].get(path.casefold())
    check(row is not None and row["kind"] == "file" and row["size"] == artifact["size"] and
          row["sha256"] == artifact["sha256"], "Policy payload identity differs from exact staged artifact")


def expected_sentinels(snapshot, role, sentinels):
    for path, entry in sentinels.items():
        check(snapshot[role]["entries"].get(path) == entry, "Policy must preserve exact sentinel content")


def sentinel_files(value):
    bound_list(value, 32, 1)
    result = {}
    for entry in value:
        q.exact_keys(entry, ("path", "size", "sha256"))
        path = path_name(entry["path"])
        check(path.casefold() not in result, "Duplicate retained sentinel")
        posint(entry["size"], q.MAX_BYTES)
        q.digest(entry["sha256"])
        result[path.casefold()] = {**entry, "kind": "file"}
    return result

def check_policy(policy, plan, plan_sha):
    q.exact_keys(policy, ("schema", "plan_sha256", "fixture_id", "run_id", "classification", "installer_format",
                         "portable_format", "platform", "windows_build", "token", "packages", "installed_payload_path", "portable_payload_path",
                         "retained_user_files", "portable_data_files", "installer_state_retention_reason", "registry_scope", "stages"))
    check(type(policy["schema"]) is int and policy["schema"] == 1, "Invalid lifecycle policy schema")
    q.digest(policy["plan_sha256"])
    if policy["plan_sha256"] != plan_sha:
        raise EvidenceMismatch("Policy does not match reviewed plan")
    posint(policy["windows_build"], 999999, 22000)
    check(policy["platform"] == "windows-11-x64" and policy["token"] == "ordinary",
          "Only ordinary-user Windows 11 x64 policy scope supported")
    text_id(policy["fixture_id"])
    text_id(policy["run_id"])
    check(policy["classification"] in ("synthetic", "native"), "Unsupported lifecycle classification")
    check(policy["installer_format"] in ("msi", "exe") and policy["portable_format"] in ("paf", "zip"),
          "Unsupported installer or portable format")
    q.exact_keys(policy["packages"], ("baseline", "candidate", "portable", "baseline_payload", "candidate_payload", "portable_payload"))
    art = {item["name"]: item for item in plan["artifacts"]}
    packages = {}
    for role, name in policy["packages"].items():
        check(input_name(name) in art, "Unknown plan artifact")
        packages[role] = art[name]
    check(len({packages[x]["sha256"] for x in ("baseline", "candidate", "portable")}) == 3 and
          packages["baseline_payload"]["sha256"] != packages["candidate_payload"]["sha256"],
          "Baseline/candidate/portable packages and baseline/candidate payloads must be distinct")
    suffix = "." + policy["installer_format"]
    check(all(packages[x]["name"].casefold().endswith(suffix) for x in ("baseline", "candidate")) and
          packages["portable"]["name"].casefold().endswith(".paf.exe" if policy["portable_format"] == "paf" else ".zip") and
          all(packages[x]["name"].casefold().endswith(".exe") for x in ("baseline_payload", "candidate_payload", "portable_payload")),
          "Artifact suffix does not match declared lifecycle format")
    installed_path = path_name(policy["installed_payload_path"])
    portable_path = path_name(policy["portable_payload_path"])
    retained = sentinel_files(policy["retained_user_files"])
    pdata = sentinel_files(policy["portable_data_files"])
    check(portable_path.casefold() not in pdata, "Portable payload cannot be a user-data sentinel")
    scopes = registry_scope(policy["registry_scope"])
    bound_list(policy["stages"], len(STAGES), len(STAGES))
    plan_checks = {row["id"]: row for row in plan["checks"]}
    check_ids, stages = set(), {}
    retained_reg, unchanged_reg, location_ids = {}, {}, {}
    retained_engine = None
    engine_reason = policy["installer_state_retention_reason"]
    check(engine_reason is None or (type(engine_reason) is str and 0 < len(engine_reason.strip()) <= 256
                                    and all(c.isprintable() for c in engine_reason)),
          "Invalid installer-state retention reason")
    for idx, row in enumerate(policy["stages"]):
        q.exact_keys(row, ("id", "check_id", "roots", "registry"))
        stage = STAGES[idx]
        check(row["id"] == stage, "Wrong stage order")
        check_id = text_id(row["check_id"])
        check(check_id in plan_checks and check_id not in check_ids, "Missing or repeated lifecycle plan check")
        check_ids.add(check_id)
        pc = plan_checks[check_id]
        check(pc["dimension"] == DIMENSIONS[idx] and pc["kind"] == policy["classification"] and
              pc["artifact"] == packages[PACKAGE_ROLES[idx]]["name"], "Stage check plan binding mismatch")
        roots = snapshot_roots(row["roots"], policy=True)
        if idx == 0:
            location_ids = {role: roots[role]["scope_sha256"] for role in ROLES}
            check(len(set(location_ids.values())) == len(ROLES), "Root roles must have distinct reviewed location identities")
        check(all(roots[role]["scope_sha256"] == location_ids[role] for role in ROLES),
              "Scoped root location identities cannot change across stages")
        registry = registry_snapshot(row["registry"], scopes, policy=True)
        present = (set(), {"install", "user-state"}, {"install", "user-state"}, {"user-state"},
                   {"user-state", "portable-old"}, {"user-state", "portable-new"})[idx]
        check(all(roots[r]["state"] == ("present" if r in present else "absent")
                  for r in ROLES if r != "installer-state"), "Wrong expected root presence for lifecycle stage")
        if idx == 0:
            check(roots["installer-state"]["state"] == "absent", "Installer-state root must be absent before install")
        if idx == 3:
            retained_engine = roots["installer-state"]
            check((retained_engine["state"] == "present") == (engine_reason is not None),
                  "Any intended retained installer-state root requires explicit documented reason")
        if idx >= 4:
            check(roots["installer-state"] == retained_engine, "Installer-state retention policy changes during portable run")
        if idx == 1:
            payload_expected(roots, "install", installed_path, packages["baseline_payload"])
        if idx == 2:
            payload_expected(roots, "install", installed_path, packages["candidate_payload"])
        if idx >= 1:
            expected_sentinels(roots, "user-state", retained)
            # After uninstall, permit exactly the explicit retained files and
            # their parent directories, not arbitrary cached binaries.
            if idx >= 3:
                allowed = set(retained)
                for item in retained.values():
                    parts = item["path"].split("/")
                    allowed.update("/".join(parts[:n]).casefold() for n in range(1, len(parts)))
                check(set(roots["user-state"]["entries"]) == allowed,
                      "Final retained state must contain only declared user files and their parent directories")
        if idx >= 4:
            role = "portable-old" if idx == 4 else "portable-new"
            payload_expected(roots, role, portable_path, packages["portable_payload"])
            expected_sentinels(roots, role, pdata)
        for name, item in registry.items():
            retention = scopes[name]["retention"]
            if retention == "owned-registration":
                check(item["state"] == ("present" if idx in (1, 2) else "absent"),
                      "Owned registration must be absent before install and after uninstall")
            elif retention == "retained-user":
                check(item["state"] == ("absent" if idx == 0 else "present"), "Wrong retained registry presence")
                if idx == 1:
                    retained_reg[name] = item
                if idx >= 2:
                    check(item == retained_reg[name], "Retained registry sentinel policy changes")
            else:
                if idx == 0:
                    unchanged_reg[name] = item
                check(item == unchanged_reg[name], "Unchanged registry canary policy changes")
        stages[stage] = {"roots": roots, "registry": registry, "check_id": check_id}
    return packages, stages, scopes, installed_path, portable_path


def process_value(value):
    q.exact_keys(value, ("pid", "creation", "role", "image", "sha256"))
    posint(value["pid"], 2**32 - 1, 1)
    posint(value["creation"], 2**63 - 1, 1)
    check(value["role"] in ("install", "portable-old", "portable-new"), "Unexpected process image role")
    path_name(value["image"])
    q.digest(value["sha256"])
    return value


def process_list(value):
    bound_list(value, 8)
    result = [process_value(x) for x in value]
    ids = {(x["pid"], x["creation"]) for x in result}
    check(len(ids) == len(result), "Duplicate process identity")
    return result


def process_observation(value):
    q.exact_keys(value, ("started", "exited", "active"))
    started = process_list(value["started"])
    active = process_list(value["active"])
    bound_list(value["exited"], 8)
    exited = []
    for row in value["exited"]:
        q.exact_keys(row, ("process", "exit_code"))
        posint(row["exit_code"], 2**32 - 1)
        exited.append({"process": process_value(row["process"]), "exit_code": row["exit_code"]})
    check(len({(x["process"]["pid"], x["process"]["creation"]) for x in exited}) == len(exited),
          "Duplicate exited process")
    return {"started": started, "active": active, "exited": exited}


def identity(process):
    return (process["pid"], process["creation"])


def check_processes(stage, idx, observed, history, packages, installed_path, portable_path, report):
    started, active, exited = observed["started"], observed["active"], observed["exited"]
    role, path, artifact = (("install", installed_path, packages["baseline_payload"]) if idx == 1 else
        ("install", installed_path, packages["candidate_payload"]) if idx in (2, 3) else
        ("portable-old", portable_path, packages["portable_payload"]) if idx == 4 else
        ("portable-new", portable_path, packages["portable_payload"]) if idx == 5 else (None, None, None))

    def match(proc):
        return proc["role"] == role and proc["image"] == path and proc["sha256"] == artifact["sha256"]

    def fail(code, message):
        report.add(code, stage, "process", message=message)

    if any(row["exit_code"] != 0 for row in exited):
        fail("PROCESS_EXIT", "Owned process exited with a nonzero result.")
    if idx == 0:
        if started or active or exited:
            fail("PROCESS_BEFORE", "Before stage must not observe an owned running or started process.")
    elif idx in (1, 2):
        if len(started) != 1 or started != active or not all(match(p) for p in started):
            fail("PROCESS_START", "Expected exactly one current owned process with the exact installed image.")
        if idx == 1 and exited:
            fail("PROCESS_UNEXPECTED_EXIT", "Unexpected process exit during clean predecessor install.")
        if idx == 2:
            prior = history.get("installed")
            prior_active = prior["active"] if prior else []
            if len(prior_active) != 1 or len(exited) != 1 or exited[0]["process"] != prior_active[0]:
                fail("PROCESS_CHAIN", "Running upgrade does not prove the exact predecessor process exited.")
            if started and prior_active and started[0]["creation"] <= prior_active[0]["creation"]:
                fail("PROCESS_RESTART", "Upgrade did not show a distinct candidate process identity.")
    elif idx == 3:
        prior = history.get("upgraded")
        prior_active = prior["active"] if prior else []
        if started or active or len(prior_active) != 1 or len(exited) != 1 or exited[0]["process"] != prior_active[0]:
            fail("PROCESS_CHAIN", "Uninstall did not prove the exact candidate process exited with no active replacement.")
    else:
        if len(started) != 1 or len(exited) != 1 or active or not all(match(p) for p in started) or (
                started and exited and exited[0]["process"] != started[0]):
            fail("PORTABLE_PROCESS", "Portable stage must start and close the exact image at the declared location.")
        if idx == 5:
            prior = history.get("portable-old")
            if not prior or len(prior["started"]) != 1 or len(prior["exited"]) != 1:
                fail("PROCESS_CHAIN", "Old-location portable start/close observation is missing.")
            elif started and started[0]["creation"] <= prior["started"][0]["creation"]:
                fail("PROCESS_RESTART", "Relocated portable run lacks a distinct process identity.")


def compare_roots(stage, expected, actual, report):
    generated = []
    for role in ROLES:
        want, have = expected[role], actual[role]
        if want["scope_sha256"] != have["scope_sha256"]:
            report.add("ROOT_SCOPE", stage, role, message="Selected root location digest differs from the reviewed scope.")
        if want["state"] != have["state"]:
            report.add("ROOT_STATE", stage, role, message="Selected root state differs or was not observed.")
        for key in sorted(want["entries"].keys() - have["entries"].keys()):
            report.add("FILE_MISSING", stage, role, want["entries"][key]["path"], "Expected scoped file or directory missing.")
        for key in sorted(have["entries"].keys() - want["entries"].keys()):
            report.add("FILE_EXTRA", stage, role, have["entries"][key]["path"], "Unexpected scoped file, directory, or residue.")
        for key in sorted(want["entries"].keys() & have["entries"].keys()):
            expected_entry, actual_entry = want["entries"][key], have["entries"][key]
            if expected_entry["kind"] == "generated-file":
                if (actual_entry["kind"] != "file" or actual_entry["path"] != expected_entry["path"] or
                        actual_entry["size"] > expected_entry["max_bytes"]):
                    report.add("FILE_MISMATCH", stage, role, expected_entry["path"],
                               "Generated metadata file path/type/byte bound differs.")
                else:
                    generated.append({"role": role, "path": actual_entry["path"],
                        "size": actual_entry["size"], "sha256": actual_entry["sha256"],
                        "reason": expected_entry["reason"], "interpretation": "observed digest only; content not pre-pinned"})
            elif expected_entry != actual_entry:
                report.add("FILE_MISMATCH", stage, role, expected_entry["path"], "Scoped file identity, size, hash or type changed.")
    return generated


def compare_registry(stage, want, have, report):
    for name, expected in want.items():
        if have.get(name) != expected:
            report.add("REGISTRY_MISMATCH", stage, "registry", name,
                       "Selected registry value absent, unexpectedly present, unobserved, wrong type or wrong digest.")

def receipt_record(root, descriptor, names):
    q.exact_keys(descriptor, ("name", "size", "sha256"))
    name = input_name(descriptor["name"])
    check(name.casefold() not in names, "Receipt name conflicts with an existing input")
    names.add(name.casefold())
    posint(descriptor["size"], q.MAX_JSON, 1)
    q.digest(descriptor["sha256"])
    try:
        raw = opened(root / name, q.MAX_JSON)
    except FileNotFoundError:
        raise EvidenceMismatch("Reviewed receipt is missing") from None
    if len(raw) != descriptor["size"] or hash_bytes(raw) != descriptor["sha256"]:
        raise EvidenceMismatch("Receipt size/hash mismatch")
    return q.bounded_json(root / name, raw)


def examine_receipts(root, index, policy, packages, stages, scopes, installed_path, portable_path, names, report):
    q.exact_keys(index, ("schema", "plan_sha256", "policy_sha256", "run_id", "receipts"))
    check(type(index["schema"]) is int and index["schema"] == 1, "Unsupported lifecycle observation index")
    for k in ("plan_sha256", "policy_sha256"):
        q.digest(index[k])
    text_id(index["run_id"])
    if (index["plan_sha256"], index["policy_sha256"], index["run_id"]) != (
            report.context["plan_sha256"], report.context["policy_sha256"], policy["run_id"]):
        report.add("INDEX_STALE", message="Observation index differs from reviewed run/plan/policy.")
    bound_list(index["receipts"], len(STAGES))
    rows, raw_hashes = {}, set()
    for row in index["receipts"]:
        q.exact_keys(row, ("stage", "status", "receipt"))
        stage = row["stage"]
        check(type(stage) is str and stage in STAGES and stage not in rows, "Unknown or repeated stage receipt")
        check(row["status"] in ("observed", "failed", "skipped", "not-run"), "Invalid stage receipt status")
        if row["status"] in ("skipped", "not-run"):
            check(row["receipt"] is None, "Skipped/not-run stage must have no raw receipt")
        else:
            check(type(row["receipt"]) is dict, "Observed stage requires raw receipt")
            q.exact_keys(row["receipt"], ("name", "size", "sha256"))
            sha = q.digest(row["receipt"]["sha256"])
            check(sha not in raw_hashes, "Raw receipt digest reused across stages")
            raw_hashes.add(sha)
        rows[stage] = row
    history = {}
    actual_engine_after = None
    for idx, stage in enumerate(STAGES):
        start = len(report.findings)
        row = rows.get(stage)
        if row is None or row["status"] in ("skipped", "not-run"):
            report.add("STAGE_MISSING", stage, message="Required lifecycle stage was skipped, omitted or not run.")
            report.stages.append({"stage": stage, "reported_status": row["status"] if row else "not-run",
                                  "matched": False, "receipt_sha256": None})
            continue
        if row["status"] == "failed":
            report.add("STAGE_FAILED", stage, message="Required lifecycle stage was reported failed.")
        try:
            observed = receipt_record(root, row["receipt"], names)
        except EvidenceMismatch:
            report.add("RECEIPT_BYTES", stage, message="Reviewed stage receipt is missing or does not match its byte identity.")
            report.stages.append({"stage": stage, "reported_status": row["status"], "matched": False,
                                  "receipt_sha256": row["receipt"]["sha256"]})
            continue
        q.exact_keys(observed, ("schema", "tool", "fixture_id", "environment_id", "windows_build", "platform", "token",
                                "plan_sha256", "policy_sha256", "run_id", "stage", "sequence",
                                "classification", "operation", "package_sha256", "operation_exit_code",
                                "roots", "registry", "processes"))
        check(type(observed["schema"]) is int and observed["schema"] == 1 and
              observed["tool"] == "installer-portable-lifecycle", "Unsupported lifecycle receipt")
        text_id(observed["fixture_id"])
        text_id(observed["environment_id"])
        posint(observed["windows_build"], 999999, 22000)
        check(observed["platform"] == "windows-11-x64" and observed["token"] == "ordinary",
              "Only ordinary-user Windows 11 x64 observations supported")
        for k in ("plan_sha256", "policy_sha256", "package_sha256"):
            q.digest(observed[k])
        text_id(observed["run_id"])
        text_id(observed["stage"])
        posint(observed["sequence"], len(STAGES), 1)
        check(observed["classification"] in ("synthetic", "native"), "Unexpected receipt classification")
        check(observed["operation"] in OPERATIONS, "Unexpected operation type")
        if (observed["plan_sha256"], observed["policy_sha256"], observed["run_id"], observed["stage"],
            observed["sequence"], observed["classification"], observed["operation"], observed["package_sha256"],
            observed["fixture_id"], observed["environment_id"], observed["windows_build"]) != (
            report.context["plan_sha256"], report.context["policy_sha256"], policy["run_id"], stage,
             idx + 1, policy["classification"], OPERATIONS[idx], packages[PACKAGE_ROLES[idx]]["sha256"],
             policy["fixture_id"], report.context["environment"], policy["windows_build"]):
            report.add("RECEIPT_STALE", stage, message="Stage/sequence/classification/operation or source package binding does not match.")
        if idx == 0:
            check(observed["operation_exit_code"] is None, "Before inspection has no operation exit code")
        else:
            posint(observed["operation_exit_code"], 2**32 - 1)
            if observed["operation_exit_code"] != 0:
                report.add("OPERATION_EXIT", stage, message="Installer/portable action did not return zero; pending restart/failure is not pass.")
        actual_roots = snapshot_roots(observed["roots"])
        actual_registry = registry_snapshot(observed["registry"], scopes)
        actual_proc = process_observation(observed["processes"])
        generated = compare_roots(stage, stages[stage]["roots"], actual_roots, report)
        if idx == 3:
            actual_engine_after = actual_roots["installer-state"]
        if idx >= 4 and actual_engine_after is not None and actual_roots["installer-state"] != actual_engine_after:
            report.add("RETAINED_ENGINE_DRIFT", stage, "installer-state",
                       message="Observed post-uninstall engine-state inventory or digest changed during portable activity.")
        compare_registry(stage, stages[stage]["registry"], actual_registry, report)
        check_processes(stage, idx, actual_proc, history, packages, installed_path, portable_path, report)
        history[stage] = actual_proc
        report.stages.append({"stage": stage, "reported_status": row["status"], "matched": len(report.findings) == start,
                              "receipt_sha256": row["receipt"]["sha256"],
                              "exit_code": observed["operation_exit_code"],
                              "scoped_root_entries": sum(len(x["entries"]) for x in actual_roots.values()),
                              "scoped_registry_values": len(actual_registry),
                              "process_counts": {k: len(v) for k, v in actual_proc.items()},
                              "processes": actual_proc, "generated_metadata": generated})


def review(args, report):
    root = q.ordinary(args.root, True)
    names = [input_name(x) for x in (args.plan, args.lifecycle_policy, args.lifecycle_observations)]
    check(len({x.casefold() for x in names}) == 3, "Plan/policy/index names must be distinct")
    # Verify the independently pinned plan, then pre-check every artifact's
    # ordinary identity; retain the existing plan schema/byte verifier.
    plan_raw = json_pin(root, args.plan, args.plan_sha256)
    check(type(plan_raw.get("artifacts")) is list and 0 < len(plan_raw["artifacts"]) <= q.MAX_FILES, "Artifact count out of bounds")
    artifact_names = set()
    before = {}
    for desc in plan_raw["artifacts"]:
        q.exact_keys(desc, ("name", "size", "sha256"))
        name = input_name(desc["name"])
        check(name.casefold() not in artifact_names and name.casefold() not in {x.casefold() for x in names}, "Artifact input name conflict")
        artifact_names.add(name.casefold())
        try:
            before[name] = file_info(root / name)
        except FileNotFoundError:
            raise EvidenceMismatch("Reviewed artifact missing") from None
    try:
        plan = q.verify_plan(root, args.plan, args.plan_sha256)
    except ValueError as exc:
        if str(exc).startswith(("File size mismatch:", "File hash mismatch:", "Plan differs from independently reviewed hash")):
            raise EvidenceMismatch("Reviewed package or plan bytes mismatch") from None
        raise
    for name, prior in before.items():
        after = file_info(root / name)
        check(os.path.samestat(prior, after) and (prior.st_size, prior.st_mtime_ns) ==
              (after.st_size, after.st_mtime_ns), "Artifact changed during plan validation")
    policy = json_pin(root, args.lifecycle_policy, args.lifecycle_policy_sha256)
    index = json_pin(root, args.lifecycle_observations, args.lifecycle_observations_sha256)
    packages, stages, scopes, installed_path, portable_path = check_policy(policy, plan, args.plan_sha256)
    report.context = {"plan_sha256": args.plan_sha256, "policy_sha256": args.lifecycle_policy_sha256,
                      "observations_sha256": args.lifecycle_observations_sha256,
                      "candidate": plan["candidate"], "environment": plan["environment"]["id"],
                      "fixture_id": policy["fixture_id"], "run_id": policy["run_id"],
                      "classification": policy["classification"], "execution_verified": False,
                      "installer_state_retention_reason": policy["installer_state_retention_reason"],
                      "reported_platform": {"platform": policy["platform"], "windows_build": policy["windows_build"], "token": policy["token"]},
                      "formats": {"installer": policy["installer_format"], "portable": policy["portable_format"]},
                      "package_sha256": {k: p["sha256"] for k, p in packages.items()},
                      "other_plan_checks_not_assessed": sorted({x["id"] for x in plan["checks"]} -
                                                            {x["check_id"] for x in stages.values()}),
                      "interpretation": "scoped byte-verified supplied observations; independent execution review required; no release verdict",
                      "tool": "installer-portable-lifecycle-review",
                      "limits": ["No package execution, live process, registry or filesystem observation by this verifier.",
                                 "No global zero-residue or proof outside explicitly selected roots/registry values.",
                                 "Supplied process/exit/state observations are not authenticated by matching hashes.",
                                 "Synthetic classification remains synthetic even if a fixture ran in a Windows guest.",
                                 "Unperformed product/UAC/rollback/other format checks are not qualified.",
                                 "Root and registry scope digests are declared identities, not a live path or registry lookup.",
                                 "Allowed generated installer metadata has an observed digest, not pre-pinned content proof."]}
    examine_receipts(root, index, policy, packages, stages, scopes, installed_path, portable_path,
                     set(x.casefold() for x in names) | artifact_names, report)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("Invalid lifecycle invocation; see qualification.py --json --help")


def run(argv):
    report = Report()
    machine = "--json" in argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("root", type=Path)
    parser.add_argument("--plan", default="plan.json")
    parser.add_argument("--plan-sha256", required=True)
    for name in ("lifecycle-policy", "lifecycle-policy-sha256", "lifecycle-observations", "lifecycle-observations-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--json", action="store_true")
    try:
        if machine and any(v in ("--help", "-h") for v in argv):
            check(all(v in ("--json", "--help", "-h") for v in argv), "Use --json --help alone")
            report.context = {"help": parser.format_help()}
        else:
            review(parser.parse_args(argv), report)
    except EvidenceMismatch:
        report = Report()
        report.add("EVIDENCE_BYTES", message="Reviewed plan, policy, index or staged artifact is missing or does not match its exact byte identity.")
    except (OSError, ValueError, TypeError, UnicodeError, RecursionError, MemoryError):
        report = Report()
        report.error = True
        report.add("INVALID_INPUT", message="Invalid, unsafe, unsupported, changed or unreadable lifecycle input.")
    result, code = report.finish()
    raw = json.dumps(result, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    if len(raw.encode("ascii")) + 1 > MAX_OUTPUT:
        report = Report()
        report.error = True
        report.add("OUTPUT_LIMIT", message="Lifecycle report exceeds the output byte bound.")
        result, code = report.finish()
        raw = json.dumps(result, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    if machine:
        print(raw)
    else:
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
    return code
