"""Bridge a trusted Godot 4 fixture to the DevTools GameplayReplay protocol."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

# Godot may emit a diagnostic yet still write a plausible response and quit(0).
# Remove ANSI CSI formatting (e.g. the colored ERROR prefix) only for inspection;
# subprocess capture and the JSON protocol remain unchanged.
_ANSI_CSI = re.compile(rb"\x1b\[[0-?]*[ -/]*[@-~]")


def engine_diagnostic(stdout: bytes, stderr: bytes) -> str | None:
    for stream, data in (("stderr", stderr), ("stdout", stdout)):
        for raw in _ANSI_CSI.sub(b"", data).splitlines():
            line = raw.lstrip(b" \t")
            if line.startswith((b"SCRIPT ERROR:", b"ERROR:")) or (
                stream == "stderr" and b"SCRIPT ERROR:" in line
            ):
                # Keep the previous stderr SCRIPT ERROR substring rejection and
                # bound the message; do not forward a potentially huge capture.
                return f"{stream} diagnostic: {line[:1000].decode(errors='replace')}"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--godot", required=True, type=Path)
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[2] / "fixtures/testing/android-interruption")
    args = parser.parse_args()
    raw = sys.stdin.buffer.read(1048577)
    try:
        if len(raw) > 1048576:
            raise ValueError("request exceeds 1 MiB")
        request = json.loads(raw)
        if request.get("schemaVersion") != 1:
            raise ValueError("expected schema version 1")
        with tempfile.TemporaryDirectory(prefix="godot-interruption-") as directory:
            folder = Path(directory)
            source, result = folder / "request.json", folder / "response.json"
            source.write_bytes(raw)
            run = subprocess.run([str(args.godot.resolve(strict=True)), "--headless",
                                  "--path", str(args.project.resolve(strict=True)),
                                  "--script", "res://replay.gd", "--", str(source), str(result)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=12)
            diagnostic = engine_diagnostic(run.stdout, run.stderr)
            if diagnostic:
                raise ValueError("Godot adapter failed: " + diagnostic)
            if run.returncode or not result.is_file():
                raise ValueError("Godot adapter failed: " + run.stderr.decode(errors="replace")[-1000:])
            print(json.dumps(json.loads(result.read_bytes()), separators=(",", ":")))
    except (ValueError, OSError, subprocess.TimeoutExpired, AttributeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
