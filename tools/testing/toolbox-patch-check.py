"""Check a restricted unified text patch. Never apply it."""
import argparse
import json
from pathlib import Path
import re
import stat
import sys

CAP = 131072
NAME = re.compile(r"[A-Za-z0-9_. -]+")
HEADER = re.compile(r"@@ -(\d{1,7})(?:,(\d{1,7}))? \+(\d{1,7})(?:,(\d{1,7}))? @@(?: .*)?")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def regular(p, directory=False):
    s = p.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    require(kind(s.st_mode) and not getattr(s, "st_file_attributes", 0) & 1024,
            "Links and special files are not supported")
    require(directory or s.st_nlink == 1, "Hard links are not supported")

def read(p, raw=False):
    regular(p)
    with p.open("rb") as file:
        blob = file.read(CAP + 1)
    require(len(blob) <= CAP and b"\x00" not in blob, "Input exceeds text limits")
    text = blob.decode("utf-8")
    require(not text.startswith("\ufeff") and "\r" not in text.replace("\r\n", ""),
            "Input must use UTF-8 without BOM and LF or CRLF")
    lines = text.replace("\r\n", "\n").split("\n")
    return (lines, blob) if raw else lines

def safe(name):
    chunks = name.split("/")
    require(0 < len(name) <= 240 and all(NAME.fullmatch(x) and not x.endswith((" ", "."))
            and x.lower() not in (".git", "..", ".")
            and not re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])", x.split(".")[0].rstrip(" "))
            for x in chunks), "Invalid allowed file path")
    return chunks

def parse(lines):
    require(lines[-1] == "", "Patch must end with a line break")
    lines = lines[:-1]
    out, i, seen = [], 0, set()
    while i < len(lines):
        git_header = None
        if lines[i].startswith("diff --git "):
            git_header = lines[i]
            i += 1
            if i < len(lines) and re.fullmatch(r"index [0-9a-f]{4,64}\.\.[0-9a-f]{4,64} 100(?:644|755)", lines[i]):
                i += 1
        require(i + 1 < len(lines) and lines[i].startswith("--- a/")
                and lines[i+1].startswith("+++ b/"), "Expected existing-file text patch headers")
        # A trailing empty timestamp separator is used by the local draft tool.
        path = lines[i][6:].removesuffix("\t")
        require(lines[i+1][6:].removesuffix("\t") == path,
                "Rename or different files not supported")
        safe(path)
        require(git_header is None or git_header == f"diff --git a/{path} b/{path}",
                "Git patch headers do not match the target")
        require(path.lower() not in seen and len(seen) < 16, "Repeated target or too many files")
        seen.add(path.lower())
        i += 2
        hunks, old_end, new_end, delta = [], 0, 0, 0
        marked_eof = False
        while i < len(lines) and lines[i].startswith("@@"):
            require(not marked_eof, "A final-line marker must be in the last hunk")
            m = HEADER.fullmatch(lines[i])
            require(m and len(hunks) < 64, "Invalid hunk header or too many hunks")
            a, b, c, d = [int(v) if v is not None else 1 for v in m.groups()]
            require(b and a > 0 and (not d or c > 0), "Insertion-only hunks are not supported")
            start = a-1
            new_start = c-1 if d else c
            require(start >= old_end and new_start >= new_end and new_start == start+delta,
                    "Overlapping or inconsistent hunk ranges")
            old_end, new_end, delta = start+b, new_start+d, delta+d-b
            old, new = [], []
            changed = False
            old_no_eol = new_no_eol = False
            prior = None
            eof_marker = r"\ No newline at end of file"
            i += 1
            while len(old) < b or len(new) < d or (i < len(lines) and lines[i] == eof_marker):
                if i < len(lines) and lines[i] == eof_marker:
                    require(prior is not None, "A final-line marker needs a preceding line")
                    if prior != "+":
                        require(not old_no_eol, "Repeated final-line marker")
                        old_no_eol = True
                    if prior != "-":
                        require(not new_no_eol, "Repeated final-line marker")
                        new_no_eol = True
                    prior = None
                    i += 1
                    continue
                require(i < len(lines) and lines[i][:1] in (" ", "-", "+"), "Invalid hunk body")
                mark, value = lines[i][0], lines[i][1:]
                prior = mark
                changed |= mark != " "
                if mark != "+":
                    require(not old_no_eol, "Old text continues after its final line")
                    old.append(value)
                if mark != "-":
                    require(not new_no_eol, "New text continues after its final line")
                    new.append(value)
                require(len(old) <= b and len(new) <= d, "Hunk counts do not match")
                i += 1
            require(changed and (old != new or old_no_eol != new_no_eol), "Hunk has no effective change")
            marked_eof = old_no_eol or new_no_eol
            hunks.append((start, old, new, old_no_eol, new_no_eol))
        require(hunks, "No hunks found")
        out.append((path, hunks))
    require(out, "No patch found")
    return out

def check(root, patch, allow, offset, candidate=None):
    require(0 <= offset <= 20, "Maximum offset must be 0 to 20")
    for path in allow:
        safe(path)
    require(len(allow) <= 16 and len(allow) == len({x.lower() for x in allow}),
            "Repeated allowed path or too many paths")
    root = root.absolute()
    require(".." not in root.parts, "Use a normalized root path")
    for p in reversed([root, *root.parents]):
        regular(p, True)
    patch_lines, patch_bytes = read(patch, raw=True)
    targets = parse(patch_lines)
    if candidate is not None:
        require(len(targets) == 1, "Candidate needs one exact target")
    require(all(path in allow for path, _ in targets), "Patch target is not allowed")
    result = []
    for name, hunks in targets:
        p = root
        for k, part in enumerate(safe(name)):
            p = p / part
            regular(p, k < len(name.split("/"))-1)
        lines, original = read(p, raw=True)
        output_lines = [] if candidate is not None else None
        output_eol = None
        target_eol = lines[-1] == ""
        if target_eol:
            lines = lines[:-1]
        end, matches, delta = 0, [], 0
        for start, old, new, old_no_eol, new_no_eol in hunks:
            low, high = max(0,start-offset), min(len(lines)-len(old), start+offset)
            def exact(i):
                at_end = i + len(old) == len(lines)
                return ((not new_no_eol or at_end) and old_no_eol == (at_end and not target_eol)
                        and lines[i:i+len(old)] == old)
            found = [i for i in range(low, high+1) if exact(i)]
            require(len(found) == 1, "Hunk has no match or more than one match")
            index = found[0]
            require(index >= end, "Matched hunks overlap or are out of order")
            require(candidate is None or index == start, "Candidate hunk must match its exact line")
            if output_lines is not None:
                output_lines.extend(lines[end:index])
                output_lines.extend(new)
                if index + len(old) == len(lines):
                    output_eol = not new_no_eol
            end = index+len(old)
            matches.append({"old_line":start+1,"match_line":index+1,
                            "offset":index-start,"result_line":index+delta+1,
                            "old_count":len(old),"new_count":len(new),
                            "old_no_final_newline":old_no_eol,"new_no_final_newline":new_no_eol})
            delta += len(new)-len(old)
        if output_lines is not None:
            require(b"\n" not in original.replace(b"\r\n", b"") or b"\r\n" not in original,
                    "Candidate input must use a single line ending style")
            output_lines.extend(lines[end:])
            newline = "\r\n" if b"\r\n" in original else "\n"
            proposed = (newline.join(output_lines) +
                        (newline if output_lines and (target_eol if output_eol is None else output_eol)
                         else "")).encode("utf-8")
            require(len(proposed) <= CAP, "Candidate exceeds text limits")
            candidate.update(original=original, patch=patch_bytes, proposed=proposed)
        result.append({"file":name,"hunks":matches})
    return result

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("patch", type=Path)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--allow", action="append", required=True)
    p.add_argument("--max-offset", type=int, default=0)
    a = p.parse_args(argv)
    out = {"schema":1, "originals_modified":False}
    try:
        out.update(status="review_only", targets=check(a.root, a.patch, a.allow, a.max_offset))
    except OSError:
        out.update(status="refused", error="Cannot read an approved input or target")
    except ValueError as e:
        out.update(status="refused", error=str(e))
    print(json.dumps(out, sort_keys=True))
    return 0 if out["status"] == "review_only" else 1

if __name__ == "__main__":
    sys.exit(main())
