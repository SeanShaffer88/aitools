"""Recognize and group diagnostics from saved compiler and test output."""

import re


ESC = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\r\n\x07]*(?:\x07|\x1b\\))")
STAMP = re.compile(r"^(?:\[?(?:\d{4}-\d{2}-\d{2}[T ])?\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?\]?\s+)+")
RUNNER_PREFIX = re.compile(r"^\[[A-Za-z][A-Za-z0-9_. -]{0,55}\]\s+")
PLACE = r"(?P<file>.+?):(?P<line>[0-9]{1,8})(?::(?P<col>[0-9]{1,8}))?"
RUST = re.compile(r"^(?:error|warning)(?:\[(?P<code>[\w-]+)\])?:\s+(?P<message>.+)$")
ARROW = re.compile(r"^\s*-->\s+" + PLACE + r"\s*$")
GCC = re.compile(r"^\s*" + PLACE + r":\s*(?:fatal error|error|warning):\s*(?P<message>.+)$")
MS = re.compile(r"^\s*(?P<file>.+?)\((?P<line>[0-9]{1,8})(?:,(?P<col>[0-9]{1,8}))?(?:,[0-9]{1,8},[0-9]{1,8})?\)\s*:\s*(?:fatal error|error|warning)\s+(?P<code>[\w-]+)\s*:\s*(?P<message>.+)$", re.I)
MS_SUFFIX = re.compile(r"\s+\[[^\]\r\n]+\.(?:[a-z]*proj|sln)\]\s*$", re.I)
PY_FRAME = re.compile(r'^\s*File "(?P<file>[^"]+)", line (?P<line>[0-9]{1,8})(?:,.*)?$')
PY_ERROR = re.compile(r"^\s*(?P<code>(?:\w+\.)*\w*(?:Error|Exception|Warning)):\s*(?P<message>.+)$")
TEST = re.compile(r"^\s*(?P<code>FAILED|FAIL|ERROR)\s+(?P<message>\S.*?)\s*$")
BOILERPLATE = re.compile(r"^(?:aborting due to |could not compile |test failed, to rerun|build failed, waiting)", re.I)


def parse_diagnostics(text: str) -> list[dict]:
    """Return stable, first-seen groups; a later repeat can supply an anchor."""
    groups = {}
    pending = None
    frame = None

    def add(code, message, location=None):
        message = " ".join(message.split())
        if not message or BOILERPLATE.match(message):
            return None
        key = (code, message)
        row = groups.get(key)
        if row is None:
            row = groups[key] = dict(code=code, count=0, message=message,
                                     file=None, line=None, column=None)
        row["count"] += 1
        if location:
            locate(row, location)
        return row

    def locate(row, location):
        if row is None or row["file"] is not None:
            return
        fields = location.groupdict()
        path = fields["file"].strip()
        line = int(fields["line"])
        if path and line > 0:
            col = fields.get("col")
            row.update(file=path, line=line, column=int(col) or None if col else None)

    for raw in text.splitlines():
        # Bound regex work on generated or binary-like lines.
        if len(raw) > 4096:
            pending = frame = None
            continue
        line = RUNNER_PREFIX.sub("", STAMP.sub("", ESC.sub("", raw))).rstrip()
        if not line.strip():
            continue
        match = ARROW.match(line)
        if match:
            locate(pending, match)
            pending = None
            continue
        match = MS.match(line)
        if match:
            add(match["code"].upper(), MS_SUFFIX.sub("", match["message"]), match)
            pending = frame = None
            continue
        match = GCC.match(line)
        if match:
            add(None, match["message"], match)
            pending = frame = None
            continue
        match = RUST.match(line)
        if match:
            pending = add(match["code"], match["message"])
            frame = None
            continue
        match = PY_FRAME.match(line)
        if match:
            frame = match
            pending = None
            continue
        match = PY_ERROR.match(line)
        if match:
            add(match["code"], match["message"], frame)
            pending = frame = None
            continue
        match = TEST.match(line)
        if match:
            add(match["code"], match["message"])
            pending = frame = None
            continue
        stripped = line.strip()
        if not stripped.startswith(("|", "=")):
            pending = None
        if not line[:1].isspace():
            frame = None
    return list(groups.values())
