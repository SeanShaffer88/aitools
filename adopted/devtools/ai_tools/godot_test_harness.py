"""Inspect Godot projects or run their existing headless workflows as JSON."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from .common import emit, read_text, stderr_error

ERROR = re.compile(r"^\s*(?:(?:SCRIPT|Parse|Shader) )?ERROR\s*:", re.I)
ASSERTION = re.compile(r"\b(?:assertion failed|assert failed)\b", re.I)
DETAIL_LIMIT = 100
TAIL_LIMIT = 20_000


def config_values(path):
    """Read ordinary one-line Godot settings without evaluating project code."""
    section = ""
    for line in read_text(path).splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
        elif "=" in line and not line.startswith(";"):
            key, value = line.split("=", 1)
            try:
                decoded = json.loads(value)
            except ValueError:
                continue
            if isinstance(decoded, str):
                yield section, key.strip(), decoded


def inspect_project(root):
    presets = root / "export_presets.cfg"
    settings = {(section, key): value
                for section, key, value in config_values(root / "project.godot")}
    return {
        "name": settings.get(("application", "config/name")),
        "mainScene": settings.get(("application", "run/main_scene")),
        "version": settings.get(("application", "config/version")),
        "exportPresets": [value for section, key, value in config_values(presets)
                          if re.fullmatch(r"preset\.\d+", section) and key == "name"]
                         if presets.is_file() else [],
    }


def project_entry(root, name, suffix):
    relative = name.removeprefix("res://")
    path = (root / relative).resolve(strict=True)
    if root not in path.parents or not path.is_file() or path.suffix.lower() not in suffix:
        raise ValueError(f"Expected an in-project {' or '.join(suffix)} file: {name}")
    return "res://" + path.relative_to(root).as_posix()


def summarize(stream, errors, assertions, remaining, matched):
    stream.seek(0)
    tail = ""
    detected = False
    while line := stream.readline(TAIL_LIMIT):
        tail = (tail + line)[-TAIL_LIMIT:]
        if ERROR.search(line):
            message = line.strip()
            if remaining[message]:
                remaining[message] -= 1
                matched.append(message)
                continue
            detected = True
            if len(errors) < DETAIL_LIMIT:
                errors.append(message[:1000])
        if len(assertions) < DETAIL_LIMIT and ASSERTION.search(line):
            assertions.append(line.rstrip()[:1000])
    return tail, detected


def launch(command, root, timeout, expected_errors=()):
    remaining = Counter(expected_errors)
    matched = []
    # File capture allows a complete error scan without loading unbounded output in RAM.
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as stdout:
        with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as stderr:
            code = None
            timed_out = False
            try:
                code = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL,
                                      stdout=stdout, stderr=stderr, timeout=timeout).returncode
            except subprocess.TimeoutExpired:
                timed_out = True
            errors, assertions = [], []
            out, out_error = summarize(stdout, errors, assertions, remaining, matched)
            err, err_error = summarize(stderr, errors, assertions, remaining, matched)
    missing = list(remaining.elements())
    return {
        "exitCode": code, "timedOut": timed_out, "timeoutSeconds": timeout,
        "passed": code == 0 and not (out_error or err_error or assertions or missing),
        "stdout": out, "stderr": err, "engineErrors": errors,
        "assertionFailures": assertions,
        "expectedEngineErrors": matched, "missingExpectedEngineErrors": missing,
    }


def structured_result(output):
    prefix = "GODOT_RESULT "
    reports = [line[len(prefix):] for line in output.splitlines() if line.startswith(prefix)]
    if len(reports) != 1:
        raise ValueError("Expected exactly one GODOT_RESULT report in output")
    value = json.loads(reports[0])
    if not isinstance(value, dict):
        raise ValueError("GODOT_RESULT must be a JSON object")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--godot", help="Path to Godot executable (not a batch file)")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--allow-project-code", action="store_true")
    parser.add_argument("--user-arg", action="append", default=[],
                        help="Argument passed after Godot's -- separator; repeat as needed")
    parser.add_argument("--expect-engine-error", action="append", default=[], metavar="EXACT_LINE",
                        help="For a test only, require one occurrence of this deliberate diagnostic")
    parser.add_argument("--json-result", action="store_true",
                        help="Require one GODOT_RESULT JSON object from a project script")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--inspect", action="store_true", help="Read metadata without launching Godot")
    actions.add_argument("--import", dest="import_assets", action="store_true")
    actions.add_argument("--test-script", metavar="FILE")
    actions.add_argument("--test-scene", metavar="FILE")
    actions.add_argument("--smoke-frames", type=int, metavar="FRAMES")
    for mode in ("debug", "release"):
        actions.add_argument(f"--export-{mode}", nargs=2, metavar=("PRESET", "OUTPUT"))
    args = parser.parse_args(argv)

    try:
        if not args.inspect and not args.allow_project_code:
            raise ValueError("Refusing to execute project code without --allow-project-code")
        root = args.project.resolve(strict=True)
        if not (root / "project.godot").is_file():
            raise ValueError("project.godot not found")
        payload = {"schemaVersion": 1, "tool": "GTHarness"}
        if args.inspect:
            if args.user_arg or args.expect_engine_error or args.json_result:
                raise ValueError("Test arguments and expected errors do not apply to inspection")
            emit({**payload, "action": "inspect", **inspect_project(root)})
            return 0

        if not 1 <= args.timeout <= 3600:
            raise ValueError("--timeout must be between 1 and 3600 seconds")
        exe = shutil.which(args.godot or "godot")
        if not exe or Path(exe).suffix.lower() in {".cmd", ".bat"}:
            raise ValueError("Godot executable not found; pass its executable path with --godot")
        command = [str(Path(exe).resolve()), "--headless", "--path", str(root)]
        artifact = None
        if args.test_script:
            action, flags = "test-script", ["--script", project_entry(root, args.test_script, (".gd",))]
        elif args.test_scene:
            action, flags = "test-scene", [project_entry(root, args.test_scene, (".tscn", ".scn"))]
        elif args.smoke_frames is not None:
            action = "smoke"
            if not 1 <= args.smoke_frames <= 3600:
                raise ValueError("--smoke-frames must be between 1 and 3600")
            flags = ["--quit-after", str(args.smoke_frames)]
        elif args.import_assets:
            action, flags = "import", ["--import"]
        else:
            action = "export-debug" if args.export_debug else "export-release"
            preset, output = args.export_debug or args.export_release
            if preset not in inspect_project(root)["exportPresets"]:
                raise ValueError(f"Unknown export preset: {preset}")
            artifact = Path(output).resolve()
            if not artifact.parent.is_dir() or any(artifact.parent.iterdir()):
                raise ValueError("Export output must be in an existing empty directory")
            flags = [f"--{action}", preset, str(artifact)]
        if args.user_arg:
            if action not in {"test-script", "test-scene", "smoke"}:
                raise ValueError("--user-arg applies to test scripts, test scenes and smoke runs only")
            flags += ["--", *args.user_arg]
        expected_errors = [line.strip() for line in args.expect_engine_error]
        if expected_errors and action not in {"test-script", "test-scene"}:
            raise ValueError("--expect-engine-error applies to test scripts and test scenes only")
        if len(expected_errors) > DETAIL_LIMIT or any(
            not ERROR.search(line) or len(line) > 1000 or len(line.splitlines()) != 1
            for line in expected_errors
        ):
            raise ValueError("--expect-engine-error needs an exact engine error line of 1-1000 characters")
        if args.json_result and action != "test-script":
            raise ValueError("--json-result applies to test scripts only")
        run = launch(command + flags, root, args.timeout, expected_errors)
        if args.json_result:
            try:
                run["result"] = structured_result(run["stdout"])
            except ValueError as error:
                run["passed"] = False
                run["resultError"] = str(error)
        if artifact is not None:
            exists = artifact.is_file() and artifact.stat().st_size > 0
            run.update(artifactPresent=exists)
            run["passed"] = run["passed"] and exists
        emit({**payload, "action": action, **run,
              "limitations": ["Runs project code; not a sandbox.",
                              "Output shows only the final 20,000 characters per stream."]})
        return 0 if run["passed"] else 2
    except (OSError, ValueError) as error:
        return stderr_error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
