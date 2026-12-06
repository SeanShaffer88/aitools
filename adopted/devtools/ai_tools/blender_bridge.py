"""Explicit, bounded headless Blender bridge used by art-pipeline commands."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SCRIPT_ROOT = Path(__file__).with_name("blender_scripts")
MAX_REPORT_BYTES = 16 * 1024 * 1024


def resolve_blender(value: str) -> str:
    if not value:
        raise ValueError("supply an explicit --blender executable path")
    candidate = Path(value)
    if candidate.exists():
        if candidate.is_symlink() or not candidate.is_file():
            raise ValueError("--blender must point to a regular executable file")
        return str(candidate.resolve())
    found = shutil.which(value)
    if not found:
        raise ValueError("Blender executable was not found; supply its explicit path")
    return found


def run_blender_script(blender: str, source: Path, script_name: str, config: dict,
                       timeout: int = 300) -> dict:
    """Run only a checked-in script with auto-execution disabled; never uses a shell."""
    raw_source = Path(source)
    if raw_source.is_symlink():
        raise ValueError("Blender input must be a regular non-symlink file")
    source = raw_source.resolve(strict=True)
    if not source.is_file() or source.stat().st_size > 1024 * 1024 * 1024:
        raise ValueError("Blender input must be a regular file no larger than 1 GiB")
    script = SCRIPT_ROOT / script_name
    if script.is_symlink() or not script.is_file():
        raise ValueError("checked-in Blender script is missing")
    if not 1 <= timeout <= 1800:
        raise ValueError("Blender timeout must be from 1 to 1800 seconds")
    with tempfile.TemporaryDirectory(prefix="devtools-blender-") as temp:
        temp_root = Path(temp)
        result_path = temp_root / "result.json"
        config_path = temp_root / "config.json"
        config = {**config, "resultPath": str(result_path)}
        config_path.write_text(json.dumps(config, ensure_ascii=True), encoding="utf-8")
        command = [blender, "--background", "--disable-autoexec"]
        if source.suffix.lower() == ".blend":
            command.append(str(source))
        command += ["--python", str(script), "--", str(config_path)]
        env = os.environ.copy()
        env["PYTHONNOUSERSITE"] = "1"
        env["BLENDER_USER_CONFIG"] = str(temp_root / "user-config")
        env["BLENDER_USER_SCRIPTS"] = str(temp_root / "user-scripts")
        try:
            completed = subprocess.run(command, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                timeout=timeout, shell=False, check=False, env=env)
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"Blender timed out after {timeout} seconds") from exc
        stdout_tail = (completed.stdout or "")[-4000:]
        stderr_tail = (completed.stderr or "")[-4000:]
        if not result_path.is_file():
            raise ValueError(f"Blender exited {completed.returncode} without a result report. "
                             f"stderr tail: {stderr_tail.strip()}")
        if result_path.stat().st_size > MAX_REPORT_BYTES:
            raise ValueError("Blender report exceeds the 16 MiB limit")
        try:
            report = json.loads(result_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("Blender wrote an invalid JSON report") from exc
        if not isinstance(report, dict) or report.get("schemaVersion") != 1:
            raise ValueError("Blender report schema is invalid")
        if completed.returncode != 0 and "error" not in report:
            report["childExitCode"] = completed.returncode
            report.setdefault("findings", []).append({"code": "BlenderChildFailure", "severity": "error",
                "message": "Blender returned a nonzero exit code", "stderrTail": stderr_tail})
        report["blenderExitCode"] = completed.returncode
        if stdout_tail:
            report["stdoutTail"] = stdout_tail
        if stderr_tail:
            report["stderrTail"] = stderr_tail
        return report
