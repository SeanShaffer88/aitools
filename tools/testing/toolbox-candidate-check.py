"""Prepare an approved one-file Python syntax job for the DevTools WSL sandbox."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

CHECKER = Path(__file__).with_name("toolbox-patch-check.py")
SPEC = importlib.util.spec_from_file_location("_candidate_patch_check", CHECKER)
PATCH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PATCH)

JOB = {"schemaVersion": 1, "timeoutSeconds": 30, "continueOnFailure": False,
       "steps": [{"name": "python-syntax", "executable": "/usr/bin/python3",
                  "arguments": ["-I", "-m", "py_compile", "candidate.py"],
                  "workingDirectory": ".", "timeoutSeconds": 10,
                  "expectedExitCodes": [0]}]}


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def path_argument(value):
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts:
        raise argparse.ArgumentTypeError("Use an absolute path without parent traversal")
    return path


def directory_chain(path):
    for directory in reversed([path, *path.parents]):
        PATCH.regular(directory, True)


def plan(root, patch, file, output):
    PATCH.require(file.lower().endswith(".py"), "Select one existing Python file")
    directory_chain(root)
    directory_chain(patch.parent)
    directory_chain(output.parent)
    PATCH.safe(output.name)
    PATCH.require(not output.parent.resolve().is_relative_to(root.resolve()),
                  "Put the job folder outside the project")
    PATCH.require(not output.exists() and not output.is_symlink(), "Job folder must not exist")
    snapshot = {}
    PATCH.check(root, patch, [file], 20, candidate=snapshot)
    report = {"schema": 1, "file": file, "root": str(root.resolve()),
              "patch": str(patch), "job_folder": str(output),
              "recipe": "wsl-python-syntax-v1", "job_sha256": sha(encode(JOB)),
              "checker_sha256": sha(CHECKER.read_bytes()),
              **{key + "_sha256": sha(data) for key, data in snapshot.items()}}
    return report, snapshot["proposed"]


def stage(output, proposed):
    # The job definition is created last. An incomplete folder is not a job.
    output.mkdir()
    (output / "src").mkdir()
    with (output / "src/candidate.py").open("xb") as target:
        target.write(proposed)
    with (output / "job.json").open("xb") as spec:
        spec.write(encode(JOB))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=path_argument)
    parser.add_argument("--patch", required=True, type=path_argument)
    parser.add_argument("--file", required=True)
    parser.add_argument("--job-folder", required=True, type=path_argument)
    parser.add_argument("--approve-sha256")
    args = parser.parse_args()
    out = {"schema": 1, "code_executed": False, "originals_modified": False}
    error = None
    try:
        report, proposed = plan(args.root, args.patch, args.file, args.job_folder)
        approval = sha(encode(report))
        out.update(report, approval_sha256=approval, status="planned")
        if args.approve_sha256 is not None:
            PATCH.require(args.approve_sha256 == approval, "Approval does not match current inputs")
            stage(args.job_folder, proposed)
            out["status"] = "staged"
    except (FileNotFoundError, PermissionError):
        error = "An input or the output parent is missing or not accessible"
    except OSError:
        error = "Cannot read the input or stage the job; do not run incomplete job folders"
    except ValueError as exc:
        error = str(exc)
    if error is not None:
        out.update(status="refused", error=error)
    print(json.dumps(out, sort_keys=True))
    return 1 if error is not None else 0


if __name__ == "__main__":
    sys.exit(main())
