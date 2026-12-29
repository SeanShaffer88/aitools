"""Optional, fixed local MCP SDK compatibility smoke; no arbitrary target runner."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import contextmanager
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import os
from datetime import timedelta
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
PROTOCOL = "2025-11-25"
PROFILES = {
    "toolbox": (
        "toolbox-mcp-discovery.py",
        {"toolbox_list", "toolbox_describe"},
    ),
    "filetype": (
        "filetype-test-pack-mcp.py",
        {"filetype_list", "filetype_describe", "filetype_plan",
         "filetype_generate", "filetype_verify"},
    ),
}


class CheckFailed(Exception):
    """Only fixed labels, never raw tool responses or private paths."""


def require(condition, label):
    if not condition:
        raise CheckFailed(label)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate_json_property")
        result[key] = value
    return result


def reject_constant(_):
    raise CheckFailed("nonfinite_json")


def finite_float(value):
    result = float(value)
    require(math.isfinite(result), "nonfinite_json")
    return result


def canonical_json(value):
    # Distinguish JSON booleans from numbers and reject non-finite values,
    # rather than relying on Python's permissive object equality.
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def parse_result(result, *, structured, error=False):
    require(bool(result.isError) == error, "unexpected_tool_status")
    require(len(result.content) == 1 and result.content[0].type == "text",
            "unexpected_content_shape")
    data = json.loads(result.content[0].text, object_pairs_hook=unique_pairs,
                      parse_constant=reject_constant, parse_float=finite_float)
    require(type(data) is dict, "unexpected_json_shape")
    if structured:
        require(result.structuredContent is not None and
                canonical_json(data) == canonical_json(result.structuredContent),
                "structured_content_mismatch")
    return data


async def probe(profile, session, scratch):
    from mcp.shared.exceptions import McpError

    initialized = await session.initialize()
    require(initialized.protocolVersion == PROTOCOL, "unexpected_protocol")
    listing = await session.list_tools()
    names = [tool.name for tool in listing.tools]
    require(len(names) == len(set(names)) and set(names) == PROFILES[profile][1]
            and not listing.nextCursor, "unexpected_tool_inventory")
    checks = ["initialize", "exact_tool_inventory"]
    async def call(name, args, *, structured=False, error=False):
        result = await session.call_tool(name, args)
        return parse_result(result, structured=structured, error=error)

    if profile == "toolbox":
        listing_data = await call("toolbox_list", {"category": "testing"})
        require([tool["id"] for tool in listing_data["tools"]] == ["check-plan"],
                "unexpected_public_list")
        checks.append("read_only_list")
        description = await call("toolbox_describe", {"id": "ctxslice"})
        require(description["id"] == "ctxslice" and description["category"] == "context",
                "unexpected_public_description")
        checks.append("read_only_describe")
        try:
            await session.call_tool("toolbox_describe", {"id": "../synthetic-invalid"})
        except McpError as exc:
            require(exc.error.code == -32602, "unexpected_refusal_code")
        else:
            raise CheckFailed("missing_refusal")
        checks.append("invalid_argument_refused")
    else:
        data = await call("filetype_describe", {"id": "png-red"}, structured=True)
        require(data["id"] == "png-red", "unexpected_fixture_description")
        checks.append("structured_description")
        plan = await call("filetype_plan",
                          {"name": "sdk-smoke", "select": ["png-red"]},
                          structured=True)
        require(plan["status"] == "no-write" and plan["plan"]["ids"] == ["png-red"]
                and plan["name"] == "sdk-smoke", "unexpected_plan")
        require(len(plan["plan_sha256"]) == 64 and
                all(c in "0123456789abcdef" for c in plan["plan_sha256"]),
                "invalid_plan_digest")
        require(not list(scratch.iterdir()), "unexpected_scratch_write")
        checks.append("read_only_plan")
        try:
            await session.call_tool("filetype_describe", {"id": "../synthetic-invalid"})
        except McpError as exc:
            require(exc.error.code == -32602, "unexpected_refusal_code")
        else:
            raise CheckFailed("missing_refusal")
        checks.append("invalid_argument_refused")
    return {"protocol": initialized.protocolVersion, "tools": sorted(names), "checks": checks}


async def run_profile(profile, scratch, err):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    script = ROOT / "tools" / "testing" / PROFILES[profile][0]
    digest = hashlib.sha256(script.read_bytes()).hexdigest()
    args = ["-I", "-B", str(script)]
    if profile == "filetype":
        args += ["--scratch-root", str(scratch)]
    params = StdioServerParameters(command=sys.executable, args=args, cwd=str(scratch))
    async with stdio_client(params, errlog=err) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=5)) as session:
            result = await probe(profile, session, scratch)
    require(not list(scratch.iterdir()), "unexpected_scratch_write")
    err.seek(0)
    require(not err.read(1), "unexpected_server_stderr")
    require(hashlib.sha256(script.read_bytes()).hexdigest() == digest,
            "script_changed_during_run")
    return {"profile": profile, "script_sha256": digest, "stderr_empty": True,
            "scratch_empty": True, **result}


def filetype_core():
    # Load only the exact reviewed adjacent core that the fixed FileType
    # server uses. No client path, command, SDK or developer configuration.
    path = ROOT / "tools" / "testing" / "filetype-test-pack.py"
    spec = importlib.util.spec_from_file_location("fixed_filetype_smoke_core", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def scratch_parent(value):
    """Use the server's local admission before creating any temporary child."""
    core = filetype_core()
    try:
        return core.local_scratch(value)
    except (core.Refused, core.ARCHIVE.InputError, core.ARCHIVE.Finding, OSError, ValueError) as exc:
        labels = {"SCRATCH_NOT_DEDICATED": "scratch_parent_not_dedicated",
                  "SCRATCH_IN_REPOSITORY": "scratch_parent_in_repository",
                  "LOCAL_FIXED_DRIVE_REQUIRED": "scratch_parent_not_fixed_local_drive"}
        raise CheckFailed(labels.get(str(exc), "invalid_scratch_parent")) from None


def toolbox_parent(core):
    # Avoid tempfile.gettempdir(), which can write a probe file before a
    # Windows UNC/mapped drive can be refused. Use an explicit system-local
    # candidate; no user argument is accepted for the Toolbox profile.
    if os.name == "nt":
        value = os.environ.get("LOCALAPPDATA")
        require(bool(value), "toolbox_scratch_unavailable")
        value = str(Path(value) / "Temp")
    else:
        value = os.getenv("TMPDIR") or "/tmp"
    try:
        path = core.ARCHIVE.absolute_root(value)
        core.local_fixed_drive(path)
        core.ARCHIVE.ancestors(path)
        require(path == path.resolve(strict=True), "toolbox_scratch_alias")
        return path
    except (core.Refused, core.ARCHIVE.InputError, core.ARCHIVE.Finding, OSError, ValueError):
        raise CheckFailed("toolbox_scratch_unavailable") from None


@contextmanager
def owned_empty_child(parent, core, *, prefix="aitools-mcp-sdk-"):
    """Create one child and remove only that same empty ordinary directory."""
    with core.hold_dirs(parent):
        identity = core.directory_identity(parent)
        child = Path(tempfile.mkdtemp(prefix=prefix, dir=parent))
        try:
            core.identity_check(parent, identity)
            child_identity = core.directory_identity(child)
        except (core.Refused, core.ARCHIVE.Finding, OSError):
            # Creation occurred, but an ambiguous path is never cleaned up.
            raise CheckFailed("scratch_identity_unverified") from None
        try:
            yield child
        finally:
            try:
                core.identity_check(parent, identity)
                core.identity_check(child, child_identity)
                child.rmdir()  # No recursive deletion, even on an error.
            except (core.Refused, core.ARCHIVE.Finding, OSError):
                raise CheckFailed("scratch_cleanup_refused") from None


def failure_label(exc):
    if isinstance(exc, CheckFailed):
        return str(exc)
    if isinstance(exc, BaseExceptionGroup):
        labels = [failure_label(child) for child in exc.exceptions]
        return labels[0] if len(labels) == 1 else "multiple_failures"
    return type(exc).__name__


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["all", *PROFILES], default="toolbox")
    parser.add_argument("--scratch-parent", help="Existing dedicated local directory outside source and home; required for filetype/all.")
    args = parser.parse_args(argv)
    if not (sys.flags.isolated and sys.dont_write_bytecode):
        print(json.dumps({"status": "not-run", "reason": "requires_python_I_B"}))
        return 2
    try:
        version = importlib.metadata.version("mcp")
        import mcp  # noqa: F401  (fail early if the existing SDK is not importable)
    except (importlib.metadata.PackageNotFoundError, ImportError):
        print(json.dumps({"status": "not-run", "reason": "mcp_sdk_unavailable"}))
        return 2
    selected = list(PROFILES) if args.profile == "all" else [args.profile]
    if "filetype" in selected:
        if not args.scratch_parent:
            print(json.dumps({"status": "not-run", "reason": "scratch_parent_required"}))
            return 2
        try:
            parent = scratch_parent(args.scratch_parent)
        except (CheckFailed, OSError) as exc:
            print(json.dumps({"status": "not-run", "reason": failure_label(exc)}))
            return 2
    else:
        if args.scratch_parent:
            print(json.dumps({"status": "not-run", "reason": "unnecessary_scratch_parent"}))
            return 2
        parent = None
    if "toolbox" in selected:
        try:
            toolbox_parent(filetype_core())
        except (CheckFailed, OSError) as exc:
            print(json.dumps({"status": "not-run", "reason": failure_label(exc)}))
            return 2
    completed = []
    for profile in selected:
        try:
            core = filetype_core()
            # Revalidate the explicit root immediately before creation. The
            # capture file is in our outer directory, not the server scratch.
            admitted_parent = scratch_parent(str(parent)) if profile == "filetype" else toolbox_parent(core)
            with owned_empty_child(admitted_parent, core) as container:
                with owned_empty_child(container, core, prefix="server-") as scratch, \
                        tempfile.TemporaryFile(mode="w+", encoding="utf-8", dir=container) as err:
                    summary = asyncio.run(asyncio.wait_for(
                        run_profile(profile, scratch, err), timeout=30))
            completed.append(summary)
        except Exception as exc:
            # Some SDK context managers wrap a failed check in an exception
            # group. The class, not its potentially private message, is safe.
            reason = failure_label(exc)
            print(json.dumps({"status": "failed", "sdk": version, "profile": profile,
                              "reason": reason, "completed": completed}))
            return 1
    print(json.dumps({"status": "passed", "sdk": version, "profiles": completed}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
