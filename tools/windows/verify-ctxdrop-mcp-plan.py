"""Smoke-test the CtxDrop plan/execute boundary with an exact Windows MCP bundle."""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest_arg(value):
    if not re.fullmatch(r"[0-9A-Fa-f]{64}", value):
        raise argparse.ArgumentTypeError("expected 64 hexadecimal SHA-256 digits")
    return value.lower()


def snapshot(fixture):
    return {
        path.relative_to(fixture).as_posix(): None if path.is_dir() else sha256(path)
        for path in fixture.rglob("*")
    }


def smoke(args):
    require(os.name == "nt" and sys.getwindowsversion().build >= 22000 and
            platform.machine().lower() in {"amd64", "x86_64"}, "This proof requires Windows 11 x64.")
    bundle = args.bundle.resolve(strict=True)
    scratch = args.scratch.resolve(strict=True)
    require(scratch.is_dir(), "Scratch must already be a directory.")
    require(sha256(bundle) == args.bundle_sha256, "Bundle SHA-256 differs.")
    with tempfile.TemporaryDirectory(prefix="ctxdrop-plan-proof-", dir=scratch) as tmp:
        root = Path(tmp)
        require(root.resolve().parent == scratch, "Temporary folder is outside scratch.")
        app = root / "CtxDrop.exe"
        with zipfile.ZipFile(bundle) as archive:
            entries = [entry for entry in archive.infolist() if entry.filename == "server/CtxDrop.exe"]
            manifest_entries = [entry for entry in archive.infolist() if entry.filename == "manifest.json"]
            require(len(entries) == 1 and 0 < entries[0].file_size <= 256 * 1024 * 1024,
                    "Expected one bounded server executable in the bundle.")
            require(len(manifest_entries) == 1 and 0 < manifest_entries[0].file_size <= 64 * 1024,
                    "Expected one bounded manifest in the bundle.")
            manifest = json.loads(archive.read(manifest_entries[0]))
            require(any(isinstance(tool, dict) and tool.get("name") == "ctxdrop_plan_action" for tool in manifest["tools"]),
                    "The manifest does not advertise the plan tool.")
            # Read a single fixed name; never expand any caller-controlled archive path.
            with archive.open(entries[0]) as source, app.open("xb") as target:
                while chunk := source.read(1024 * 1024):
                    target.write(chunk)
        require(sha256(app) == args.exe_sha256, "Packaged executable SHA-256 differs.")
        (root / "CtxDrop.portable").touch()
        fixture = root / "fixtures"
        fixture.mkdir()
        source = fixture / "sample.txt"
        existing = fixture / "sample.html"
        output = fixture / "sample_2.html"
        new_folder = fixture / "not-created-by-plan"
        source.write_bytes(b"synthetic source")
        existing.write_bytes(b"previous result")
        before = snapshot(fixture)

        def cli(command, body=None):
            process = subprocess.run([str(app), *map(str, command)], cwd=root, input=body,
                                     capture_output=True, encoding="utf-8", timeout=45, check=False)
            require(process.returncode == 0, f"{command[0]} returned exit {process.returncode}.")
            return process.stdout

        def mcp(tool, parameters):
            messages = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                            "clientInfo": {"name": "synthetic-preflight-proof", "version": "1"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                 "params": {"name": tool, "arguments": parameters}},
            ]
            results = [json.loads(line) for line in cli(["mcp"], "".join(json.dumps(x)+"\n" for x in messages)).splitlines()]
            replies = [item for item in results if item.get("id") == 2]
            require(len(replies) == 1 and "result" in replies[0] and not replies[0]["result"].get("isError"),
                    f"{tool} did not return a successful MCP result.")
            return replies[0]["result"]["structuredContent"]

        cli_plan = json.loads(cli(["plan", "text.txt.html", "--out-dir", new_folder, "--json", source]))
        require(cli_plan["dry_run"] and cli_plan["groups"][0]["example_output"] == str(new_folder/"sample.html"),
                "CLI did not report the requested destination.")
        require(snapshot(fixture) == before and {p.name for p in root.iterdir()} ==
                {"CtxDrop.exe", "CtxDrop.portable", "fixtures"}, "CLI plan changed the fresh fixture or app state.")

        plan = mcp("ctxdrop_plan_action", {"action": "text.txt.html", "paths": [str(source), str(existing)]})
        require(plan["dry_run"] and plan["not_applicable"] == [str(existing)], "MCP did not report the skipped input.")
        group = plan["groups"][0]
        require(group["likely_collision"] == str(existing) and group["example_output"] == str(output),
                "MCP did not report the existing name and keep-both example.")
        require(snapshot(fixture) == before and {p.name for p in root.iterdir()} ==
                {"CtxDrop.exe", "CtxDrop.portable", "fixtures", "run.log"}, "MCP plan changed files beyond its lifecycle log.")
        log = (root/"run.log").read_text(encoding="utf-8").splitlines()
        require([line.rpartition("MCP server ")[2] for line in log] == ["started", "stopped"],
                "The MCP lifecycle log had unexpected records.")

        result = mcp("ctxdrop_run_action", {"action": "text.txt.html", "paths": [str(source)]})
        require(result["outputs"] == [str(output)] and b"synthetic source" in output.read_bytes(),
                "A real run did not produce the predicted keep-both output.")
        require(source.read_bytes() == b"synthetic source" and existing.read_bytes() == b"previous result",
                "The real action changed an original or pre-existing output.")

    return {"status": "passed", "bundle_sha256": args.bundle_sha256, "exe_sha256": args.exe_sha256,
            "cli_plan": "pass", "mcp_plan": "pass", "mcp_run": "pass",
            "source_and_existing_output_unchanged": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path, help="trusted CtxDrop .mcpb file")
    parser.add_argument("--bundle-sha256", required=True, type=digest_arg, help="trusted receipt digest for the bundle")
    parser.add_argument("--exe-sha256", required=True, type=digest_arg, help="trusted receipt digest for server/CtxDrop.exe")
    parser.add_argument("--scratch", required=True, type=Path, help="existing directory for fresh synthetic fixtures only")
    args = parser.parse_args()
    try:
        print(json.dumps(smoke(args), sort_keys=True))
    except (OSError, ValueError, KeyError, IndexError, TypeError, zipfile.BadZipFile, subprocess.TimeoutExpired) as error:
        print(f"CtxDrop MCP proof failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
