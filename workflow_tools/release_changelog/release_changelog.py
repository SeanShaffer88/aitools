"""Validate and extract a project's dated release entry without modifying it."""
from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

SECTIONS = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")
VERSION = r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
HEADER = re.compile(rf"^## \[({VERSION})\] - (\d{{4}}-\d{{2}}-\d{{2}})$")



def template(version: str, date: dt.date, sections: tuple[str, ...] = SECTIONS) -> str:
    if not re.fullmatch(VERSION, version):
        raise ValueError("Use x.x.x.")
    validate_headings(sections)
    return f"## [{version}] - {date.isoformat()}\n\n" + "\n\n".join(
        f"### {section}\n-" for section in sections
    ) + "\n"


def validate_headings(headings) -> None:
    selected = tuple(headings)
    if not selected or selected != tuple(name for name in SECTIONS if name in selected):
        raise ValueError("Use one or more standard headings, once each, in their standard order.")


def parse_entry(source: str, version: str, *, expected_date: str = "") -> str:
    if not re.fullmatch(VERSION, version):
        raise ValueError("Use x.x.x.")
    lines = source.splitlines()
    starts = [(i, m) for i, line in enumerate(lines) if (m := HEADER.fullmatch(line)) and m[1] == version]
    spellings = [
        line for line in lines
        if re.match(rf"^##[ \t]+\[?v?{re.escape(version)}(?:\]|[ \t]|$)", line, re.I)
    ]
    if len(starts) != 1 or len(spellings) != 1:
        raise ValueError(f"Expected exactly one dated ## [{version}] entry.")
    begin, header = starts[0]
    parsed_date = dt.date.fromisoformat(header[2])
    if expected_date and parsed_date != dt.date.fromisoformat(expected_date):
        raise ValueError(f"Release date differs: {parsed_date.isoformat()}.")
    end = next(
        (i for i in range(begin + 1, len(lines)) if lines[i].startswith("## ")),
        len(lines),
    )
    selected = lines[begin:end]
    headings = [line[4:] for line in selected if line.startswith("### ")]
    validate_headings(headings)
    blocks: list[str] = []
    category = ""
    section: list[str] = []
    has_item = False

    for line in selected[1:] + ["### "]:
        if line.startswith("### "):
            if has_item:
                blocks.append("\n".join(section).rstrip())
            category = line[4:]
            section, has_item = [line], False
        elif not line.strip():
            if has_item:
                section.append("")
        elif line.strip() == "-" and category:
            continue
        elif category and line.startswith("- ") and line[2:].strip():
            section.append(line)
            has_item = True
        elif has_item and line.startswith(("  ", "\t")):
            section.append(line)
        elif not category:
            raise ValueError("Put release notes under a standard heading.")
        else:
            raise ValueError(f"{category}: use a hyphen bullet or indent its continuation.")

    if not blocks:
        raise ValueError("A release must have at least one non-placeholder bullet.")
    return "\n\n".join([selected[0], *blocks]) + "\n"



def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("version", help="Numeric release version, without v")
    p.add_argument("--file", type=Path, default=Path("CHANGELOG.md"))
    p.add_argument("--date", default="", help="Optional approved release date")
    p.add_argument("--extract", type=Path, help="Write the selected entry to this new file")
    p.add_argument("--template", action="store_true", help="Print a blank entry, not a release")
    p.add_argument("--sections", nargs="+", choices=SECTIONS, help="Headings to include in a template")
    args = p.parse_args()
    try:
        if args.template:
            date = dt.date.fromisoformat(args.date) if args.date else dt.datetime.now(dt.timezone.utc).date()
            print(template(args.version, date, tuple(args.sections or SECTIONS)), end="")
            return 0
        result = parse_entry(args.file.read_text(encoding="utf-8-sig"), args.version, expected_date=args.date)
        if args.extract:
            with args.extract.open("x", encoding="utf-8", newline="\n") as file:
                file.write(result)
        print(f"Changelog {args.version}: standard headings and at least one release note.")
        return 0
    except (ValueError, OSError) as exc:
        p.exit(1, f"Changelog: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
