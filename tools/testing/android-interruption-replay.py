"""Bridge a trusted Godot 4 fixture to the DevTools GameplayReplay protocol."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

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
            if run.returncode or b"SCRIPT ERROR:" in run.stderr or not result.is_file():
                raise ValueError("Godot adapter failed: " + run.stderr.decode(errors="replace")[-1000:])
            print(json.dumps(json.loads(result.read_bytes()), separators=(",", ":")))
    except (ValueError, OSError, subprocess.TimeoutExpired, AttributeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
