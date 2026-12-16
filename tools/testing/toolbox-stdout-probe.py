"""Compare one reviewed Python script's output inside a disposable sandbox."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

FILES = {"different": "baseline.py", "equal": "candidate.py"}
LIMIT = 4096


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compare(mode, script_hash, expected_hash):
    root = Path(__file__).resolve().parent
    source = root / FILES[mode]
    with source.open("rb") as stream:
        code = stream.read(131073)
    with (root / "expected.bin").open("rb") as stream:
        expected = stream.read(LIMIT + 1)
    if (len(code) > 131072 or not 0 < len(expected) <= LIMIT or
            sha(code) != script_hash or sha(expected) != expected_hash):
        return 2, {"status": "input_mismatch"}

    if sys.platform.startswith("linux"):
        import resource
        # Applies to this probe and its child, not to the sandbox runner.
        resource.setrlimit(resource.RLIMIT_FSIZE, (262144, 262144))
    with tempfile.TemporaryDirectory() as work, tempfile.TemporaryFile() as out, \
            tempfile.TemporaryFile() as err:
        target = Path(work) / "program.py"
        target.write_bytes(code)
        # Run only the reviewed snapshot. No project directory, inherited
        # secrets, input commands, program arguments, or package search path.
        env = {"SystemRoot": os.environ["SystemRoot"]} if os.name == "nt" else {}
        try:
            child = subprocess.run([sys.executable, "-I", "-S", "-B", str(target)],
                                   cwd=work, env=env, stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=err, timeout=5, check=False)
        except subprocess.TimeoutExpired:
            return 2, {"status": "timeout"}
        out.seek(0)
        err.seek(0)
        actual = out.read(LIMIT + 1)
        if child.returncode or err.read(1) or len(actual) > LIMIT:
            return 2, {"status": "invalid_program_result", "exit_code": child.returncode}
        equal = actual == expected
        passed = equal == (mode == "equal")
        return (0 if passed else 1), {"status": "pass" if passed else "mismatch",
                                     "matched_expected": equal,
                                     "stdout_bytes": len(actual)}


def main():
    try:
        if len(sys.argv) != 4 or sys.argv[1] not in FILES:
            raise ValueError("Invalid recipe")
        code, result = compare(*sys.argv[1:])
    except (OSError, ValueError):
        code, result = 2, {"status": "setup_failed"}
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
