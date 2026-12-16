#!/usr/bin/env python3
"""Report the tools needed by a repository CI runner before it starts."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import re
import shutil
import subprocess
import sys
from typing import Callable


@dataclass(frozen=True)
class Requirement:
    label: str
    command: str
    version_args: tuple[str, ...]
    minimum: tuple[int, ...] | None
    minimum_label: str
    platforms: frozenset[str]
    optional: bool = False
    note: str = ""


REQUIREMENTS = (
    Requirement("Git", "git", ("--version",), (2, 0), ">= 2.0", frozenset({"linux", "windows"})),
    Requirement("Bash", "bash", ("--version",), (3, 2), ">= 3.2", frozenset({"linux"})),
    Requirement(
        "Cargo", "cargo", ("--version",), None,
        "installed (Rust edition 2021; no minimum pinned)", frozenset({"linux", "windows"}),
        note="Locked BLAKE3 parity check",
    ),
    Requirement(
        "Rust compiler", "rustc", ("--version",), None,
        "installed (Rust edition 2021; no minimum pinned)", frozenset({"linux", "windows"}),
        note="Cargo build for the BLAKE3 parity check",
    ),
    Requirement(
        "PowerShell", "pwsh", ("--version",), (7, 0), ">= 7.0", frozenset({"windows"}),
    ),
    Requirement(
        "g++ C++20 compiler", "g++", ("--version",), (10, 0), ">= 10 for native C++20 smoke test",
        frozenset({"linux"}), optional=True,
        note="Optional native C++20 smoke checks; static validators are the fallback",
    ),
)

VERSION_RE = re.compile(r"(?<!\d)(\d+)\.(\d+)(?:\.(\d+))?")


def parse_version(output: str) -> tuple[int, ...] | None:
    """Extract the first dotted numeric version from a version command."""
    match = VERSION_RE.search(output)
    if not match:
        return None
    return tuple(int(part) for part in match.groups() if part is not None)


def meets_minimum(actual: tuple[int, ...], minimum: tuple[int, ...]) -> bool:
    width = max(len(actual), len(minimum))
    return actual + (0,) * (width - len(actual)) >= minimum + (0,) * (width - len(minimum))


def inspect(platform: str, python_version: tuple[int, ...], finder: Callable = shutil.which,
            runner: Callable = subprocess.run) -> tuple[list[str], list[str]]:
    """Return required failures and optional warnings; injectable for offline tests."""
    failures: list[str] = []
    warnings: list[str] = []
    py_text = ".".join(map(str, python_version))
    if meets_minimum(python_version, (3, 12)):
        print(f"[OK] Python {py_text} (required >= 3.12)")
    else:
        message = f"Python {py_text} is below required >= 3.12"
        print(f"[MISSING/OLD] {message}")
        failures.append(message)

    for requirement in REQUIREMENTS:
        if platform not in requirement.platforms:
            continue
        executable = finder(requirement.command)
        if not executable:
            message = f"{requirement.label}: command '{requirement.command}' not found; required {requirement.minimum_label}"
            line = f"[{'WARN' if requirement.optional else 'MISSING'}] {message}"
            (warnings if requirement.optional else failures).append(message)
            print(line)
            if requirement.note:
                print(f"     Note: {requirement.note}")
            continue
        try:
            result = runner(
                [executable, *requirement.version_args], capture_output=True, text=True,
                check=False, timeout=8,
            )
            output = (result.stdout or "") + " " + (result.stderr or "")
            actual = parse_version(output)
            if result.returncode != 0 or actual is None:
                raise RuntimeError("version command did not return a readable version")
        except (OSError, subprocess.SubprocessError, RuntimeError) as error:
            message = f"{requirement.label}: could not read version ({error}); required {requirement.minimum_label}"
            (warnings if requirement.optional else failures).append(message)
            print(f"[{'WARN' if requirement.optional else 'MISSING/ERROR'}] {message}")
            continue

        version_text = ".".join(map(str, actual))
        version_ok = requirement.minimum is None or meets_minimum(actual, requirement.minimum)
        if version_ok:
            suffix = requirement.minimum_label if requirement.minimum is None else f"required {requirement.minimum_label}"
            print(f"[OK] {requirement.label} {version_text} ({suffix})")
        else:
            message = f"{requirement.label} {version_text} is below required {requirement.minimum_label}"
            (warnings if requirement.optional else failures).append(message)
            print(f"[{'WARN' if requirement.optional else 'MISSING/OLD'}] {message}")
        if requirement.note and not version_ok:
            print(f"     Note: {requirement.note}")

    return failures, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("linux", "windows"), required=True)
    args = parser.parse_args(argv)
    print(f"Prerequisite check for the {args.platform} repository runner")
    failures, warnings = inspect(args.platform, sys.version_info[:3])
    if failures:
        print(f"\nFAIL: {len(failures)} required prerequisite(s) missing or too old.", file=sys.stderr)
        print("Install the listed versions, then rerun this check.", file=sys.stderr)
        return 1
    if warnings:
        print(f"\nPASS with {len(warnings)} optional warning(s).")
    else:
        print("\nPASS: all required prerequisites are available.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
