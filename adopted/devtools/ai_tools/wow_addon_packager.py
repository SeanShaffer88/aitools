"""Create a reviewed, local-only WoW addon ZIP from validated TOC loads."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import zipfile
from typing import Any

from .agent_reports import AgentArgumentParser, agent_error
from .common import finish, finding
from .toc_manifest_linter import main as toc_linter_main

MAX_PACKAGE_FILES = 5_000
MAX_FILE_BYTES = 128 * 1024 * 1024
MAX_TOTAL_BYTES = 512 * 1024 * 1024
ADDON_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")


def _signature(info: os.stat_result) -> tuple[int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _safe_relative(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError("package paths must be non-empty relative file paths")
    normalized = value.replace("\\", "/")
    parts = normalized.split("/")
    if (normalized.startswith("/") or ":" in normalized
            or any(part in {"", ".", ".."} for part in parts)
            or any(character in "*?[]" or ord(character) < 32 for character in normalized)):
        raise ValueError(f"unsafe package path: {value!r}")
    return PurePosixPath(*parts).as_posix()


def _source_file(root: Path, relative: str) -> Path:
    parts = relative.split("/")
    candidate = root
    for part in parts:
        candidate = candidate / part
        if candidate.is_symlink():
            raise ValueError(f"linked addon paths are not packaged: {relative}")
    resolved = candidate.resolve(strict=True)
    if root not in resolved.parents or not resolved.is_file():
        raise ValueError(f"package input is not a contained regular file: {relative}")
    if not stat.S_ISREG(resolved.stat().st_mode):
        raise ValueError(f"package input is not a regular file: {relative}")
    return resolved


def _inspect_source(path: Path, relative: str) -> dict[str, Any]:
    if path.is_symlink():
        raise ValueError(f"linked addon paths are not packaged: {relative}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError(f"package input is not a regular file: {relative}")
        if before.st_size > MAX_FILE_BYTES:
            raise ValueError(f"package input exceeds the {MAX_FILE_BYTES}-byte file limit: {relative}")
        size = 0
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
        after = os.fstat(stream.fileno())
    if _signature(before) != _signature(after) or path.stat().st_size != size:
        raise ValueError(f"package input changed while it was inspected: {relative}")
    return {"path": relative, "sizeBytes": size, "sha256": digest.hexdigest(),
            "_signature": _signature(after)}


def _lint_addon(root: Path, toc: Path | None, interface: int) -> tuple[int, dict[str, Any]]:
    arguments = [str(root), "--interface", str(interface)]
    if toc is not None:
        arguments.extend(("--toc", str(toc)))
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = toc_linter_main(arguments)
    try:
        report = json.loads(output.getvalue())
    except json.JSONDecodeError as exc:
        raise RuntimeError("TOC linter did not return a JSON report") from exc
    if not isinstance(report, dict):
        raise RuntimeError("TOC linter returned a malformed report")
    return code, report


def _selected_toc(root: Path, requested: Path | None) -> Path:
    if requested is None:
        candidates = list(root.glob("*.toc"))
        if len(candidates) != 1:
            raise ValueError(f"expected one root-level .toc file, found {len(candidates)}; pass --toc")
        candidate = candidates[0]
    else:
        candidate = requested if requested.is_absolute() else root / requested
    if candidate.is_symlink():
        raise ValueError("selected TOC must not be a symlink")
    toc = candidate.resolve(strict=True)
    if root not in toc.parents or toc.parent != root or toc.suffix.lower() != ".toc":
        raise ValueError("selected TOC must be a root-level .toc inside the addon")
    return _source_file(root, toc.relative_to(root).as_posix())


def _output_path(raw: Path, root: Path) -> Path:
    if raw.name in {"", ".", ".."} or raw.suffix.lower() != ".zip":
        raise ValueError("--output must name a new .zip file")
    raw_parent = raw.parent.absolute()
    for item in (raw_parent, *raw_parent.parents):
        if item.is_symlink():
            raise ValueError("output path ancestors must not be symlinks")
    parent = raw_parent.resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("output parent directory must already exist")
    destination = parent / raw.name
    if destination.exists() or destination.is_symlink():
        raise ValueError("output archive already exists; refusing to overwrite it")
    if destination == root or root in destination.parents:
        raise ValueError("output archive must be outside the addon source tree")
    return destination


def _collect_files(root: Path, toc_report: dict[str, Any], toc_path: Path,
                   extras: list[str]) -> list[dict[str, Any]]:
    requested = [toc_path.relative_to(root).as_posix()]
    load_order = toc_report.get("loadOrder", [])
    if not isinstance(load_order, list):
        raise ValueError("TOC linter report has no valid load-order list")
    for item in load_order:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise ValueError("TOC linter returned a malformed load-order record")
        requested.append(item["path"])
    requested.extend(extras)

    entries: list[dict[str, Any]] = []
    by_fold: dict[str, str] = {}
    for value in requested:
        relative = _safe_relative(value)
        folded = relative.casefold()
        if folded in by_fold:
            if by_fold[folded] != relative:
                raise ValueError(f"case-colliding package paths: {by_fold[folded]} and {relative}")
            continue
        by_fold[folded] = relative
        path = _source_file(root, relative)
        record = _inspect_source(path, relative)
        entries.append({**record, "_source": path})
        if len(entries) > MAX_PACKAGE_FILES:
            raise ValueError(f"package exceeds {MAX_PACKAGE_FILES} files")
    total = sum(item["sizeBytes"] for item in entries)
    if total > MAX_TOTAL_BYTES:
        raise ValueError(f"package exceeds the {MAX_TOTAL_BYTES}-byte total input limit")
    return entries


def _write_archive(destination: Path, addon_name: str, entries: list[dict[str, Any]]) -> None:
    created_identity: tuple[int, int] | None = None
    try:
        with destination.open("xb") as output:
            initial = os.fstat(output.fileno())
            created_identity = (initial.st_dev, initial.st_ino)
            with zipfile.ZipFile(output, mode="w", compression=zipfile.ZIP_DEFLATED,
                                 compresslevel=6, strict_timestamps=True) as archive:
                for item in entries:
                    source = item["_source"]
                    relative = item["path"]
                    if source.is_symlink():
                        raise ValueError(f"package input became a link: {relative}")
                    info = zipfile.ZipInfo(f"{addon_name}/{relative}", date_time=(1980, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.create_system = 3
                    info.external_attr = (stat.S_IFREG | 0o644) << 16
                    digest = hashlib.sha256()
                    copied = 0
                    with source.open("rb") as input_stream:
                        before = os.fstat(input_stream.fileno())
                        if _signature(before) != item["_signature"]:
                            raise ValueError(f"package input changed after review: {relative}")
                        with archive.open(info, mode="w", force_zip64=True) as output_stream:
                            for chunk in iter(lambda: input_stream.read(1024 * 1024), b""):
                                copied += len(chunk)
                                digest.update(chunk)
                                output_stream.write(chunk)
                        after = os.fstat(input_stream.fileno())
                    if (_signature(before) != _signature(after)
                            or copied != item["sizeBytes"]
                            or digest.hexdigest() != item["sha256"]
                            or source.stat().st_size != copied):
                        raise ValueError(f"package input changed while it was copied: {relative}")
            output.flush()
            os.fsync(output.fileno())
    except BaseException:
        if created_identity is not None:
            try:
                current = destination.lstat()
                if (stat.S_ISREG(current.st_mode)
                        and (current.st_dev, current.st_ino) == created_identity):
                    destination.unlink()
            except OSError:
                pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = AgentArgumentParser(description=__doc__, report_tool="WowAddonPackager")
    parser.add_argument("addon", type=Path, help="local addon source directory")
    parser.add_argument("--interface", type=int, required=True, help="target client's numeric TOC interface")
    parser.add_argument("--toc", type=Path, help="root-level TOC path, relative to the addon unless absolute")
    parser.add_argument("--addon-name", help="archive root name; defaults to the selected TOC basename")
    parser.add_argument("--include", action="append", default=[], metavar="RELATIVE_FILE",
                        help="explicitly include a referenced asset or extra file; repeatable, no globs")
    parser.add_argument("--output", type=Path, required=True, help="new .zip path outside the addon tree")
    parser.add_argument("--apply", action="store_true", help="write the reviewed package (default is plan-only)")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="emit the shared agent JSON envelope (default)")
    output.add_argument("--text", action="store_true", help="emit a human-readable summary")
    args = parser.parse_args(argv)

    try:
        if not 1 <= args.interface <= 9_999_999:
            raise ValueError("--interface must be a positive integer no greater than 9999999")
        if len(args.include) > MAX_PACKAGE_FILES:
            raise ValueError(f"--include may be repeated at most {MAX_PACKAGE_FILES} times")
        raw_root = args.addon.expanduser()
        if raw_root.is_symlink():
            raise ValueError("addon source directory must not be a symlink")
        root = raw_root.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("addon source must be a directory")
        toc_path = _selected_toc(root, args.toc)
        archive_output = _output_path(args.output.expanduser(), root)
        linter_code, lint_report = _lint_addon(root, toc_path, args.interface)
        if linter_code != 0 or lint_report.get("valid") is not True:
            findings = lint_report.get("findings", [])
            if not isinstance(findings, list) or not findings:
                findings = [finding("TocAuditFailed", str(root), "error",
                                    "The TOC linter did not confirm a valid addon.")]
            return finish("WowAddonPackager", findings, args.text,
                          addon=str(root), output=str(archive_output), archiveWritten=False,
                          validation=lint_report,
                          limitations=["Packaging is blocked until TOC/XML audit errors are resolved."])

        addon_name = args.addon_name or toc_path.stem
        if not ADDON_NAME.fullmatch(addon_name):
            raise ValueError("archive addon name must match [A-Za-z][A-Za-z0-9_-]{0,63}")
        if toc_path.stem != addon_name:
            raise ValueError("selected TOC basename must match --addon-name")
        entries = _collect_files(root, lint_report, toc_path, args.include)
        lint_findings = lint_report.get("findings", [])
        if not isinstance(lint_findings, list):
            lint_findings = []
        report_extra: dict[str, Any] = {
            "addon": str(root),
            "addonName": addon_name,
            "interface": args.interface,
            "output": str(archive_output),
            "archiveWritten": False,
            "fileCount": len(entries),
            "totalBytes": sum(item["sizeBytes"] for item in entries),
            "files": [{key: item[key] for key in ("path", "sizeBytes", "sha256")} for item in entries],
            "validation": lint_report,
            "limitations": [
                "Only the selected TOC, its statically listed/XML-loaded files, and explicit --include paths are packaged.",
                "Dynamic Lua paths, .pkgmeta externals, runtime dependencies, and client behavior are not inferred.",
                "The tool does not execute addon code, fetch dependencies, or upload/publish the archive.",
            ],
        }
        if args.apply:
            _write_archive(archive_output, addon_name, entries)
            report_extra.update(archiveWritten=True,
                                archiveSizeBytes=archive_output.stat().st_size,
                                archiveSha256=_hash_path(archive_output))
        return finish("WowAddonPackager", lint_findings, args.text, **report_extra)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        report = agent_error("WowAddonPackager", str(exc))
        if args.text:
            print(f"WowAddonPackager: error: {exc}")
        else:
            print(json.dumps(report, ensure_ascii=False, separators=(",", ":")), file=sys.stderr)
        return 1


def _hash_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
