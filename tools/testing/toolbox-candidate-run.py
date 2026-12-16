"""Run an exact approved Python candidate with the pinned local WSL sandbox."""
import argparse
from contextlib import contextmanager
import ctypes
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import toolbox_run_control as control

ENTRY = Path(__file__).with_name("toolbox-candidate-check.py")
SPEC = importlib.util.spec_from_file_location("_candidate_run_stage", ENTRY)
STAGE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(STAGE)
ID = re.compile(r"[a-z][a-z0-9-]{0,39}\Z")
RESULT_CAP = 128 * 1024
GIB = 1024 ** 3


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    value = dict(pairs)
    require(len(pairs) == len(value), "duplicate fields in receipt")
    return value


def read_small(path, cap):
    path = control.real_path(path)
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        raw = stream.read(cap + 1)
        after = os.fstat(stream.fileno())
    require(len(raw) <= cap and len(raw) == before.st_size
            and before.st_mtime_ns == after.st_mtime_ns and before.st_nlink == 1,
            "file changed during read, is linked, or exceeds its limit")
    return raw


def decode(raw):
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)


def checked_launcher(args):
    engine = control.real_path(args.engine)
    runner = control.real_path(args.runner)
    require(engine.name.lower() == "pwsh.exe" and runner.name == "New-BuildSandbox.ps1",
            "use a reviewed PowerShell engine and DevTools sandbox")
    lib = control.real_path(runner.parent / "lib/build-sandbox/runner.py")
    lock_path = os.environ.get(control.LOCK_CONTEXT)
    if lock_path:
        cfg = control.decode_lock(lock_path)
        pins = {Path(row["path"]): row for row in cfg["child_pins"]}
        for path in (engine, runner, lib):
            require(path in pins, "a sandbox launcher file is not pinned")
            control.check_pin(pins[path])
    else:
        require(not args.execute, "execution requires the pinned Toolbox front door")
    return engine, runner, lib


def prepare(args, existing=False):
    root = control.real_path(args.scratch, directory=True)
    require(ID.fullmatch(args.name) is not None, "use a short lowercase run name")
    job = root / (args.name + "-job")
    result = root / (args.name + "-result")
    unused = root / (args.name + "-check") if existing else job
    require(existing or not (result.exists() or result.is_symlink()), "result folder already exists")
    image = control.real_path(args.image)
    sidecar = image.with_name(image.name + ".sha256")
    found = read_small(sidecar, 80).decode("ascii").strip().lower()
    require(control.HEX.fullmatch(args.image_sha256) is not None and args.image_sha256 == found,
            "image digest file does not match the reviewed digest")
    size = image.stat().st_size
    require(0 < size <= 16 * GIB, "sandbox image exceeds the approved size limit")
    # DevTools keeps its WSL instance files under LocalAppData.
    volume = control.real_path(args.sandbox_storage, directory=True)
    require(shutil.disk_usage(volume).free >= 2 * size + 2 * GIB,
            "sandbox storage has less free space than the planning estimate")
    engine, runner, lib = checked_launcher(args)
    candidate, sources, definition = STAGE.plan(args.root, args.patch, args.file, unused,
                                                args.expect_stdout)
    if existing:
        candidate["job_folder"] = str(job)
    plan = {"schema": 1, "source": candidate, "status": "planned", "executed": False,
            "result_folder": str(result), "image": str(image), "image_sha256": found,
            "engine_sha256": control.digest_file(engine), "runner_sha256": control.digest_file(runner),
            "runner_lib_sha256": control.digest_file(lib),
            "job_limits": {"workspace_mib": 256, "results_mib": 16,
                           "guest_timeout_seconds": definition["timeoutSeconds"],
                           "network": False, "toolbox_mount": False}}
    plan["plan_sha256"] = STAGE.sha(STAGE.encode(plan))
    return plan, sources, definition, job, result, engine, runner, image


def verify_job(job, sources, definition):
    require(read_small(job / "job.json", 16384) == STAGE.encode(definition),
            "staged job definition changed")
    src = control.real_path(job / "src", directory=True)
    require({p.name for p in src.iterdir()} == set(sources), "staged file set changed")
    for name, data in sources.items():
        require(read_small(src / name, 131072) == data, "staged input bytes changed")


def verify_result(host, exit_code, result, job, image, definition, sources):
    passed = exit_code == 0
    expected = host.get("source", {})
    summary = host.get("summary", {})
    require(exit_code in (0, 2) and host.get("passed") is passed
            and type(host.get("runnerExitCode")) is int and host["runnerExitCode"] == exit_code
            and host.get("timedOut") is False and host.get("cleanup") == "Unregistered"
            and host.get("imageIntegrity") == "Sha256Verified" and host.get("error") is None
            and Path(host.get("image", "")) == image and Path(host.get("jobFolder", "")) == job
            and Path(host.get("destination", "")) == result
            and expected == {"Files": len(sources), "Bytes": sum(len(v) for v in sources.values())}
            and summary.get("schemaVersion") == 1 and summary.get("passed") is passed
            and summary.get("network") == "disabled" and summary.get("devtoolsMounted") is False
            and summary.get("error") is None, "sandbox or cleanup evidence does not match the approved run")
    expected_names = [step["name"] for step in definition["steps"]]
    steps = summary.get("steps")
    require(type(steps) is list and 0 < len(steps) <= len(expected_names), "sandbox step evidence is missing")
    proof = []
    for index, step in enumerate(steps, 1):
        name = expected_names[index - 1]
        code = step.get("exitCode")
        ok = code == 0
        require(step.get("name") == name and type(code) is int and 0 <= code <= 2
                and step.get("timedOut") is False and step.get("error") is None
                and step.get("passed") is ok and (ok or index == len(steps)),
                "sandbox step evidence is not a normal result")
        stdout_name = f"steps/{index:02d}-{name}.stdout.log"
        stderr_name = f"steps/{index:02d}-{name}.stderr.log"
        require(step.get("stdout") == stdout_name and step.get("stderr") == stderr_name,
                "sandbox log locations do not match the approved steps")
        stdout = read_small(result / stdout_name, 32768)
        stderr = read_small(result / stderr_name, 32768)
        entry = {"name": name, "exit_code": code, "stdout_sha256": STAGE.sha(stdout),
                 "stderr_sha256": STAGE.sha(stderr)}
        if name != "python-syntax" and code in (0, 1):
            probe = decode(stdout)
            match = (code == 0) == (name == "candidate-matches")
            require(not stderr and probe.get("matched_expected") is match
                    and probe.get("status") == ("pass" if ok else "mismatch")
                    and type(probe.get("stdout_bytes")) is int
                    and 0 <= probe["stdout_bytes"] <= 4096, "output comparison evidence is inconsistent")
            entry["matched_expected"] = match
        proof.append(entry)
    require((passed and len(proof) == len(expected_names) and proof[-1]["exit_code"] == 0)
            or (not passed and proof[-1]["exit_code"] != 0), "sandbox outcome is inconsistent")
    return proof


@contextmanager
def hold_files(paths):
    """Share reads only for the exact files passed to the sandbox runner."""
    kernel = ctypes.WinDLL("kernel32.dll", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                       ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p)
    create.restype = ctypes.c_void_p
    close = kernel.CloseHandle
    close.argtypes = (ctypes.c_void_p,)
    close.restype = ctypes.c_int
    handles = []
    try:
        for path in paths:
            fd = create(str(control.real_path(path)), 0x80000000, 1, None, 3, 0x80, None)
            if fd is None or fd == ctypes.c_void_p(-1).value:
                raise OSError(ctypes.get_last_error(), "cannot hold reviewed sandbox input for shared reads")
            handles.append(fd)
        yield
    finally:
        for fd in reversed(handles):
            close(fd)


def run_plan(args, prepared):
    plan, sources, definition, job, result, engine, runner, image = prepared
    require(sys.platform == "win32", "local sandbox execution requires Windows")
    require(args.approve_sha256 == plan["plan_sha256"], "approval does not match current files")
    STAGE.stage(job, sources, definition)
    verify_job(job, sources, definition)
    command = [str(engine), "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(runner),
               "-JobFolder", str(job), "-Destination", str(result), "-ImagePath", str(image),
               "-NoDevTools", "-WorkspaceSizeMB", "256", "-ResultsSizeMB", "16", "-Json"]
    started = time.monotonic()
    files = (image, image.with_name(image.name + ".sha256"), engine, runner,
             runner.parent / "lib/build-sandbox/runner.py", job / "job.json",
             *(job / "src" / name for name in sources))
    with hold_files(files):
        verify_job(job, sources, definition)
        before, *_ = prepare(args, existing=True)
        require(before == plan, "the original inputs or runner changed before launch")
        with tempfile.TemporaryFile() as capture, control.audited_external(command, cwd=job.parent) as event:
            process = subprocess.run(command, cwd=job.parent, env=control.clean_environment(),
                                     stdin=subprocess.DEVNULL, stdout=capture, stderr=subprocess.DEVNULL,
                                     check=False)
            event.update(status="finished", exit_code=process.returncode)
        verify_job(job, sources, definition)
        after, *_ = prepare(args, existing=True)
        require(after == plan, "the original inputs or runner changed during the check")
    raw = read_small(result / "host/run.json", RESULT_CAP)
    steps = verify_result(decode(raw), process.returncode, result, job, image, definition, sources)
    receipt = {"schema": 1, "status": "passed" if process.returncode == 0 else "failed",
               "executed": True, "originals_modified": False, "plan_sha256": plan["plan_sha256"],
               "recipe": plan["source"]["recipe"], "job_sha256": plan["source"]["job_sha256"],
               "source_sha256": plan["source"]["original_sha256"],
               "candidate_sha256": plan["source"]["proposed_sha256"],
               "image_sha256": plan["image_sha256"], "host_receipt_sha256": STAGE.sha(raw),
               "runner_sha256": plan["runner_sha256"], "elapsed_ms": round((time.monotonic() - started) * 1000),
               "steps": steps}
    with (result / "toolbox-receipt.json").open("xb") as output:
        output.write(STAGE.encode(receipt))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for flag in ("root", "patch", "scratch", "engine", "runner", "image", "sandbox-storage"):
        parser.add_argument("--" + flag, type=STAGE.path_argument, required=True)
    parser.add_argument("--expect-stdout", type=STAGE.path_argument)
    parser.add_argument("--image-sha256", type=str.lower, required=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--approve-sha256")
    args = parser.parse_args(argv)
    try:
        prepared = prepare(args)
        if args.execute:
            report = run_plan(args, prepared)
            code = 0 if report["status"] == "passed" else 1
        else:
            require(not args.approve_sha256, "approval requires --execute")
            report, code = prepared[0], 0
    except (OSError, ValueError, TypeError, AttributeError, RecursionError) as exc:
        report = {"schema": 1, "status": "unverified", "error": str(exc),
                  "completed_checks_claimed": False}
        code = 2
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
