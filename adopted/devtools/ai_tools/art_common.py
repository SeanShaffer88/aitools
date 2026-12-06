"""Shared bounded filesystem, palette, and result helpers for art-pipeline tools."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Iterable

from .common import emit

IMAGE_SUFFIXES = {".png", ".bmp"}
MAX_FILES = 5_000
MAX_JSON_BYTES = 1024 * 1024


def parse_color(value: str) -> tuple[int, int, int]:
    if not isinstance(value, str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", value):
        raise ValueError(f"invalid color {value!r}; expected #RRGGBB or #RRGGBBAA")
    text = value.lstrip("#")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def read_palette(path: Path) -> dict:
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_JSON_BYTES:
        raise ValueError("palette must be a regular JSON file no larger than 1 MiB")
    document = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(document, dict) or document.get("schemaVersion") != 1:
        raise ValueError("palette schemaVersion must be 1")
    if set(document) - {"schemaVersion", "name", "colors", "minLuminance", "maxLuminance", "minValueSpan"}:
        raise ValueError("palette contains unsupported fields")
    colors = document.get("colors")
    if not isinstance(colors, list) or not 1 <= len(colors) <= 512:
        raise ValueError("palette colors must contain 1..512 hex colors")
    parsed = [parse_color(color) for color in colors]
    if len(set(parsed)) != len(parsed):
        raise ValueError("palette contains exact duplicate RGB colors")
    for key in ("minLuminance", "maxLuminance", "minValueSpan"):
        if key in document and (type(document[key]) is not int or not 0 <= document[key] <= 255):
            raise ValueError(f"{key} must be an integer from 0 to 255")
    if "minLuminance" in document and "maxLuminance" in document and document["minLuminance"] > document["maxLuminance"]:
        raise ValueError("minLuminance must not exceed maxLuminance")
    if "name" in document and (not isinstance(document["name"], str) or len(document["name"]) > 120):
        raise ValueError("palette name must be a string of at most 120 characters")
    return {**document, "parsedColors": parsed}


def resolve_directory(path: Path, label: str = "input") -> Path:
    original = Path(path)
    if original.is_symlink():
        raise ValueError(f"{label} directory must not be a symlink")
    root = original.resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"{label} must be a directory")
    return root


def image_files(root: Path, max_files: int = MAX_FILES) -> list[Path]:
    root = resolve_directory(root)
    files = []
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in {".git", ".godot", "node_modules", "target", "bin", "obj", ".venv", "venv"}
                         and not (Path(current) / d).is_symlink())
        for name in sorted(names):
            path = Path(current) / name
            if path.is_symlink() or path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            files.append(path)
            if len(files) > max_files:
                raise ValueError(f"image tree exceeds {max_files} file limit")
    return files


def relative_posix(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        if os.name == "nt":
            return str(path).casefold().startswith(str(root).rstrip("\\/").casefold() + os.sep.casefold())
        return False


def _check_no_symlink_chain(path: Path) -> None:
    for item in (path, *path.parents):
        try:
            if item.is_symlink():
                raise ValueError(f"linked output path is not allowed: {item}")
        except OSError as exc:
            raise ValueError(f"cannot inspect output path: {item}") from exc


@contextmanager
def new_output_directory(target: Path, forbidden_roots: Iterable[Path] = ()):
    """Build in a unique sibling staging directory, then atomically publish a new output."""
    raw = Path(target)
    if not raw.name or raw.name in {".", ".."}:
        raise ValueError("output must name a new directory")
    parent = raw.parent.resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("output parent must already exist")
    _check_no_symlink_chain(parent)
    destination = parent / raw.name
    if destination.exists() or destination.is_symlink():
        raise ValueError("output directory must not already exist")
    for root in forbidden_roots:
        resolved_root = Path(root).resolve(strict=True)
        if destination == resolved_root or _is_within(destination, resolved_root):
            raise ValueError("output directory must be outside the scanned input tree")
    stage = Path(tempfile.mkdtemp(prefix=f".{raw.name}.stage-", dir=parent))
    committed = False
    try:
        yield stage
        if destination.exists() or destination.is_symlink():
            raise ValueError("output path appeared while processing; refusing to replace it")
        os.replace(stage, destination)
        committed = True
    finally:
        if not committed and stage.exists():
            shutil.rmtree(stage)


def write_json(path: Path, document: dict, pretty: bool = True) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(document, ensure_ascii=False, indent=2 if pretty else None,
                         separators=None if pretty else (",", ":")) + "\n"
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(payload)


def emit_result(tool: str, findings: list[dict], text: bool, **extra) -> int:
    errors = sum(f.get("severity") == "error" for f in findings)
    payload = {"schemaVersion": 1, "tool": tool, "valid": errors == 0,
               "findingCount": len(findings), "findings": findings, **extra}
    if text:
        lines = [f"{tool}: {'PASS' if errors == 0 else 'FAIL'} ({len(findings)} findings)"]
        for item in findings:
            lines.append(f"{item.get('severity', 'info').upper():7} {item.get('path', '')}: {item.get('message', item.get('code', ''))}")
        for key, value in extra.items():
            lines.append(f"{key}: {value}")
        emit("\n".join(lines), False)
    else:
        emit(payload, True)
    return 2 if errors else 0


def clamp_int(value: int, minimum: int, maximum: int, name: str) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be from {minimum} to {maximum}")
    return value
