# SPDX-License-Identifier: MIT
"""Deterministic Markdown/LaTeX source export. No PDF compiler, network, or evidence authentication."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata
from urllib.parse import urlsplit

MAX_JSON = 512 * 1024
MAX_SOURCES = 128
MAX_CLAIMS = 128
MAX_CITATIONS = 16
MAX_TEXT = 8192
MAX_OUTPUT = 4 * 1024 * 1024
DIGEST = re.compile(r"^[0-9a-f]{64}$")
IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
VISIBILITY = {"private", "public"}
EVIDENCE = {"synthetic", "verified", "not_verified"}


class Reject(ValueError):
    """An input or verification gate failed."""


def need(condition: bool, message: str) -> None:
    if not condition:
        raise Reject(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(value: object) -> str:
    need(isinstance(value, str) and DIGEST.fullmatch(value) is not None, "expected lowercase SHA-256")
    return value


def object_pairs(pairs):
    out = {}
    for key, value in pairs:
        need(key not in out, f"duplicate JSON field: {key}")
        out[key] = value
    return out


def load_json(raw: bytes):
    need(0 < len(raw) <= MAX_JSON, "JSON size limit")
    try:
        return json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=object_pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(Reject("nonfinite number")))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise Reject("invalid bounded UTF-8 JSON") from exc


def fields(value, keys):
    need(type(value) is dict and set(value) == set(keys), "unknown or missing JSON field")
    return value


def text(s, maximum=MAX_TEXT, *, nonempty=True):
    need(isinstance(s, str) and len(s) <= maximum and (not nonempty or bool(s.strip())),
         "invalid or oversized text field")
    # Reject controls, format/bidi controls, unpaired surrogates and line separators.
    need(all(not unicodedata.category(c).startswith("C") and
             unicodedata.category(c) not in {"Zl", "Zp"} for c in s),
         "control or formatting characters rejected")
    return s


def identifier(s):
    need(isinstance(s, str) and IDENT.fullmatch(s) is not None, "invalid ID")
    return s


def enum(s, allowed, label):
    need(isinstance(s, str) and s in allowed, f"unknown {label}")
    return s


def locator(value, visibility):
    fields(value, ("kind", "value"))
    kind = enum(value["kind"], {"https", "local_ref"}, "locator kind")
    v = text(value["value"], 2048)
    if kind == "local_ref":
        need(visibility == "private" and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.:-]{0,127}", v) is not None,
             "private local reference must be an opaque approved ID, not a path")
    else:
        try:
            url = urlsplit(v)
            hostname = url.hostname
            port = url.port
        except ValueError as exc:
            raise Reject("invalid HTTPS locator") from exc
        need(url.scheme == "https" and bool(hostname) and port in (None, 443)
             and url.username is None and url.password is None and not url.query
             and re.fullmatch(r"[A-Za-z0-9.-]+", hostname) is not None
             and re.fullmatch(r"[A-Za-z0-9:/._~%#@!$&'()*+,;=-]+", v) is not None,
             "HTTPS locator must not contain userinfo or query; path and fragment require review")
    return value


def validate(raw: bytes):
    report = fields(load_json(raw), ("schema_version", "title", "author", "date", "visibility",
                                    "reviewer", "review_state", "sources", "claims"))
    need(type(report["schema_version"]) is int and report["schema_version"] == 1, "unsupported schema version")
    for k, limit in (("title", 1024), ("author", 256), ("reviewer", 256), ("date", 32)):
        text(report[k], limit)
    need(report["review_state"] == "reviewed", "source report must be explicitly reviewed")
    scope = enum(report["visibility"], VISIBILITY, "visibility")
    sources, claims = report["sources"], report["claims"]
    need(type(sources) is list and 0 < len(sources) <= MAX_SOURCES, "source count limit")
    need(type(claims) is list and 0 < len(claims) <= MAX_CLAIMS, "claim count limit")
    source_map = {}
    for s in sources:
        fields(s, ("id", "title", "author", "date", "locator", "page", "footnote",
                   "visibility", "evidence_status", "evidence_sha256"))
        sid = identifier(s["id"])
        need(sid.casefold() not in source_map, "duplicate source ID")
        source_map[sid.casefold()] = s
        for k, limit in (("title", 2048), ("author", 512), ("date", 64), ("page", 512)):
            text(s[k], limit)
        text(s["footnote"], 2048, nonempty=False)
        sv = enum(s["visibility"], VISIBILITY, "source visibility")
        need(scope != "public" or sv == "public", "private source cannot appear in public report")
        locator(s["locator"], sv)
        enum(s["evidence_status"], EVIDENCE, "source evidence status")
        if s["evidence_sha256"] is not None:
            digest(s["evidence_sha256"])
        if s["evidence_status"] == "verified":
            need(s["evidence_sha256"] is not None, "verified source requires evidence digest")
    used, claim_ids = set(), set()
    for c in claims:
        fields(c, ("id", "heading", "text", "source_ids", "footnote", "visibility", "evidence_status"))
        cid = identifier(c["id"])
        need(cid.casefold() not in claim_ids, "duplicate claim ID")
        claim_ids.add(cid.casefold())
        text(c["heading"], 1024); text(c["text"]); text(c["footnote"], 2048, nonempty=False)
        cv = enum(c["visibility"], VISIBILITY, "claim visibility")
        need(scope != "public" or cv == "public", "private claim cannot appear in public report")
        cs = enum(c["evidence_status"], EVIDENCE, "claim evidence status")
        refs = c["source_ids"]
        need(type(refs) is list and 0 < len(refs) <= MAX_CITATIONS, "missing or too many citations")
        seen = set()
        for value in refs:
            sid = identifier(value)
            need(sid.casefold() not in seen, "duplicate claim citation")
            seen.add(sid.casefold())
            s = source_map.get(sid.casefold())
            need(s is not None and s["id"] == sid, "unknown or wrong-case citation ID")
            need(cv != "public" or s["visibility"] == "public", "public claim cites private source")
            if cs == "verified":
                need(s["evidence_status"] == "verified", "verified claim cites unverified/synthetic source")
            used.add(sid)
    need(used == {s["id"] for s in sources}, "unused source records must be removed or cited")
    return report


def md(s: str) -> str:
    # Encode boundary whitespace before Markdown parsing so indentation cannot
    # become a code block and trailing spaces cannot become a hard line break.
    # Numeric entities preserve the literal code points without active syntax.
    left = len(s) - len(s.lstrip())
    right = max(left, len(s.rstrip()))
    leading = "".join(f"&#{ord(c)};" for c in s[:left])
    trailing = "".join(f"&#{ord(c)};" for c in s[right:])
    body = html.escape(s[left:right], quote=False)
    body = re.sub(r"([\\`*_{}\[\]()#+\-.!|])", r"\\\1", body)
    # Math and strikethrough extensions may recognize these delimiters.
    # Emit entities after escaping so no raw delimiter or escaped entity hash
    # reaches the Markdown parser from user text.
    body = body.replace("$", "&#36;").replace("~", "&#126;")
    return leading + body + trailing

TEX_ESCAPE = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "#": r"\#",
              "$": r"\$", "%": r"\%", "&": r"\&", "_": r"\_",
              "^": r"\textasciicircum{}", "~": r"\textasciitilde{}",
              "<": r"\textless{}", ">": r"\textgreater{}", "|": r"\textbar{}"}


def tex(s: str) -> str:
    return "".join(TEX_ESCAPE.get(c, c) for c in s)


def tex_locator(s: str) -> str:
    # Explicit generated break opportunities; user text is only escaped content.
    return "".join(tex(c) + (r"\allowbreak{}" if c in "/._-" else "") for c in s)


def source_parts(s):
    return [s["title"], s["author"], s["date"], f"Page/section: {s['page']}",
            f"Recorded evidence status: {s['evidence_status']}", f"Visibility: {s['visibility']}",
            f"Evidence SHA-256: {s['evidence_sha256'] or 'not supplied'}",
            f"Note: {s['footnote']}" if s["footnote"] else ""]


def render(raw: bytes):
    r = validate(raw)
    ordered = sorted(r["sources"], key=lambda s: s["id"])
    keys = {s["id"]: f"ref{i:03d}" for i, s in enumerate(ordered, 1)}
    warning = ("Formatting only. Recorded evidence status and citations are supplied by the reviewed input; "
               "this export does not authenticate or reverify evidence.")
    markdown = [f"# {md(r['title'])}", "", f"{md(r['author'])} | {md(r['date'])}",
                f"Visibility: {r['visibility']}. Reviewer: {md(r['reviewer'])}.", "", warning, ""]
    latex = [r"\documentclass[11pt]{article}", r"\usepackage{fontspec}", r"\usepackage{geometry}",
             r"\geometry{margin=1in}", r"\emergencystretch=3em", r"\sloppy",
             r"\title{" + tex(r["title"]) + "}", r"\author{" + tex(r["author"]) + "}",
             r"\date{" + tex(r["date"]) + "}", r"\begin{document}", r"\maketitle",
             tex(f"Visibility: {r['visibility']}. Reviewer: {r['reviewer']}."),
             r"\par " + tex(warning), ""]
    shown = set()
    by_id = {s["id"]: s for s in ordered}
    for i, c in enumerate(r["claims"], 1):
        refs = [keys[sid] for sid in c["source_ids"]]
        markdown += [f"## {md(c['heading'])}", "",
                     f"{md(c['text'])} " + "".join(f"[^{key}]" for key in refs) +
                     (f"[^claim{i:03d}]" if c["footnote"] else ""), "",
                     f"Recorded status: {c['evidence_status']}.", ""]
        latex += [r"\section{" + tex(c["heading"]) + "}",
                  tex(c["text"]) + r"\cite{" + ",".join(refs) + "}" +
                  (r"\footnote{" + tex(c["footnote"]) + "}" if c["footnote"] else "")]
        for sid in c["source_ids"]:
            if sid not in shown:
                shown.add(sid)
                s = by_id[sid]
                latex[-1] += r"\footnote{" + tex(f"{s['title']}. Page/section: {s['page']}.") + "}"
        latex += [r"\par " + tex(f"Recorded status: {c['evidence_status']}."), ""]
    markdown += ["## Sources", ""]
    latex += [r"\begin{thebibliography}{999}"]
    for s in ordered:
        parts = [p for p in source_parts(s) if p]
        key = keys[s["id"]]
        desc_md = ". ".join(md(p) for p in parts) + ". Locator: " + md(s["locator"]["value"])
        markdown += [f"- **{key}**: {desc_md}", "", f"[^{key}]: {desc_md}", ""]
        latex += [r"\bibitem{" + key + "} " + ". ".join(tex(p) for p in parts) +
                  ". Locator: " + tex_locator(s["locator"]["value"]) + ".", ""]
    for i, c in enumerate(r["claims"], 1):
        if c["footnote"]:
            markdown.append(f"[^claim{i:03d}]: {md(c['footnote'])}")
    latex += [r"\end{thebibliography}", r"\end{document}", ""]
    outputs = {"report.md": ("\n".join(markdown) + "\n").encode("utf-8"),
               "report.tex": "\n".join(latex).encode("utf-8")}
    bindings = {
        "schema_version": 1, "input_sha256": sha(raw), "visibility": r["visibility"],
        "note": "Hash-bound formatting trace only; source evidence was not authenticated.",
        "sources": [
            {"source_id": s["id"], "citation_key": keys[s["id"]],
             "record_sha256": sha(json_bytes(s)), "evidence_sha256": s["evidence_sha256"],
             "visibility": s["visibility"], "evidence_status": s["evidence_status"]}
            for s in ordered
        ],
        "claims": [
            {"claim_id": c["id"], "record_sha256": sha(json_bytes(c)),
             "source_ids": c["source_ids"], "citation_keys": [keys[sid] for sid in c["source_ids"]],
             "visibility": c["visibility"], "evidence_status": c["evidence_status"]}
            for c in r["claims"]
        ],
    }
    outputs["bindings.json"] = json_bytes(bindings)
    need(all(len(v) <= MAX_OUTPUT for v in outputs.values()), "rendered source budget exceeded")
    return r, outputs


def local_syntax(p: Path):
    need(p.is_absolute() and ".." not in p.parts, "absolute clean local path required")
    need(os.name == "nt", "filesystem export currently qualified only for fixed local Windows volumes")
    if os.name == "nt":
        need(re.fullmatch(r"[A-Za-z]:", p.drive) is not None, "local drive syntax required")
        for component in p.parts[1:]:
            need(not any(ch in component for ch in ":<>|?*") and not component.endswith((".", " ")), "unsafe local path component")
            need(component.split(".")[0].upper() not in {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(10)),*(f"LPT{i}" for i in range(10))}, "device path refused")
        import ctypes
        need(ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(p.drive + "\\")) == 3,
             "fixed local volume required")

def no_link(p: Path, *, file=False):
    local_syntax(p)
    for a in reversed((p, *p.parents)):
        info = a.lstat()
        need(not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400,
             "link/reparse path refused")
        if a != p or not file:
            need(stat.S_ISDIR(info.st_mode), "ordinary directory required")
        else:
            need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "ordinary single-link file required")
    return p


def read_pinned(path: Path, expected: str, max_size: int, *, keep_bytes=False):
    digest(expected); no_link(path, file=True)
    h = hashlib.sha256()
    parts = []
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        need(before.st_size <= max_size, "pinned file too large")
        size = 0
        for block in iter(lambda: stream.read(256 * 1024), b""):
            size += len(block); need(size <= max_size, "pinned read exceeded budget")
            h.update(block)
            if keep_bytes:
                parts.append(block)
        after = os.fstat(stream.fileno())
    current = path.lstat()
    need((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) ==
         (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) ==
         (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns)
         and size == before.st_size and h.hexdigest() == expected, "pinned file changed or SHA-256 mismatch")
    no_link(path, file=True)
    return b"".join(parts) if keep_bytes else (size, h.hexdigest())


def create_output(out: Path):
    need(out.is_absolute() and ".." not in out.parts and bool(out.name), "fresh absolute output path required")
    local_syntax(out)
    no_link(out.parent)
    out.mkdir(exist_ok=False)
    no_link(out)


def write_new(out: Path, name: str, data: bytes):
    need(re.fullmatch(r"[A-Za-z0-9_.-]+", name) is not None and not name.startswith("."), "fixed output name required")
    no_link(out)
    need(name in {"report.md", "report.tex", "bindings.json", "receipt.json"}, "unknown source output name")
    p = out / name
    local_syntax(p)
    with p.open("xb") as stream:
        stream.write(data); stream.flush(); os.fsync(stream.fileno())
    size, observed = read_pinned(p, sha(data), max(len(data), 1))
    return {"path": name, "size_bytes": size, "sha256": observed}


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")



def export(input_path: Path, expected_sha: str, out: Path):
    """Validate and pin before creating a fresh ordinary local output directory."""
    raw = read_pinned(input_path, expected_sha, MAX_JSON, keep_bytes=True)
    report, outputs = render(raw)
    create_output(out)
    source_files = [write_new(out, name, data) for name, data in sorted(outputs.items())]
    receipt = {
        "schema_version": 1,
        "state": "SOURCE_READY",
        "input_sha256": sha(raw),
        "visibility": report["visibility"],
        "claims": len(report["claims"]),
        "sources": len(report["sources"]),
        "outputs": source_files,
        "pdf": {"state": "NOT_SUPPORTED", "reason": "source-only utility; no compiler or PDF output"},
        "limits": "Formatting only; no evidence authentication or rendered PDF proof.",
    }
    pin = write_new(out, "receipt.json", json_bytes(receipt))
    return receipt, pin


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        receipt, pin = export(args.input, args.sha256, args.out)
        print(json.dumps({"receipt_sha256": pin["sha256"], "state": receipt["state"]}))
        return 0
    except (Reject, OSError, ValueError) as exc:
        print(f"HOLD: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
