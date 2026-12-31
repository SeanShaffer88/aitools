"""Read-only PAF source-delivery gate; never extract or execute a package.

Independent review must supply the actual inert module inventory and exact
source correspondence. This verifier checks bytes and declared relationships,
not legal sufficiency or the completeness of a third-party module inspector.
Use --help or --verify-tool-tree --help for the two read-only entry points.
"""
from __future__ import annotations

import argparse
import configparser
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

PROFILES = {
    "installer-only": ("vendor-installer",),
    "vendor-installer+vendor-launcher": ("vendor-installer", "vendor-launcher"),
    "vendor-installer+first-party-launcher": ("vendor-installer", "first-party-launcher"),
}
ROLES = {"vendor-installer", "vendor-launcher", "first-party-launcher", "covered-module"}
SOURCE_KINDS = {"source", "license", "notice", "build-input"}
READBACK_ROLES = {"source-delivery", "approved-payload", "launcher", "installer-resource"}
ORIGIN_KINDS = {"vendor-raw", "exact-source", "first-party-source"}
HEX = re.compile(r"[0-9a-f]{64}")
IDENT = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}")
DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?", re.I)
FORBIDDEN_SOURCE_SUFFIX = {".exe", ".dll", ".ocx", ".sys", ".msi", ".so", ".dylib", ".zip", ".7z", ".rar", ".tar", ".gz", ".lib", ".a", ".obj", ".o", ".class", ".jar", ".pyd", ".pyc", ".wasm", ".bin"}
MAX_FILE = 512 * 1024 * 1024
MAX_JSON = 8 * 1024 * 1024
MAX_TREE_FILES = 20000
MAX_TREE_BYTES = 2 * 1024 * 1024 * 1024


class Hold(ValueError):
    """A strict gate refused; caller must not treat output as qualified."""


def check(ok, message):
    if not ok:
        raise Hold(message)


def fields(obj, names, label):
    check(isinstance(obj, dict) and set(obj) == set(names), f"Invalid {label} fields")
    return obj


def identifier(value):
    check(isinstance(value, str) and IDENT.fullmatch(value), "Invalid identifier")
    return value


def text(value, label):
    check(isinstance(value, str) and 0 < len(value) <= 300 and value.strip() == value and not any(ord(c) < 32 for c in value), f"Invalid {label}")
    return value


def rel(value):
    check(isinstance(value, str) and 0 < len(value) <= 500 and unicodedata.normalize("NFC", value) == value, "Invalid relative path")
    parts = value.split("/")
    check(all(p and p not in {".", ".."} and not p.endswith((".", " ")) and not DEVICE.fullmatch(p) and not any(c in '<>:"\\|?*' or ord(c) < 32 for c in p) for p in parts), "Unsafe relative path")
    return value


def plain(path, directory=False):
    info = path.lstat()
    check(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode), "Nonordinary input object")
    check(not getattr(info, "st_file_attributes", 0) & (0x400 | 0x1000), "Reparse/offline path refused")
    check(directory or info.st_nlink == 1, "Hard-linked file refused")
    return info


def root_dir(path):
    path = Path(path)
    check(path.is_absolute() and ".." not in path.parts, "Root must be absolute without traversal")
    if os.name == "nt":
        check(re.fullmatch(r"[A-Za-z]:", path.drive) and ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) == 3,
              "Only ordinary local fixed-drive roots are permitted")
    for parent in reversed(path.parents):
        plain(parent, True)
    plain(path, True)
    return path


def location(root, name):
    path = root.joinpath(*rel(name).split("/"))
    for parent in reversed(path.parents):
        if parent == root or root in parent.parents:
            plain(parent, True)
    return path


def signature(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns,
            getattr(info, "st_file_attributes", 0))


def cross_signature(info):
    # Windows path and handle stat can disagree on ctime for an unchanged file.
    # Keep full ctime in each same-API comparison; omit it only across APIs.
    sig = signature(info)
    if os.name != "nt":
        return sig
    # Windows path stat derives executable permission bits from the filename
    # extension; handle stat has no filename. Keep file type and other mode bits.
    return sig[:2] + (sig[2] & ~0o111,) + sig[3:6] + sig[7:]


def digest(path, limit=MAX_FILE, read=False):
    before = plain(path)
    check(0 <= before.st_size <= limit, "File size exceeds bounded read")
    total = 0
    sha = hashlib.sha256()
    data = bytearray()
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        check(cross_signature(opened) == cross_signature(before), "File changed before read")
        for chunk in iter(lambda: stream.read(65536), b""):
            total += len(chunk)
            check(total <= before.st_size, "File grew during read")
            sha.update(chunk)
            if read:
                data.extend(chunk)
        closed = os.fstat(stream.fileno())
        check(signature(closed) == signature(opened), "File changed during read")
    after = plain(path)
    check(signature(after) == signature(before) and cross_signature(after) == cross_signature(closed) and total == before.st_size, "File changed after read")
    result = {"bytes": total, "sha256": sha.hexdigest()}
    return (result, bytes(data)) if read else result


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        check(key not in result, "Duplicate JSON field")
        result[key] = value
    return result


def read_json(path):
    path = Path(path)
    check(path.is_absolute() and ".." not in path.parts, "Record path must be absolute")
    root_dir(path.parent)
    row, data = digest(path, MAX_JSON, True)
    return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_pairs), row


def byte_record(obj):
    check(isinstance(obj["bytes"], int) and not isinstance(obj["bytes"], bool) and 0 <= obj["bytes"] <= MAX_FILE, "Invalid recorded length")
    check(isinstance(obj["sha256"], str) and HEX.fullmatch(obj["sha256"]), "Invalid recorded SHA-256")
    return {"bytes": obj["bytes"], "sha256": obj["sha256"]}


def verify_file(root, row, name="path"):
    path = location(root, row[name])
    check(digest(path) == byte_record(row), "Reviewed file bytes differ")
    return path


def tree(root):
    """A bounded ordinary tree; no implicit skip, symlink traversal or glob."""
    root = root_dir(root)
    result = {}
    seen = set()
    total = 0
    stack = [(root, "")]
    while stack:
        folder, prefix = stack.pop()
        plain(folder, True)
        with os.scandir(folder) as entries:
            for item in entries:
                name = rel(prefix + item.name)
                key = name.casefold()
                check(key not in seen, "Case-colliding tree entry")
                seen.add(key)
                check(len(seen) <= MAX_TREE_FILES, "Tree entry count exceeds bound")
                path = location(root, name)
                info = path.lstat()
                if stat.S_ISDIR(info.st_mode):
                    plain(path, True)
                    stack.append((path, name + "/"))
                else:
                    row = digest(path)
                    total += row["bytes"]
                    check(total <= MAX_TREE_BYTES, "Tree byte total exceeds bound")
                    result[name] = row
    return result


def add_unique(rows, seen, name, value):
    check(name.casefold() not in seen, "Duplicate/case-colliding manifest entry")
    seen.add(name.casefold())
    rows[name] = value


def prefix(path):
    before = plain(path)
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        check(cross_signature(opened) == cross_signature(before), "File changed before prefix read")
        data = stream.read(4)
        closed = os.fstat(stream.fileno())
        check(signature(closed) == signature(opened), "File changed during prefix read")
    after = plain(path)
    check(signature(after) == signature(before) and cross_signature(after) == cross_signature(closed), "File changed after prefix read")
    return data


def no_binary_source(root, name):
    path = location(root, name)
    check(path.suffix.lower() not in FORBIDDEN_SOURCE_SUFFIX, "Compiled executable/archive in source delivery; review separately")
    check(prefix(path)[:2] != b"MZ", "PE binary cannot be supplied as source")


def verify_installer_config(path):
    path = Path(path)
    root_dir(path.parent)
    _, data = digest(path, 1024 * 1024, True)
    text_value = data.decode("utf-16") if data.startswith((b"\xff\xfe", b"\xfe\xff")) else data.decode("utf-8-sig")
    config = configparser.ConfigParser(interpolation=None, strict=True)
    config.read_string(text_value)
    check(config.has_section("Source") and "includeinstallersource" not in config.defaults() and config.get("Source", "IncludeInstallerSource", fallback="").strip().casefold() == "true", "Installer source delivery is not explicitly enabled")


def preflight(plan_path, source_root, origin_root, profile, installer_pin=None, launcher_pin=None, installer_config=None, phase="preflight"):
    plan, plan_row = read_json(plan_path)
    fields(plan, {"schema", "phase", "preflight_plan_sha256", "profile", "review_id", "origins", "components", "unresolved_components", "payload_roots"}, "source plan")
    check(type(plan["schema"]) is int and plan["schema"] == 1 and plan["profile"] == profile and profile in PROFILES, "Unknown or mismatched profile")
    check(plan["phase"] == phase and phase in {"preflight", "final"}, "Invalid source-plan phase")
    if phase == "preflight":
        check(plan["preflight_plan_sha256"] is None, "A preflight plan must not claim a prior phase")
    else:
        check(isinstance(plan["preflight_plan_sha256"], str) and HEX.fullmatch(plan["preflight_plan_sha256"]), "Final plan must bind the preflight digest")
    text(plan["review_id"], "source review identifier")
    check(plan["unresolved_components"] == [], "Source review has unresolved components")
    check(isinstance(plan["payload_roots"], list) and 0 < len(plan["payload_roots"]) <= 20, "Explicit approved application payload roots required")
    payload_roots = [rel(name) for name in plan["payload_roots"]]
    check(len({name.casefold() for name in payload_roots}) == len(payload_roots), "Duplicate approved payload roots")
    check(all((name == "App" or name.startswith("App/")) and not (name.casefold() == "app/appinfo" or name.casefold().startswith("app/appinfo/")) for name in payload_roots), "Approved payload roots must be app content, not installer metadata or plugins")
    check(installer_config is not None, "Explicit installer source-delivery configuration required")
    verify_installer_config(installer_config)
    origin_root = root_dir(origin_root)
    source_root = root_dir(source_root)
    check(isinstance(plan["origins"], list) and 0 < len(plan["origins"]) <= 100, "Empty/excessive origins")
    origins = {}
    for item in plan["origins"]:
        fields(item, {"id", "kind", "version", "source_commit", "path", "bytes", "sha256"}, "source origin")
        ident = identifier(item["id"])
        check(ident not in origins and item["kind"] in ORIGIN_KINDS, "Duplicate or unknown source origin")
        text(item["version"], "source version")
        if item["kind"] == "first-party-source":
            check(isinstance(item["source_commit"], str) and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", item["source_commit"]) and any(c != "0" for c in item["source_commit"]), "First-party source requires an exact commit identity")
        else:
            check(item["source_commit"] is None, "Vendor origin must not claim a first-party commit")
        verify_file(origin_root, item)
        origins[ident] = item
    check(isinstance(plan["components"], list) and 0 < len(plan["components"]) <= 100, "Empty/excessive components")
    expected = {}
    expected_seen = set()
    expected_kinds = {}
    components = {}
    used_origins = set()
    for part in plan["components"]:
        fields(part, {"id", "role", "origin", "license", "files"}, "component")
        ident = identifier(part["id"])
        check(ident not in components and part["role"] in ROLES and part["origin"] in origins, "Unknown/duplicate source component or origin")
        text(part["license"], "reviewed license expression")
        check(part["license"].casefold() not in {"unknown", "unverified", "noassertion", "none"}, "Unresolved component license")
        origin = origins[part["origin"]]
        used_origins.add(part["origin"])
        if part["role"] in {"vendor-installer", "vendor-launcher"}:
            check(part["license"] == "GPL-2.0-or-later", "PortableApps vendor core requires the reviewed GPL-2.0-or-later source path, not an assumed exception")
        if part["role"] == "vendor-installer":
            check(origin["kind"] == "vendor-raw" and installer_pin and origin["sha256"] == installer_pin, "Exact reviewed installer raw origin required")
        elif part["role"] == "vendor-launcher":
            check(origin["kind"] == "vendor-raw" and launcher_pin and origin["sha256"] == launcher_pin, "Exact reviewed launcher raw origin required")
        elif part["role"] == "first-party-launcher":
            check(origin["kind"] == "first-party-source", "First-party launcher requires separate source identity")
        else:
            check(origin["kind"] == "exact-source", "Covered module requires separately reviewed exact source origin")
        check(isinstance(part["files"], list) and part["files"], "Missing component source files")
        kinds = set()
        member_paths = set()
        for member in part["files"]:
            fields(member, {"path", "kind", "bytes", "sha256"}, "source member")
            name = rel(member["path"])
            check(name.casefold() not in member_paths and member["kind"] in SOURCE_KINDS, "Duplicate/unknown component source member")
            member_paths.add(name.casefold())
            check(member["bytes"] > 0, "Empty source/license/notice/build input")
            kinds.add(member["kind"])
            row = byte_record(member)
            if name in expected:
                check(expected[name] == row and expected_kinds[name] == member["kind"], "Conflicting shared source member")
            else:
                add_unique(expected, expected_seen, name, row)
                expected_kinds[name] = member["kind"]
            no_binary_source(source_root, name)
        check(kinds == SOURCE_KINDS, "Each component needs source, license, notice and build input")
        components[ident] = part
    check(set(origins) == used_origins, "Unused reviewed origin")
    core = sorted(part["role"] for part in components.values() if part["role"] != "covered-module")
    check(core == sorted(PROFILES[profile]), "Installer/launcher profile does not match source components")
    check(tree(source_root) == expected, "Source roster/bytes differ; missing or unknown members")
    return plan, plan_row, components, expected


def verify_snapshot(source_root, snapshot_root, expected):
    first = root_dir(source_root)
    second = root_dir(snapshot_root)
    a, b = os.path.normcase(str(first)), os.path.normcase(str(second))
    check(a != b and not os.path.samefile(first, second), "Preflight source snapshot must be a separate ordinary directory")
    try:
        common = os.path.commonpath((a, b))
    except ValueError:
        # Two ordinary roots on separate drives cannot be ancestor/descendant.
        common = None
    check(common not in {a, b}, "Preflight snapshot must not be nested in the source tree or vice versa")
    check(tree(second) == expected, "Retained preflight source snapshot differs")

def canonical_hash(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def final(plan_path, source_root, origin_root, profile, installer_pin, launcher_pin, preflight_plan_path, preflight_source_root, preflight_receipt_path, installer_config, package_path, readback_root, module_root, inventory_path):
    initial, initial_row, initial_components, initial_sources = preflight(preflight_plan_path, preflight_source_root, origin_root, profile, installer_pin, launcher_pin, installer_config)
    plan, plan_row, components, expected_source = preflight(plan_path, source_root, origin_root, profile, installer_pin, launcher_pin, installer_config, "final")
    check(plan["preflight_plan_sha256"] == initial_row["sha256"] and plan["payload_roots"] == initial["payload_roots"], "Final source plan not bound to actual preflight plan and payload roots")
    verify_snapshot(source_root, preflight_source_root, initial_sources)
    prepared, prepared_row = read_json(preflight_receipt_path)
    fields(prepared, {"status", "profile", "plan_sha256", "source_file_count", "snapshot_verified", "compiled_modules_verified", "release_authorized"}, "preflight receipt")
    check(prepared == {"status": "source-preflight-only", "profile": profile, "plan_sha256": initial_row["sha256"], "source_file_count": len(initial_sources), "snapshot_verified": True, "compiled_modules_verified": False, "release_authorized": False}, "Preflight receipt does not bind retained source snapshot")
    initial_origins = {o["id"]: o for o in initial["origins"]}
    final_origins = {o["id"]: o for o in plan["origins"]}
    check(all(final_origins.get(key) == old for key, old in initial_origins.items()), "Previously reviewed source origin removed or changed")
    check(all(expected_source.get(name) == row for name, row in initial_sources.items()), "Previously reviewed source bytes removed or changed")
    for key, old in initial_components.items():
        new = components.get(key)
        check(new is not None and all(new[k] == old[k] for k in ("id", "role", "origin", "license")), "Previously reviewed component removed or changed")
        check(all(row in new["files"] for row in old["files"]), "Previously reviewed component source membership removed")
    inventory, inv_row = read_json(inventory_path)
    fields(inventory, {"schema", "profile", "plan_sha256", "package", "readback", "containers", "modules", "payload_record", "inspector_receipt"}, "final inventory")
    check(type(inventory["schema"]) is int and inventory["schema"] == 1 and inventory["profile"] == profile and inventory["plan_sha256"] == plan_row["sha256"], "Final inventory not bound to exact reviewed source plan")
    package_path = Path(package_path)
    root_dir(package_path.parent)
    check(byte_record(fields(inventory["package"], {"bytes", "sha256"}, "package identity")) == digest(package_path), "Final package bytes differ")
    for key in ("payload_record", "inspector_receipt"):
        fields(inventory[key], {"path", "bytes", "sha256"}, key)
    origin_root = root_dir(origin_root)
    payload, _ = read_json(verify_file(origin_root, inventory["payload_record"]))
    fields(payload, {"schema", "files"}, "independently approved payload roster")
    check(type(payload["schema"]) is int and payload["schema"] == 1 and isinstance(payload["files"], list), "Unknown payload roster")
    payload_rows = {}
    payload_paths = set()
    for row in payload["files"]:
        fields(row, {"path", "bytes", "sha256"}, "approved payload member")
        name = rel(row["path"])
        check(any(name.startswith(prefix_name + "/") for prefix_name in plan["payload_roots"]) and not name.casefold().startswith("app/appinfo/"), "Approved payload member outside explicit app roots")
        add_unique(payload_rows, payload_paths, name, byte_record(row))
    readback_root = root_dir(readback_root)
    actual_readback = tree(readback_root)
    verify_installer_config(location(readback_root, "App/AppInfo/installer.ini"))
    declared = {}
    declared_paths = set()
    sources = {}
    payload_seen = {}
    launcher_paths = {}
    resources = {}
    check(isinstance(inventory["readback"], list), "Unknown readback roster")
    for row in inventory["readback"]:
        fields(row, {"path", "bytes", "sha256", "role"}, "readback member")
        name = rel(row["path"])
        data = byte_record(row)
        add_unique(declared, declared_paths, name, data)
        check(row["role"] in READBACK_ROLES, "Unknown readback role")
        if row["role"] == "source-delivery":
            check(name.startswith("Other/Source/"), "Source must be delivered under Other/Source")
            sources[name.removeprefix("Other/Source/")] = data
        elif row["role"] == "approved-payload":
            check(not name.casefold().startswith("other/source/"), "Source mislabeled as payload")
            payload_seen[name] = data
        elif row["role"] == "launcher":
            check("/" not in name and name.lower().endswith(".exe"), "Launcher must be an explicit root executable")
            launcher_paths[name] = data
        else:
            check(not name.casefold().startswith("other/source/"), "Source mislabeled as installer resource")
            resources[name] = data
    check(declared == actual_readback and sources == expected_source and payload_seen == payload_rows, "Actual readback, source delivery or approved payload differs")
    check(len(launcher_paths) == (len(PROFILES[profile]) - 1), "Launcher readback profile differs")
    containers = {}
    check(isinstance(inventory["containers"], list), "Unknown container roster")
    for item in inventory["containers"]:
        fields(item, {"id", "role", "path", "sha256"}, "compiled container")
        ident = identifier(item["id"])
        check(ident not in containers and item["role"] in PROFILES[profile], "Duplicate/unknown compiled container")
        if item["role"] == "vendor-installer":
            check(item["path"] == "@package" and item["sha256"] == inventory["package"]["sha256"], "Installer container not bound to actual package")
        else:
            check(item["path"] in launcher_paths and item["sha256"] == launcher_paths[item["path"]]["sha256"], "Launcher container not bound to actual readback")
        containers[ident] = item
    check(sorted(c["role"] for c in containers.values()) == sorted(PROFILES[profile]), "Compiled containers omit a required profile role")
    module_root = root_dir(module_root)
    actual_modules = tree(module_root)
    modules = {}
    module_paths = set()
    seen_components = set()
    seen_core = set()
    resource_modules = set()
    check(isinstance(inventory["modules"], list), "Unknown compiled module roster")
    for row in inventory["modules"]:
        fields(row, {"path", "bytes", "sha256", "container", "component", "readback_path"}, "compiled module")
        name = rel(row["path"])
        check(row["container"] in containers and row["component"] in components, "Unknown compiled module/component correspondence")
        part = components[row["component"]]
        container = containers[row["container"]]
        check(name.startswith(row["container"] + "/"), "Module outside its declared container evidence tree")
        check(part["role"] in {container["role"], "covered-module"}, "Module mapped to wrong profile component")
        if part["role"] == container["role"]:
            seen_core.add(row["container"])
        seen_components.add(row["component"])
        data = byte_record(row)
        check(data["bytes"] > 0, "Empty compiled module")
        add_unique(modules, module_paths, name, data)
        linked = row["readback_path"]
        if linked is not None:
            check(linked in resources and resources[linked] == data and linked not in resource_modules, "Module/readback resource identity differs")
            resource_modules.add(linked)
    check(modules == actual_modules and seen_components == set(components) and seen_core == set(containers), "Missing/unknown compiled members or source components")
    for name in resources:
        path = location(readback_root, name)
        code_bearing = path.suffix.lower() in FORBIDDEN_SOURCE_SUFFIX or prefix(path)[:2] == b"MZ"
        check(not code_bearing or name in resource_modules, "Code-bearing installer resource has no compiled/source mapping")
    receipt, _ = read_json(verify_file(origin_root, inventory["inspector_receipt"]))
    fields(receipt, {"schema", "review_id", "inspector_id", "scope", "package_sha256", "plan_sha256", "preflight_plan_sha256", "preflight_receipt_sha256", "readback_sha256", "containers_sha256", "modules_sha256", "payload_record_sha256"}, "independent module/source review receipt")
    check(type(receipt["schema"]) is int and receipt["schema"] == 1, "Unknown inspector receipt schema")
    text(receipt["review_id"], "independent review identifier")
    text(receipt["inspector_id"], "bounded inert inspector identifier")
    check(receipt["scope"] == "complete-code-bearing-members-and-source-correspondence-reviewed" and receipt["package_sha256"] == inventory["package"]["sha256"] and receipt["plan_sha256"] == plan_row["sha256"] and receipt["preflight_plan_sha256"] == initial_row["sha256"] and receipt["preflight_receipt_sha256"] == prepared_row["sha256"] and receipt["payload_record_sha256"] == inventory["payload_record"]["sha256"] and receipt["readback_sha256"] == canonical_hash(inventory["readback"]) and receipt["containers_sha256"] == canonical_hash(inventory["containers"]) and receipt["modules_sha256"] == canonical_hash(inventory["modules"]), "Independent review is not bound to exact final package/rosters")
    check(digest(package_path) == inventory["package"] and tree(preflight_source_root) == initial_sources and tree(source_root) == expected_source and tree(readback_root) == actual_readback and tree(module_root) == actual_modules, "Input changed during final readback")
    return {"status": "byte-inventory-match", "profile": profile, "package_sha256": inventory["package"]["sha256"], "plan_sha256": plan_row["sha256"], "preflight_plan_sha256": initial_row["sha256"], "preflight_receipt_sha256": prepared_row["sha256"], "inventory_sha256": inv_row["sha256"], "source_file_count": len(expected_source), "module_file_count": len(modules), "readback_file_count": len(declared), "independent_review_receipt_sha256": inventory["inspector_receipt"]["sha256"], "license_clearance": False, "native_qualified": False, "release_authorized": False}


TOOL_ENTRY = {"installer": "PortableApps.comInstaller.exe",
              "launcher": "PortableApps.comLauncherGenerator.exe"}


def verify_extracted_tool(root, receipt_path, receipt_pin, role, raw_pin, *, branded_icon=None, branded_banner=None):
    """Verify an independently reviewed full extraction roster; no execution."""
    check(role in TOOL_ENTRY and isinstance(receipt_pin, str) and HEX.fullmatch(receipt_pin)
          and isinstance(raw_pin, str) and HEX.fullmatch(raw_pin), "Missing exact tool/receipt pin")
    root = root_dir(root)
    receipt_path = Path(receipt_path)
    # Evidence must not be a member of its own extraction tree.
    check(root not in receipt_path.parents, "Tool evidence must be outside extracted tool tree")
    receipt, identity = read_json(receipt_path)
    check(identity["sha256"] == receipt_pin, "Extracted tool review receipt pin differs")
    fields(receipt, {"schema", "role", "raw_sha256", "review_id", "scope", "files"}, "extracted tool review receipt")
    check(type(receipt["schema"]) is int and receipt["schema"] == 1 and receipt["role"] == role
          and receipt["raw_sha256"] == raw_pin and receipt["scope"] == "complete-reviewed-raw-extraction",
          "Extracted tool receipt does not identify exact reviewed raw package")
    text(receipt["review_id"], "extracted tool review identifier")
    check(type(receipt["files"]) is list and 0 < len(receipt["files"]) <= MAX_TREE_FILES,
          "Empty/excessive extracted tool roster")
    expected = {}; seen = set()
    for row in receipt["files"]:
        fields(row, {"path", "bytes", "sha256"}, "extracted tool member")
        name = rel(row["path"])
        add_unique(expected, seen, name, byte_record(row))
    entry = TOOL_ENTRY[role]
    check(entry in expected and expected[entry]["bytes"] > 0, "Reviewed executable missing from extraction roster")
    if branded_icon is not None or branded_banner is not None:
        check(role == "installer" and branded_icon is not None, "Only the copied installer may have fixed branding replacements")
        for name, path in (("App/installer/PortableApps.comInstaller.ico", branded_icon),
                           ("App/installer/PortableApps.comInstaller.bmp", branded_banner)):
            if path is None:
                continue
            check(name in expected, "Reviewed tool lacks fixed branding slot")
            path = Path(path)
            root_dir(path.parent)
            check(root not in path.parents, "Brand input must be independent of copied tool")
            expected[name] = digest(path)
    check(tree(root) == expected, "Extracted tool roster/bytes differ")
    return {"status": "extracted-tool-byte-match", "role": role, "raw_sha256": raw_pin,
            "receipt_sha256": receipt_pin, "file_count": len(expected), "execution_authorized": False}


def tool_tree_cli(argv):
    parser = argparse.ArgumentParser(description="Read-only exact extracted vendor tool roster verifier")
    parser.add_argument("--verify-tool-tree", type=Path, required=True)
    parser.add_argument("--tool-receipt", type=Path, required=True)
    parser.add_argument("--tool-receipt-sha256", required=True)
    parser.add_argument("--tool-role", choices=TOOL_ENTRY, required=True)
    parser.add_argument("--raw-sha256", required=True)
    parser.add_argument("--branded-icon", type=Path)
    parser.add_argument("--branded-banner", type=Path)
    args = parser.parse_args(argv)
    return verify_extracted_tool(args.verify_tool_tree, args.tool_receipt, args.tool_receipt_sha256, args.tool_role, args.raw_sha256, branded_icon=args.branded_icon, branded_banner=args.branded_banner)

def main():
    if "--verify-tool-tree" in sys.argv[1:]:
        try:
            print(json.dumps(tool_tree_cli(sys.argv[1:]), indent=2))
            return 0
        except (Hold, OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError, RecursionError) as exc:
            print(json.dumps({"status":"HOLD","reason":str(exc) if isinstance(exc,Hold) else type(exc).__name__,"execution_authorized":False}), file=sys.stderr)
            return 1
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--origin-root", type=Path, required=True)
    parser.add_argument("--installer-sha256", required=True)
    parser.add_argument("--installer-config", type=Path, required=True)
    parser.add_argument("--launcher-sha256")
    parser.add_argument("--snapshot-root", type=Path)
    parser.add_argument("--preflight-plan", type=Path)
    parser.add_argument("--preflight-source-root", type=Path)
    parser.add_argument("--preflight-receipt", type=Path)
    parser.add_argument("--package", type=Path)
    parser.add_argument("--readback-root", type=Path)
    parser.add_argument("--module-root", type=Path)
    parser.add_argument("--inventory", type=Path)
    a = parser.parse_args()
    try:
        check(HEX.fullmatch(a.installer_sha256) and ((a.profile == "vendor-installer+vendor-launcher" and a.launcher_sha256 and HEX.fullmatch(a.launcher_sha256)) or (a.profile != "vendor-installer+vendor-launcher" and a.launcher_sha256 is None)), "Explicit installer/launcher pins do not match profile")
        supplied = (a.package, a.readback_root, a.module_root, a.inventory, a.preflight_plan, a.preflight_source_root, a.preflight_receipt)
        if any(supplied):
            check(all(supplied), "All final artifact/evidence inputs are required")
            result = final(a.plan, a.source_root, a.origin_root, a.profile, a.installer_sha256, a.launcher_sha256, a.preflight_plan, a.preflight_source_root, a.preflight_receipt, a.installer_config, a.package, a.readback_root, a.module_root, a.inventory)
        else:
            _, row, _, sources = preflight(a.plan, a.source_root, a.origin_root, a.profile, a.installer_sha256, a.launcher_sha256, a.installer_config)
            check(a.snapshot_root is not None, "Independent retained preflight source snapshot required")
            verify_snapshot(a.source_root, a.snapshot_root, sources)
            result = {"status": "source-preflight-only", "profile": a.profile, "plan_sha256": row["sha256"], "source_file_count": len(sources), "snapshot_verified": True, "compiled_modules_verified": False, "release_authorized": False}
        print(json.dumps(result, indent=2))
        return 0
    except (Hold, OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError, configparser.Error) as exc:
        # Do not echo path contents, source text, or user-supplied data in errors.
        print(json.dumps({"status": "HOLD", "reason": str(exc) if isinstance(exc, Hold) else type(exc).__name__, "release_authorized": False}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
