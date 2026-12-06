"""Bounded, non-executing helpers for inspecting Godot text projects."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
from typing import Any, Iterable

from .common import MAX_FILE_BYTES, read_text

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "target", "bin", "obj", "build"}
MAX_PROJECT_FILES = 20_000
MAX_PROJECT_DEPTH = 64
SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*(?:[#;].*)?$")
ATTR_RE = re.compile(r'([A-Za-z_][\w/]*)\s*=\s*("(?:\\.|[^"\\])*"|&"(?:\\.|[^"\\])*"|[^\s\]]+)')
RES_PATH_RE = re.compile(r"res://([^\"'\s,\]\)]+)")
UID_RE = re.compile(r"uid://[A-Za-z0-9_/-]+")


def project_root(path: Path) -> Path:
    original = Path(path)
    if original.is_symlink():
        raise ValueError("project root must not be a symlink")
    root = original.resolve(strict=True)
    if not root.is_dir() or not (root / "project.godot").is_file():
        raise ValueError("project root must contain a regular project.godot")
    if (root / "project.godot").is_symlink():
        raise ValueError("project.godot must not be a symlink")
    return root


def walk_project(root: Path, suffixes: Iterable[str] | None = None, *,
                 include_cache: bool = False, max_files: int = MAX_PROJECT_FILES) -> list[Path]:
    root = Path(root).resolve(strict=True)
    allowed = {suffix.lower() for suffix in suffixes} if suffixes else None
    found: list[Path] = []
    for current, dirs, names in os.walk(root, followlinks=False):
        here = Path(current)
        try:
            depth = len(here.relative_to(root).parts)
        except ValueError:
            dirs[:] = []
            continue
        if depth >= MAX_PROJECT_DEPTH:
            dirs[:] = []
        dirs[:] = sorted(d for d in dirs
                         if (include_cache or d != ".godot") and d not in SKIP_DIRS
                         and not (here / d).is_symlink())
        for name in sorted(names):
            item = here / name
            if item.is_symlink() or (allowed and item.suffix.lower() not in allowed):
                continue
            found.append(item)
            if len(found) > max_files:
                raise ValueError(f"project scan exceeds {max_files} file limit")
    return found


def relpath(root: Path, path: Path) -> str:
    return Path(path).relative_to(Path(root)).as_posix()


def parse_sections(text: str) -> list[dict[str, Any]]:
    """Split Godot text resources at section headers while preserving each body."""
    sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in text.splitlines():
        match = SECTION_RE.match(line)
        if match:
            if current is not None:
                current["body"] = "\n".join(current.pop("lines"))
                sections.append(current)
            header = match.group(1).strip()
            kind = header.split(None, 1)[0]
            current = {"header": header, "kind": kind,
                       "attrs": parse_attrs(header[len(kind):]), "lines": []}
        elif current is not None:
            current["lines"].append(line)
    if current is not None:
        current["body"] = "\n".join(current.pop("lines"))
        sections.append(current)
    return sections


def parse_attrs(text: str) -> dict[str, str]:
    return {key: value for key, value in ATTR_RE.findall(text)}


def decode_value(raw: str) -> Any:
    value = raw.strip()
    if value.startswith('&"'):
        value = value[1:]
    if value.startswith('"'):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value[1:-1]
    node_path = re.fullmatch(r"NodePath\(\s*(\"(?:\\.|[^\"\\])*\")\s*\)", value)
    if node_path:
        try:
            return json.loads(node_path.group(1))
        except json.JSONDecodeError:
            return node_path.group(1)[1:-1]
    if value in {"true", "false"}:
        return value == "true"
    if re.fullmatch(r"-?\d+", value):
        try:
            return int(value)
        except ValueError:
            pass
    try:
        if re.fullmatch(r"-?(?:\d+\.\d*|\d*\.\d+)(?:[eE][+-]?\d+)?", value):
            return float(value)
    except ValueError:
        pass
    return value


def section_properties(section: dict[str, Any]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for line in section.get("body", "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", ";")) or "=" not in stripped:
            continue
        key, raw = stripped.split("=", 1)
        values[key.strip()] = decode_value(raw)
    return values


def parse_settings(text: str) -> dict[str, dict[str, Any]]:
    """Read single-line Godot config/resource properties without evaluating variants."""
    result: dict[str, dict[str, Any]] = {}
    sections = parse_sections(text)
    for section in sections:
        values = section_properties(section)
        result.setdefault(section["header"], {}).update(values)
    # project.godot uses section names without other header attributes.
    return result


def read_settings(path: Path) -> dict[str, dict[str, Any]]:
    return parse_settings(read_text(path))


def res_path(value: str) -> str | None:
    match = RES_PATH_RE.search(value)
    return "res://" + match.group(1) if match else None


def resolve_res(root: Path, value: str, *, must_exist: bool = False) -> Path:
    if not isinstance(value, str):
        raise ValueError("resource path must be text")
    relative = value.removeprefix("res://").replace("\\", "/")
    if not relative or relative.startswith("/") or any(part in {"", ".", ".."} for part in relative.split("/")):
        raise ValueError(f"unsafe Godot resource path: {value}")
    base = Path(root).resolve(strict=True)
    target = (base / Path(*relative.split("/"))).resolve(strict=must_exist)
    if target != base and base not in target.parents:
        raise ValueError(f"resource path escapes project root: {value}")
    if must_exist and not target.is_file():
        raise ValueError(f"resource file not found: {value}")
    return target


def parse_ext_resources(text: str) -> dict[str, str]:
    paths: dict[str, str] = {}
    for section in parse_sections(text):
        if section["kind"] != "ext_resource":
            continue
        identity = section["attrs"].get("id")
        path = section["attrs"].get("path")
        if identity and path:
            decoded = decode_value(path)
            if isinstance(decoded, str):
                paths[str(decode_value(identity))] = decoded
    return paths


def parse_packed_string_array(raw: str) -> list[str]:
    match = re.search(r"PackedStringArray\s*\((.*)\)", raw, re.S)
    if not match:
        return []
    values = []
    for token in re.findall(r'"(?:\\.|[^"\\])*"', match.group(1)):
        try:
            values.append(json.loads(token))
        except json.JSONDecodeError:
            continue
    return values


def parse_array_of_dicts(text: str, key: str) -> list[str]:
    """Return top-level dictionary slices inside a named array in Godot text."""
    key_match = re.search(r"(?:^|\n)\s*" + re.escape(key) + r"\s*=\s*\[", text)
    if not key_match:
        return []
    start = text.find("[", key_match.start()) + 1
    items: list[str] = []
    depth = 0
    brace_start: int | None = None
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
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
        elif char == "{":
            if depth == 0:
                brace_start = index
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0 and brace_start is not None:
                items.append(text[brace_start:index + 1])
                brace_start = None
        elif char == "]" and depth == 0:
            break
    return items


def array_field(text: str, field: str) -> str | None:
    match = re.search(r'"?' + re.escape(field) + r'"?\s*:\s*\[', text)
    if not match:
        return None
    start = text.find("[", match.start())
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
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
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return text[start + 1:index]
    return None
