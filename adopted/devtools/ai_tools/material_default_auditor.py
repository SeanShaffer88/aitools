"""Compare Godot material resource values with a project map and optionally write corrected .tres copies."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re

from .art_common import new_output_directory, write_json
from .common import finish, finding, read_text
from .godot_project import (decode_value, parse_sections, project_root, relpath,
                            section_properties, walk_project)

MAX_MAP_BYTES = 1024 * 1024
PROPERTY_KEY_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_./]*\Z")
SAFE_CONSTRUCTORS = {
    "Color", "Vector2", "Vector2i", "Vector3", "Vector3i", "Vector4", "Vector4i",
    "Rect2", "Rect2i", "Plane", "Quaternion", "Basis", "Transform2D", "Transform3D",
    "Projection", "AABB", "RID", "NodePath", "StringName", "Callable", "Signal",
    "PackedByteArray", "PackedInt32Array", "PackedInt64Array", "PackedFloat32Array",
    "PackedFloat64Array", "PackedStringArray", "PackedVector2Array", "PackedVector3Array",
    "PackedVector4Array", "PackedColorArray", "Array", "Dictionary",
}
NUMBER_RE = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z")


def _material_type(value) -> bool:
    return isinstance(value, str) and (value == "Material" or "Material" in value)


def _split_arguments(value: str) -> list[str] | None:
    if not value.strip():
        return []
    pieces, start, depth = [], 0, 0
    in_string = False
    escaped = False
    for index, char in enumerate(value):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
            if depth < 0:
                return None
        elif char == "," and depth == 0:
            pieces.append(value[start:index].strip())
            start = index + 1
    if in_string or depth != 0:
        return None
    pieces.append(value[start:].strip())
    return pieces

def _safe_literal(value: str, depth: int = 0) -> bool:
    if depth > 8:
        return False
    value = value.strip()
    if value in {"true", "false", "null"} or NUMBER_RE.fullmatch(value):
        return True
    if value.startswith('&"'):
        try:
            json.loads(value[1:])
            return True
        except json.JSONDecodeError:
            return False
    if value.startswith('"'):
        try:
            json.loads(value)
            return True
        except json.JSONDecodeError:
            return False
    return _safe_constructor(value, depth)


def _safe_constructor(value: str, depth: int = 0) -> bool:
    if depth > 8:
        return False
    match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\((.*)\)", value.strip(), re.S)
    if not match or match.group(1) not in SAFE_CONSTRUCTORS:
        return False
    arguments = _split_arguments(match.group(2))
    return arguments is not None and all(_safe_literal(argument, depth + 1) for argument in arguments)


def _validate_json_value(value, depth: int = 0) -> bool:
    if depth > 16:
        return False
    if value is None or isinstance(value, (str, bool, int)):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_validate_json_value(item, depth + 1) for item in value)
    if isinstance(value, dict):
        return all(isinstance(key, str) and _validate_json_value(item, depth + 1)
                   for key, item in value.items())
    return False


def _property_rows(body: str) -> list[dict]:
    lines = body.splitlines()
    rows = []
    index = 0
    while index < len(lines):
        match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_./]*)\s*=\s*(.*)$", lines[index])
        if not match:
            index += 1
            continue
        start = index
        key, initial = match.group(1), match.group(2)
        parts = [initial]
        depth = 0
        in_string = False
        escaped = False
        for char in initial:
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
            elif char == '"':
                in_string = True
            elif char in "([{":
                depth += 1
            elif char in ")]}":
                depth = max(0, depth - 1)
        index += 1
        while depth > 0 and index < len(lines):
            part = lines[index]
            parts.append(part)
            for char in part:
                if in_string:
                    if escaped:
                        escaped = False
                    elif char == "\\":
                        escaped = True
                    elif char == '"':
                        in_string = False
                elif char == '"':
                    in_string = True
                elif char in "([{":
                    depth += 1
                elif char in ")]}":
                    depth = max(0, depth - 1)
            index += 1
        rows.append({"key": key, "raw": "\n".join(parts), "start": start, "end": index})
    return rows


def _raw_properties(section: dict) -> dict[str, str]:
    return {row["key"]: row["raw"] for row in _property_rows(section.get("body", ""))}


def _canonical(value: str) -> str:
    output = []
    in_string = False
    escaped = False
    for char in value:
        if in_string:
            output.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            output.append(char)
            in_string = True
        elif not char.isspace():
            output.append(char)
    return "".join(output)


def _encode_value(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("material map floats must be finite")
        return repr(value)
    if isinstance(value, str):
        if _safe_constructor(value):
            return value.strip()
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, dict)):
        if not _validate_json_value(value):
            raise ValueError("material map arrays/objects must contain bounded JSON literals and finite numbers")
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    raise ValueError(f"unsupported material map value type: {type(value).__name__}")


def _matches(actual_raw: str | None, expected) -> bool:
    if actual_raw is None:
        return False
    try:
        serialized_expected = _encode_value(expected)
    except ValueError:
        return False
    decoded = decode_value(actual_raw)
    if isinstance(expected, bool):
        return isinstance(decoded, bool) and decoded is expected
    if isinstance(expected, int) and not isinstance(expected, bool):
        return isinstance(decoded, int) and not isinstance(decoded, bool) and decoded == expected
    if isinstance(expected, float):
        return isinstance(decoded, (int, float)) and not isinstance(decoded, bool) and math.isclose(
            float(decoded), expected, rel_tol=0.0, abs_tol=1e-6)
    if expected is None:
        return decoded is None or actual_raw.strip() == "null"
    if isinstance(expected, str):
        if _safe_constructor(expected):
            return _canonical(actual_raw) == _canonical(serialized_expected)
        return isinstance(decoded, str) and decoded == expected
    if isinstance(expected, (list, dict)):
        return _canonical(actual_raw) == _canonical(serialized_expected)
    return False


def _load_map(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_MAP_BYTES:
        raise ValueError("material map must be a regular JSON file no larger than 1 MiB")
    document = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(document, dict) or document.get("schemaVersion") != 1:
        raise ValueError("material map must be a JSON object with schemaVersion 1")
    if set(document) - {"schemaVersion", "materials"}:
        raise ValueError("material map contains unsupported top-level fields")
    materials = document.get("materials")
    if not isinstance(materials, dict):
        raise ValueError("material map must contain a materials object")
    checked = {}
    for identity, spec in materials.items():
        if not isinstance(identity, str) or not identity.startswith("res://"):
            raise ValueError(f"material map key must be res:// path: {identity!r}")
        file_part, separator, resource_id = identity.partition("::")
        path_part = file_part[6:].replace("\\", "/")
        if not path_part or any(part in {"", ".", ".."} for part in path_part.split("/")):
            raise ValueError(f"unsafe material identity: {identity!r}")
        if separator and not resource_id:
            raise ValueError(f"subresource identity has an empty resource id: {identity!r}")
        if not isinstance(spec, dict) or set(spec) - {"type", "parameters"}:
            raise ValueError(f"material entry {identity!r} must contain only type and parameters")
        material_type = spec.get("type")
        if material_type is not None and (not isinstance(material_type, str) or not _material_type(material_type)):
            raise ValueError(f"material type for {identity!r} must name a Godot Material resource")
        parameters = spec.get("parameters")
        if not isinstance(parameters, dict) or not parameters:
            raise ValueError(f"material entry {identity!r} requires a nonempty parameters object")
        checked_parameters = {}
        for key, value in parameters.items():
            if not isinstance(key, str) or not PROPERTY_KEY_RE.fullmatch(key):
                raise ValueError(f"unsafe material parameter key {key!r} in {identity!r}")
            _encode_value(value)
            checked_parameters[key] = value
        checked[identity] = {"type": material_type, "parameters": checked_parameters}
    return checked


def collect_materials(root: Path, max_files: int) -> tuple[dict[str, dict], list[dict]]:
    records: dict[str, dict] = {}
    findings = []
    files = walk_project(root, {".tscn", ".tres"}, max_files=max_files)
    for path in files:
        rel = relpath(root, path)
        try:
            text = read_text(path)
        except (OSError, ValueError) as exc:
            findings.append(finding("UnreadableMaterialFile", rel, "info", str(exc)))
            continue
        sections = parse_sections(text)
        header_type = None
        for section in sections:
            if section["kind"] == "gd_resource":
                header_type = decode_value(section["attrs"].get("type", '""'))
            if section["kind"] == "resource":
                material_type = header_type
                if _material_type(material_type):
                    identity = f"res://{rel}"
                    records[identity] = {"identity": identity, "path": path, "relative": rel,
                                         "type": str(material_type), "section": section, "text": text,
                                         "sections": sections}
            elif section["kind"] == "sub_resource":
                material_type = decode_value(section["attrs"].get("type", '""'))
                if _material_type(material_type):
                    resource_id = str(decode_value(section["attrs"].get("id", '""')))
                    identity = f"res://{rel}::{resource_id}"
                    records[identity] = {"identity": identity, "path": path, "relative": rel,
                                         "type": str(material_type), "section": section, "text": text,
                                         "sections": sections}
    return records, findings


def _override_body(body: str, values: dict) -> str:
    lines = body.splitlines()
    rows = _property_rows(body)
    replacements = {key: _encode_value(value) for key, value in values.items()}
    output = []
    cursor = 0
    seen = set()
    for row in rows:
        output.extend(lines[cursor:row["start"]])
        if row["key"] in replacements:
            output.append(f"{row['key']} = {replacements[row['key']]}")
            seen.add(row["key"])
        else:
            output.extend(lines[row["start"]:row["end"]])
        cursor = row["end"]
    output.extend(lines[cursor:])
    for key, value in replacements.items():
        if key not in seen:
            output.append(f"{key} = {value}")
    return "\n".join(output).lstrip("\n") + "\n"


def _section_text(section: dict) -> str:
    body = section.get("body", "")
    return f"[{section['header']}]\n{body}\n" if body else f"[{section['header']}]\n"


def build_override(record: dict, parameters: dict) -> str:
    source_sections = record["sections"]
    gd_header = next((section for section in source_sections if section["kind"] == "gd_resource"), None)
    format_version = 3
    if gd_header:
        raw_format = decode_value(gd_header["attrs"].get("format", "3"))
        if isinstance(raw_format, int) and raw_format in {2, 3}:
            format_version = raw_format
    dependencies = [section for section in source_sections if section["kind"] in {"ext_resource", "sub_resource"}]
    output = [f'[gd_resource type="{record["type"]}" load_steps={len(dependencies) + 1} format={format_version}]', ""]
    for section in dependencies:
        output.append(_section_text(section).rstrip())
        output.append("")
    body = _override_body(record["section"].get("body", ""), parameters)
    output.extend(("[resource]", body))
    return "\n".join(output).rstrip() + "\n"


def compare(root: Path, mapped: dict, strict_coverage: bool, max_files: int) -> dict:
    materials, findings = collect_materials(root, max_files)
    reports = []
    deviations = []
    for identity, record in sorted(materials.items()):
        contract = mapped.get(identity)
        if contract is None:
            severity = "error" if strict_coverage else "info"
            findings.append(finding("UnmappedMaterial", identity, severity,
                                    "material resource has no entry in the project map"))
            continue
        if contract["type"] and contract["type"] != record["type"]:
            findings.append(finding("MaterialTypeMismatch", identity, "error",
                                    f"project map expects {contract['type']}; file contains {record['type']}",
                                    actualType=record["type"], expectedType=contract["type"]))
        raw_props = _raw_properties(record["section"])
        mismatches = []
        for key, expected in sorted(contract["parameters"].items()):
            raw = raw_props.get(key)
            if not _matches(raw, expected):
                mismatch = {"parameter": key, "actual": decode_value(raw) if raw is not None else None,
                            "expected": expected, "present": raw is not None}
                mismatches.append(mismatch)
                deviations.append({"identity": identity, "parameter": key,
                                   "actual": mismatch["actual"], "expected": expected,
                                   "present": mismatch["present"]})
                findings.append(finding("MaterialDefaultMismatch", identity, "error",
                                        f"material parameter {key!r} differs from the project map",
                                        parameter=key, actual=mismatch["actual"], expected=expected,
                                        present=mismatch["present"]))
        reports.append({"identity": identity, "type": record["type"],
                        "parametersChecked": len(contract["parameters"]), "deviations": mismatches})
    for identity in sorted(set(mapped) - set(materials)):
        findings.append(finding("StaleMaterialMapEntry", identity, "warning",
                                "project map entry does not match a scanned text material resource"))
    return {"findings": findings, "materials": materials, "reports": reports,
            "deviations": deviations, "materialCount": len(materials)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--map", required=True, type=Path, help="JSON schemaVersion 1 expected material map")
    parser.add_argument("--strict-coverage", action="store_true",
                        help="treat scanned text materials without map entries as errors")
    parser.add_argument("--write-overrides", type=Path,
                        help="write full standalone .tres copies with mapped values into a new output directory")
    parser.add_argument("--max-files", type=int, default=20_000)
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.max_files <= 50_000:
            raise ValueError("--max-files must be from 1 to 50000")
        root = project_root(args.project)
        mapped = _load_map(args.map)
        report = compare(root, mapped, args.strict_coverage, args.max_files)
        overrides = []
        if args.write_overrides:
            with new_output_directory(args.write_overrides, [root]) as stage:
                for identity, record in sorted(report["materials"].items()):
                    contract = mapped.get(identity)
                    if contract is None:
                        continue
                    actual = _raw_properties(record["section"])
                    if not any(not _matches(actual.get(key), value)
                               for key, value in contract["parameters"].items()):
                        continue
                    suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
                    relative_output = Path("overrides") / f"{Path(record['relative']).name}.{suffix}.tres"
                    destination = stage / relative_output
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with destination.open("x", encoding="utf-8", newline="\n") as stream:
                        stream.write(build_override(record, contract["parameters"]))
                    overrides.append({"identity": identity, "path": relative_output.as_posix(),
                                      "type": record["type"], "parametersApplied": sorted(contract["parameters"])})
                write_json(stage / "material-overrides-manifest.json", {
                    "schemaVersion": 1, "tool": "MaterialDefaultAuditor", "telemetry": False,
                    "networkAccess": "NotPerformed", "sourceProject": str(root),
                    "overrides": overrides,
                    "limitations": ["Each override is a standalone .tres copy of the serialized material and its declared ext/sub-resource dependencies; it is not a live inheritance link to the source material.",
                                    "Generated resources should be opened/imported in the target Godot version before replacing project references."]})
        return finish("MaterialDefaultAuditor", report["findings"], args.text,
                      project=str(root), materialCount=report["materialCount"],
                      materials=report["reports"], deviationCount=len(report["deviations"]),
                      deviations=report["deviations"], overrides=overrides,
                      outputDirectory=str(args.write_overrides) if args.write_overrides else None,
                      telemetry=False, networkAccess="NotPerformed",
                      limitations=["Reads serialized .tres/.tscn Material resources; binary imported material caches and runtime-created materials are not decoded.",
                                   "A project map can key top-level materials by res://file.tres or scene subresources by res://scene.tscn::SubResourceId.",
                                   "Generated .tres files are standalone copies with mapped parameter values, not live inheritance links; validate them in the target Godot version before use."])
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return finish("MaterialDefaultAuditor", [finding("SetupError", str(args.project), "error", str(exc))],
                      args.text, telemetry=False, networkAccess="NotPerformed")


if __name__ == "__main__":
    raise SystemExit(main())
