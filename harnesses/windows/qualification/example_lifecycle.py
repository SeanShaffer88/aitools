"""Produce a data-only lifecycle example in a new local folder; never execute it."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from lifecycle import STAGES, OPERATIONS, DIMENSIONS, PACKAGE_ROLES, ROLES
import qualification as q

SPEC = Path(__file__).resolve().parents[3] / "fixtures/testing/installer-lifecycle/synthetic-inputs.json"


def raw_json(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def put(root, name, raw):
    p = root / name
    p.write_bytes(raw)
    return {"name": name, "size": len(raw), "sha256": sha(raw)}


def file_row(path, contents):
    return {"path": path, "kind": "file", "size": len(contents), "sha256": sha(contents)}


def artifact_row(path, artifact):
    return {"path": path, "kind": "file", "size": artifact["size"], "sha256": artifact["sha256"]}


def directory(path):
    return {"path": path, "kind": "dir"}


REG_SCOPE = {
    "install-version": {"key": "HKCU/Software/QualificationFixture/Synthetic", "value": "Version", "retention": "owned-registration"},
    "retained-setting": {"key": "HKCU/Software/QualificationFixture/User", "value": "Setting", "retention": "retained-user"},
    "unrelated-canary": {"key": "HKCU/Software/QualificationFixture/Canary", "value": "Marker", "retention": "unchanged"},
}


def registry_value(name, value, typename="REG_SZ"):
    scope = REG_SCOPE[name]
    scope_sha = sha(json.dumps({"key":scope["key"],"value":scope["value"]},ensure_ascii=True,
                    sort_keys=True,separators=(",",":")).encode("ascii"))
    if value is None:
        return {"id": name, "scope_sha256": scope_sha, "state": "absent", "type": None, "sha256": None}
    data = json.dumps({"type": typename, "value": value}, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":")).encode("ascii")
    return {"id": name, "scope_sha256": scope_sha, "state": "present", "type": typename, "sha256": sha(data)}


def root_state(role, entries=None):
    # Invented labels, not actual filesystem location claims.
    return {"scope_sha256": sha(("synthetic-location:" + role).encode("ascii")),
            "state": "absent" if entries is None else "present", "entries": entries or []}


def create(root, installer_format="msi", portable_format="zip"):
    # Data fixtures are deliberately not actual executable/package files.
    q.ordinary(root.parent, True)
    q.filename(root.name)
    root.mkdir(exist_ok=False)
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    assert spec["schema"] == 1
    names = {"baseline": "demo-v1." + installer_format, "candidate": "demo-v2." + installer_format,
             "portable": "demo-portable." + ("paf.exe" if portable_format == "paf" else "zip"),
             "baseline_payload": "demo-v1-payload.exe", "candidate_payload": "demo-v2-payload.exe",
             "portable_payload": "demo-v2-payload.exe"}
    keys = {"baseline": "baseline_package", "candidate": "candidate_package",
            "portable": "portable_package", "baseline_payload": "baseline_payload",
            "candidate_payload": "candidate_payload"}
    artifacts = {role: put(root, names[role], spec[key].encode("utf-8")) for role, key in keys.items()}
    payloads = artifacts | {"portable_payload": artifacts["candidate_payload"]}
    plan = {"schema": 1, "candidate": {"project": "synthetic-lifecycle", "commit": "1"*40, "tree": "2"*40},
            "artifacts": list(artifacts.values()),
            "environment": {"id": "synthetic-offline-guest", "descriptor_sha256": "3"*64, "tool_pins_sha256": "4"*64},
            "checks": [{"id": stage, "dimension": DIMENSIONS[idx], "definition_sha256": sha(stage.encode()),
                        "kind": "synthetic", "artifact": names[PACKAGE_ROLES[idx]]}
                       for idx, stage in enumerate(STAGES)]}
    plan_info = put(root, "plan.json", raw_json(plan))
    document = file_row("Notes/example.txt", spec["user_document"].encode())
    settings = file_row("settings.txt", spec["user_settings"].encode())
    pdoc = file_row("Data/example.txt", spec["portable_document"].encode())
    retained = [document, settings]
    user_entries = [directory("Notes"), *retained]
    portable_entries = [directory("App"), directory("Data"), artifact_row("App/LabFixture.exe", payloads["portable_payload"]), pdoc]
    stages = []
    for idx, stage in enumerate(STAGES):
        roots = {role: root_state(role) for role in ROLES}
        if idx in (1, 2):
            roots["install"] = root_state("install", [artifact_row("LabFixture.exe", payloads["baseline_payload" if idx == 1 else "candidate_payload"])])
        if idx >= 1:
            roots["user-state"] = root_state("user-state", copy.deepcopy(user_entries))
        if idx >= 4:
            role = "portable-old" if idx == 4 else "portable-new"
            roots[role] = root_state(role, copy.deepcopy(portable_entries))
        reg = [registry_value("install-version", spec["registry_version_before"] if idx == 1 else
                              spec["registry_version_after"] if idx == 2 else None),
               registry_value("retained-setting", None if idx == 0 else spec["user_settings"]),
               registry_value("unrelated-canary", "synthetic-unchanged")]
        stages.append({"id": stage, "check_id": stage, "roots": roots, "registry": reg})
    if installer_format == "exe":
        for row in stages[1:3]:
            row["roots"]["installer-state"] = root_state("installer-state",
                [{"path": name, "kind": "generated-file", "max_bytes": 4096,
                  "reason": "Synthetic generated engine metadata; inspect raw receipt separately."}
                 for name in ("install-receipt.json", "install-journal.json")])
    policy = {"schema": 1, "plan_sha256": plan_info["sha256"], "fixture_id": "synthetic-data-only",
              "run_id": "synthetic-run-001", "classification": "synthetic",
              "installer_format": installer_format, "portable_format": portable_format,
              "platform": "windows-11-x64", "windows_build": 22631, "token": "ordinary", "packages": names,
              "installed_payload_path": "LabFixture.exe", "portable_payload_path": "App/LabFixture.exe",
              "retained_user_files": [{k: v for k, v in item.items() if k != "kind"} for item in retained],
              "portable_data_files": [{k: v for k, v in pdoc.items() if k != "kind"}],
              "installer_state_retention_reason": None,
              "registry_scope": [{"id": name, **scope} for name, scope in REG_SCOPE.items()],
              "stages": stages}
    policy_info = put(root, "lifecycle-policy.json", raw_json(policy))
    def process(pid, creation, role, artifact, image):
        return {"pid": pid, "creation": creation, "role": role, "image": image, "sha256": artifact["sha256"]}
    old = process(101, 1000, "install", artifacts["baseline_payload"], "LabFixture.exe")
    new = process(202, 2000, "install", artifacts["candidate_payload"], "LabFixture.exe")
    portable_old = process(303, 3000, "portable-old", payloads["portable_payload"], "App/LabFixture.exe")
    portable_new = process(404, 4000, "portable-new", payloads["portable_payload"], "App/LabFixture.exe")
    exits = lambda p: {"process": p, "exit_code": 0}
    sequence = [
        {"started": [], "active": [], "exited": []},
        {"started": [old], "active": [old], "exited": []},
        {"started": [new], "active": [new], "exited": [exits(old)]},
        {"started": [], "active": [], "exited": [exits(new)]},
        {"started": [portable_old], "active": [], "exited": [exits(portable_old)]},
        {"started": [portable_new], "active": [], "exited": [exits(portable_new)]}]
    records = []
    for idx, row in enumerate(stages):
        observed_roots = copy.deepcopy(row["roots"])
        for entry in observed_roots["installer-state"]["entries"]:
            if entry["kind"] == "generated-file":
                entry.update(file_row(entry["path"], ("synthetic observed engine metadata " + row["id"] + entry["path"]).encode()))
                del entry["max_bytes"]
                del entry["reason"]
        receipt = {"schema": 1, "tool": "installer-portable-lifecycle",
                   "fixture_id": policy["fixture_id"], "environment_id": plan["environment"]["id"],
                   "windows_build": 22631, "platform": "windows-11-x64", "token": "ordinary",
                   "plan_sha256": plan_info["sha256"], "policy_sha256": policy_info["sha256"],
                   "run_id": policy["run_id"], "stage": row["id"], "sequence": idx+1, "classification": "synthetic",
                   "operation": OPERATIONS[idx], "package_sha256": artifacts[PACKAGE_ROLES[idx]]["sha256"],
                   "operation_exit_code": None if idx == 0 else 0,
                   "roots": observed_roots, "registry": row["registry"], "processes": sequence[idx]}
        desc = put(root, "receipt-" + row["id"] + ".json", raw_json(receipt))
        records.append({"stage": row["id"], "status": "observed", "receipt": desc})
    index = {"schema": 1, "plan_sha256": plan_info["sha256"], "policy_sha256": policy_info["sha256"],
             "run_id": policy["run_id"], "receipts": records}
    index_info = put(root, "lifecycle-observations.json", raw_json(index))
    return {"plan": plan_info, "policy": policy_info, "index": index_info}


def args_for(root, identities):
    return [str(root), "--plan-sha256", identities["plan"]["sha256"],
            "--lifecycle-policy", identities["policy"]["name"],
            "--lifecycle-policy-sha256", identities["policy"]["sha256"],
            "--lifecycle-observations", identities["index"]["name"],
            "--lifecycle-observations-sha256", identities["index"]["sha256"], "--json"]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Provide one new local directory for inert example data.")
    path = Path(sys.argv[1]).absolute()
    result = create(path)
    print(json.dumps({"classification": "synthetic-data-only", "identities": result,
                      "qualification_arguments": args_for(path, result)}, sort_keys=True, indent=2))
