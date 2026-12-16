"""Check the Toolbox files and free space without starting a job."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys

import toolbox_run_control as control

CATALOG = importlib.util.spec_from_file_location(
    "_toolbox_catalog", Path(__file__).with_name("local-toolbox.py"))
LOCAL = importlib.util.module_from_spec(CATALOG)
CATALOG.loader.exec_module(LOCAL)
GIB = 1024 ** 3
IMAGE_CAP = 16 * GIB
CHILD_TOOLS = ("dev-headroom", "gaterunner", "local-helper-handoff",
               "publishpilot", "portableprofiles")


def sha_image(path):
    with path.open("rb") as stream:
        start = os.fstat(stream.fileno())
        if not 0 < start.st_size <= IMAGE_CAP:
            raise ValueError("sandbox image must be at most 16 GiB")
        verify = hashlib.sha256()
        length = 0
        for data in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            length += len(data)
            if length > start.st_size:
                raise ValueError("sandbox image changed during verification")
            verify.update(data)
        end = os.fstat(stream.fileno())
    if (length != start.st_size or end.st_size != start.st_size
            or end.st_mtime_ns != start.st_mtime_ns):
        raise ValueError("sandbox image changed during verification")
    return verify.hexdigest()


def sandbox(args):
    if args.sandbox_image is None:
        return {"status": "not_configured"}
    try:
        image = control.real_path(args.sandbox_image)
        size = image.stat().st_size
        if not 0 < size <= IMAGE_CAP:
            raise ValueError("sandbox image must be at most 16 GiB")
        sidecar = control.real_path(Path(str(image) + ".sha256"))
        recorded = LOCAL.small_file(sidecar, 80).decode("ascii").strip().lower()
        if recorded != args.image_sha256:
            raise ValueError("sandbox digest file does not match the approved digest")
        instance_drive = control.real_path(args.sandbox_drive, directory=True)
        free = shutil.disk_usage(instance_drive).free
        target = size * 2 + 2 * GIB
        if free < target:
            raise ValueError("free space is below the sandbox planning estimate")
        if args.verify_image and sha_image(image) != recorded:
            raise ValueError("sandbox image bytes do not match the approved digest")
        wsl = (Path(os.environ.get("SystemRoot", "C:\\Windows")) / "System32/wsl.exe"
               if sys.platform == "win32" else None)
        if wsl is None or not wsl.is_file():
            return {"status": "not_checked_here", "image_bytes": size,
                    "image_bytes_verified": args.verify_image}
        return {"status": "files_available", "image_bytes": size,
                "image_bytes_verified": args.verify_image, "free_disk_bytes": free,
                "estimated_disk_bytes": target, "wsl_started": False}
    except (OSError, ValueError) as exc:
        return {"status": "check_failed", "reason": str(exc)}


def readiness(args):
    report = {"schema": 1, "version": control.VERSION, "status": "needs_attention",
              "job_started": False, "issues": []}
    issues = report["issues"]
    lock = control.decode_lock(args.lock)
    tools = LOCAL.load_tools(control.real_path(args.config))
    pinned = set()
    for name, spec in sorted(lock["tools"].items()):
        try:
            control.verify_tool(lock, name)
            pinned.add(Path(spec["entry"]["path"]))
            if name in tools and tools[name] != Path(spec["entry"]["path"]):
                issues.append(f"Registered path differs from the pin: {name}")
        except (OSError, ValueError) as exc:
            issues.append(f"Tool pin failed for {name}: {exc}")
    for row in lock["child_pins"]:
        try:
            pinned.add(control.check_pin(row))
        except (OSError, ValueError) as exc:
            issues.append(f"Required file pin failed: {exc}")
    for name in CHILD_TOOLS:
        if tools.get(name) not in pinned:
            issues.append(f"Required tool path is not pinned: {name}")
    for name, path in sorted(tools.items()):
        if not path.is_file():
            issues.append(f"Registered tool file is missing: {name}")
    work = control.real_path(args.work_dir, directory=True)
    free = shutil.disk_usage(work).free
    if free < args.min_free_gib * GIB:
        issues.append("Free space is below the daily work limit")
    report.update(tools=len(tools), pinned_tools=len(lock["tools"]),
                  free_disk_bytes=free, required_disk_bytes=args.min_free_gib * GIB,
                  sandbox=sandbox(args))
    if args.require_sandbox and report["sandbox"]["status"] != "files_available":
        issues.append("The required sandbox file check did not pass")
    if args.verify_image and report["sandbox"]["status"] == "check_failed":
        issues.append("The requested sandbox image verification failed")
    if not issues:
        report["status"] = "ready"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--min-free-gib", type=int, default=8)
    parser.add_argument("--sandbox-image", type=Path)
    parser.add_argument("--sandbox-drive", type=Path)
    parser.add_argument("--image-sha256", type=str.lower)
    parser.add_argument("--verify-image", action="store_true")
    parser.add_argument("--require-sandbox", action="store_true")
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.min_free_gib <= 1024:
        parser.error("minimum free space must be 0 to 1024 GiB")
    if args.sandbox_image is not None:
        if args.sandbox_drive is None or not control.HEX.fullmatch(args.image_sha256 or ""):
            parser.error("the sandbox image needs a storage path and a 64-character digest")
    elif args.verify_image or args.require_sandbox or args.image_sha256 or args.sandbox_drive:
        parser.error("sandbox options need an image")
    try:
        report = readiness(args)
        code = 0 if report["status"] == "ready" else 1
    except (OSError, ValueError, RecursionError) as exc:
        report = {"schema": 1, "version": control.VERSION, "status": "invalid_input",
                  "job_started": False, "issues": [str(exc)]}
        code = 2
    if not args.text:
        print(json.dumps(report, sort_keys=True))
    else:
        print(f"Toolbox {report['version']}: {report['status'].replace('_', ' ')}")
        if "tools" in report:
            print(f"  {report['tools']} tool paths; {report['pinned_tools']} commands with file pins")
            print(f"  Work drive: {report['free_disk_bytes'] // GIB} GiB free")
            box = report["sandbox"]
            print(f"  Sandbox: {box['status'].replace('_', ' ')}")
            if box.get("status") == "files_available":
                detail = "image digest verified" if box["image_bytes_verified"] else "image bytes not checked"
                print(f"  Sandbox: {detail}; WSL was not started")
            if "reason" in box:
                print(f"  Sandbox: {box['reason']}")
        for issue in report["issues"]:
            print(f"  {issue}")
    return code


if __name__ == "__main__":
    sys.exit(main())
