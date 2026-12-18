"""Verify the ModelShed read-only Toolbox route against local Ollama."""

import argparse
import json
import os
from pathlib import Path
import subprocess
from urllib.request import build_opener, ProxyHandler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("launcher", "pwsh"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    command = [str(args.pwsh.resolve(strict=True)), "-NoProfile", "-NonInteractive",
               "-File", str(args.launcher.resolve(strict=True)), "modelshed"]
    opener = build_opener(ProxyHandler({}))

    def api(path):
        with opener.open("http://127.0.0.1:11434/api/" + path, timeout=8) as response:
            return json.load(response)

    def inventory():
        return sorted((row["name"], row["digest"], row["size"]) for row in api("tags")["models"])

    def run(argv, code=0):
        env = dict(os.environ, OLLAMA_HOST="http://127.0.0.1:1")
        result = subprocess.run(command + argv, env=env, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=25)
        if result.returncode != code:
            raise RuntimeError(f"Unexpected exit {result.returncode} for {argv[0]}.")
        return result

    start = inventory()
    version = api("version")["version"]
    if version not in run(["info"]).stdout:
        raise RuntimeError("ModelShed reported a different Ollama version.")
    listing = run(["list"]).stdout.splitlines()
    if start:
        n = next((i for i, line in enumerate(listing) if line.split()[:2] == ["NAME", "ID"]), -1)
        if n < 0:
            raise RuntimeError("Missing Ollama inventory table.")
        got = []
        for line in listing[n + 1:]:
            if not line.strip():
                break
            fields = line.split()
            if len(fields) < 2:
                raise RuntimeError("Malformed inventory row.")
            got.append((fields[0], fields[1]))
        if sorted(got) != sorted((name, digest.removeprefix("sha256:")[:12]) for name, digest, _ in start):
            raise RuntimeError("Model names or IDs do not match Ollama.")
    elif not any(line == "no models installed" for line in listing):
        raise RuntimeError("Missing empty inventory message.")

    # Missing operands are inert if the boundary regresses.
    for cmd in ("pull", "run", "add", "rm", "show"):
        if "Only these read-only commands" not in run([cmd], 2).stderr:
            raise RuntimeError("The Toolbox route did not refuse the command itself.")
    end = inventory()
    if start != end:
        raise RuntimeError("Ollama's installed model inventory changed during the test.")
    print(f"ModelShed: version and {len(start)} Ollama model rows match; inventory unchanged; command restrictions passed.")


if __name__ == "__main__":
    main()
