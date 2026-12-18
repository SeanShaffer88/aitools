"""Check an active DockLite Toolbox route against local Windows Docker Desktop."""

import argparse
import os
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("launcher", "pwsh", "docker"):
        parser.add_argument("--" + option, required=True, type=Path)
    args = parser.parse_args()
    for field in ("launcher", "pwsh", "docker"):
        setattr(args, field, str(getattr(args, field).resolve(strict=True)))

    with tempfile.TemporaryDirectory(prefix="toolbox-docklite-proof-") as tmp:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("DOCKER_")}
        env["DOCKER_CONFIG"] = tmp
        direct = [args.docker, "--host", "npipe:////./pipe/dockerDesktopLinuxEngine"]
        route = [args.pwsh, "-NoProfile", "-NonInteractive", "-File", args.launcher, "docklite"]

        def run(command, *, expected=0):
            result = subprocess.run(command, text=True, capture_output=True, env=env, timeout=25)
            if result.returncode != expected:
                raise RuntimeError(f"Unexpected exit {result.returncode}, expected {expected}.")
            return result

        info = run(route + ["info"]).stdout
        if "daemon: running" not in info:
            raise RuntimeError("DockLite did not report a running engine.")

        for cmd in (["ps"], ["ps", "--all"], ["images"]):
            expected = run(direct + cmd + ["--format", "{{.ID}}"]).stdout.splitlines()
            text = run(route + cmd).stdout.strip()
            if expected:
                if len(text.splitlines()) != len(expected) + 1 or not all(i in text for i in expected):
                    raise RuntimeError(f"Docker inventory changed or did not match for {cmd}.")
            elif not text.startswith("no "):
                raise RuntimeError(f"Unexpected empty-state output for {cmd}.")

        # Missing operands make these inert even if the wrapper regresses.
        for cmd in ("build", "run", "stop", "rm", "logs"):
            result = run(route + [cmd], expected=2)
            if "Only these read-only commands" not in result.stderr:
                raise RuntimeError(f"The Toolbox boundary did not reject {cmd} itself.")
    print("DockLite: daemon status, inventory parity, and command restrictions passed.")


if __name__ == "__main__":
    main()
