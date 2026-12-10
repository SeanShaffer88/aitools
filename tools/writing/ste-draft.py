#!/usr/bin/env python3
"""Preview project-approved prose substitutions. This is not a standards checker."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys

MAX_SOURCE_BYTES = 1024 * 1024
MAX_RULE_BYTES = 64 * 1024
MAX_RULES = 256
MAX_PHRASE = 120
MAX_CHANGES = 4096
BOM = b"\xef\xbb\xbf"

PHRASE = re.compile(r"[^\W_]+(?:[ '’-][^\W_]+)*", re.UNICODE)
CONTAINER = re.compile(r"^(?:[ \t]*(?:>[ \t]?|(?:[-+*]|[0-9]{1,9}[.)])[ \t]+))+")
QUOTE_PREFIX = re.compile(r"^(?:[ \t]*>[ \t]?)+")
FENCE = re.compile(r"^(?P<indent>[ \t]*)(?P<marker>\x60{3,}|~{3,})(?P<rest>.*?)[\r\n]*$")
HTML_TAG = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9-]*)(?:\s+[^<>]*?)?\s*(/?)>")
VOID_TAGS = set("area base br col embed hr img input link meta param source track wbr".split())
BACKTICKS = re.compile(r"\x60+")
WINDOWS_DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9\u00b9\u00b2\u00b3])", re.IGNORECASE)
VERBATIM = re.compile(
    r"(?i)(?:https?://|ftp://|mailto:|www\.|[a-z]:[\\/]|\\\\"
    r"|(?:^|\s)--?[a-z][\w-]*\b|[\w.-]+[\\/][\w.-]+"
    r"|(?:^|\s)/[\w.-]+|\b[\w.-]+\.(?:exe|dll|json|txt|md|yaml|yml|toml|csv|ps1|sh|py)\b"
    r'|["“”]|(?:^|\s)‘[^’]+’|(?:^|\s)'+r"'[^']+'(?:$|[\s,.;:])"+r")"
)


class DraftError(Exception):
    """An expected input, resource-limit, or output error."""


@dataclass
class Protection:
    """Conservative lexical guards, not a Markdown renderer."""

    front_matter: str = ""
    fence: str = ""
    fence_quotes: int = 0
    fence_indent: int = 0
    ticks: int = 0
    brackets: int = 0
    link_parens: int = 0
    comment: bool = False
    html_tag: str = ""
    html_depth: int = 0

    def skip(self, line: str, number: int) -> bool:
        bare = line.rstrip("\r\n")
        trimmed = bare.strip()
        delimiter = bare.rstrip(" \t")
        if number == 1 and delimiter in ("---", "+++"):
            self.front_matter = delimiter
            return True
        if self.front_matter:
            if delimiter == self.front_matter or (self.front_matter == "---" and delimiter == "..."):
                self.front_matter = ""
            return True

        quotes = QUOTE_PREFIX.match(bare)
        quote_prefix = quotes[0] if quotes else ""
        quote_count = quote_prefix.count(">")
        if self.fence:
            # A list bullet or too-deep indent inside code is not a closing fence.
            marker = FENCE.fullmatch(bare[len(quote_prefix):])
            if (
                marker
                and quote_count == self.fence_quotes
                and len(marker["indent"].expandtabs(4)) <= self.fence_indent + 3
                and marker["marker"][0] == self.fence[0]
                and len(marker["marker"]) >= len(self.fence)
                and not marker["rest"].strip()
            ):
                self.fence = ""
            return True
        container = CONTAINER.match(bare)
        prefix = container[0] if container else ""
        marker = FENCE.fullmatch(bare[len(prefix):])
        if (
            marker
            and not (self.ticks or self.comment or self.html_tag or self.brackets or self.link_parens)
            and (marker["marker"][0] != "\x60" or "\x60" not in marker["rest"])
        ):
            self.fence = marker["marker"]
            self.fence_quotes = quote_count
            self.fence_indent = max(0, len(prefix.expandtabs(4)) - len(quote_prefix.expandtabs(4)))
            return True

        if self.comment or "<!--" in bare:
            pos = 0
            while True:
                token = "-->" if self.comment else "<!--"
                at = bare.find(token, pos)
                if at < 0:
                    break
                self.comment = not self.comment
                pos = at + len(token)
            return True

        html = HTML_TAG.search(bare)
        if self.html_tag or html:
            for match in HTML_TAG.finditer(bare):
                end, tag, slash = match.groups()
                tag = tag.lower()
                if self.html_tag:
                    if tag == self.html_tag and not slash:
                        self.html_depth += -1 if end else 1
                        if not self.html_depth:
                            self.html_tag = ""
                elif not end and not slash and tag not in VOID_TAGS:
                    self.html_tag, self.html_depth = tag, 1
            return True

        if self.ticks or "\x60" in bare:
            for run in BACKTICKS.finditer(bare):
                length = len(run[0])
                if self.ticks:
                    if length == self.ticks:
                        self.ticks = 0
                else:
                    before = bare[:run.start()]
                    if (len(before) - len(before.rstrip("\\"))) % 2 == 0:
                        self.ticks = length
            return True

        if self.brackets or self.link_parens or "[" in bare or "]" in bare:
            before = ""
            escaped = False
            for ch in bare:
                if not escaped:
                    if ch == "[" and not self.link_parens:
                        self.brackets += 1
                    elif ch == "]" and self.brackets:
                        self.brackets -= 1
                    elif ch == "(" and (self.link_parens or before == "]"):
                        self.link_parens += 1
                    elif ch == ")" and self.link_parens:
                        self.link_parens -= 1
                escaped = ch == "\\" and not escaped
                before = ch
            return True

        return bool(
            bare.startswith(("    ", "\t"))
            or trimmed.startswith(("#", ">", "|", "<"))
            or "<" in bare or ">" in bare
            or VERBATIM.search(bare)
        )


def read_utf8(path: Path, limit: int, label: str) -> tuple[str, bool]:
    try:
        if not path.is_file():
            raise DraftError(f"{label} must be a readable regular file.")
        with path.open("rb") as f:
            raw = f.read(limit + 1)
    except OSError as ex:
        raise DraftError(f"Could not read {label}. Check the path and permissions.") from ex
    if len(raw) > limit:
        raise DraftError(f"{label} is larger than {limit} bytes.")
    try:
        result = raw.decode("utf-8-sig")
    except UnicodeError as ex:
        raise DraftError(f"{label} must be UTF-8 (a BOM is accepted).") from ex
    if "\x00" in result:
        raise DraftError(f"{label} contains NUL bytes. It is not plain prose.")
    return result, raw.startswith(BOM)


def load_rules(path: Path) -> dict[str, str]:
    content, _ = read_utf8(path, MAX_RULE_BYTES, "Rules file")
    try:
        loaded = json.loads(content)
    except json.JSONDecodeError as ex:
        raise DraftError(f"Rules file is not valid JSON (line {ex.lineno}).") from ex
    except RecursionError as ex:
        raise DraftError("Rules contain too many nested JSON values. Use a flat list of phrases.") from ex
    if not isinstance(loaded, list) or not 1 <= len(loaded) <= MAX_RULES:
        raise DraftError(f"Rules must be a JSON array of 1 to {MAX_RULES} substitutions.")
    rules: dict[str, str] = {}
    for i, entry in enumerate(loaded, start=1):
        if not isinstance(entry, dict) or set(entry) != {"original", "replacement"}:
            raise DraftError(f"Rule {i} must have original and replacement fields.")
        original, replacement = entry["original"], entry["replacement"]
        if any(
            not isinstance(text, str) or len(text) > MAX_PHRASE or not PHRASE.fullmatch(text)
            for text in (original, replacement)
        ):
            raise DraftError(f"Rule {i} must contain plain phrases of 1 to {MAX_PHRASE} characters.")
        if original in rules or original == replacement:
            raise DraftError(f"Rule {i} has a repeated original or makes no change.")
        rules[original] = replacement
    return rules


def draft(content: str, rules: dict[str, str]) -> tuple[str, list[dict[str, str | int]], int]:
    variants = "|".join(re.escape(phrase) for phrase in sorted(rules, key=lambda p: (-len(p), p)))
    pattern = re.compile(r"(?<![\w'’/-])(?:" + variants + r")(?![\w'’/-])")
    result: list[str] = []
    changes: list[dict[str, str | int]] = []
    protected_count = 0
    guard = Protection()
    for number, line in enumerate(content.splitlines(keepends=True), start=1):
        if guard.skip(line, number):
            protected_count += 1
            result.append(line)
            continue

        def replace(match: re.Match[str]) -> str:
            phrase = match[0]
            new = rules[phrase]
            if len(changes) == MAX_CHANGES:
                raise DraftError("Too many substitutions. Use a smaller source or fewer rules.")
            changes.append(
                {"line": number, "column": match.start() + 1, "original": phrase, "replacement": new}
            )
            return new

        result.append(pattern.sub(replace, line))
    return "".join(result), changes, protected_count


def emit(report: dict[str, object]) -> None:
    sys.stdout.write(json.dumps(report, ensure_ascii=True, indent=2) + "\n")


def validate_candidate(path: Path, source: Path) -> None:
    if sys.platform == "win32" and path.drive.startswith("\\\\"):
        raise DraftError("Choose a local candidate path, not a Windows network or device namespace.")
    if path.suffix.lower() != source.suffix.lower():
        raise DraftError("The candidate must have the same file extension as the source.")
    if sys.platform != "win32":
        return
    for part in path.parts[bool(path.anchor):]:
        if ":" in part:
            raise DraftError("Choose an ordinary candidate file path, not a Windows alternate data stream.")
        if WINDOWS_DEVICE.fullmatch(part.split(".", 1)[0].rstrip(" ")):
            raise DraftError("Choose an ordinary candidate file name, not a reserved Windows device name.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Preview approved local phrase replacements. Not an ASD-STE100 compliance check.",
        allow_abbrev=False,
    )
    parser.add_argument("source", type=Path, help="One explicitly selected UTF-8 .md or .txt file")
    parser.add_argument("--rules", required=True, type=Path, help="JSON array of original/replacement phrases")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Preview only (default)")
    mode.add_argument("--candidate", type=Path, help="Write a review copy to a new file; never overwrite")
    args = parser.parse_args()
    try:
        if args.source.suffix.lower() not in {".md", ".txt"}:
            raise DraftError("Select a .md or .txt source file.")
        if args.candidate is not None:
            validate_candidate(args.candidate, args.source)
        source, bom = read_utf8(args.source, MAX_SOURCE_BYTES, "Source")
        candidate, changes, protected_count = draft(source, load_rules(args.rules))
        if args.candidate is not None:
            data = (BOM if bom else b"") + candidate.encode("utf-8")
            try:
                with args.candidate.open("xb") as f:
                    f.write(data)
            except FileExistsError as ex:
                raise DraftError("Candidate already exists. Choose a new path; nothing was overwritten.") from ex
            except OSError as ex:
                raise DraftError(
                    "Could not write the candidate. Check its parent folder and permissions; "
                    "the source is unchanged. An incomplete candidate may need removal."
                ) from ex
        emit(
            {
                "status": "candidate_written" if args.candidate is not None else "preview",
                "source": str(args.source),
                "candidate": str(args.candidate) if args.candidate is not None else None,
                "changes": changes,
                "protected_lines": protected_count,
                "standard_checked": False,
            }
        )
        return 0
    except DraftError as ex:
        emit({"status": "error", "message": str(ex), "standard_checked": False})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
