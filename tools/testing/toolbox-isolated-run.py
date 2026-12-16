"""Check bounded literal changes in memory, without editing the project."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import stat
import sys

CAP = 65536
SAFE = re.compile(r"[A-Za-z0-9_. -]+")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def plain(path, directory=False):
    s = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    require(kind(s.st_mode) and not getattr(s, "st_file_attributes", 0) & 1024,
            "Expected a regular file or directory without links")
    if not directory:
        require(s.st_nlink == 1, "Hard-linked files are not accepted")

def read(path):
    plain(path)
    with path.open("rb") as f:
        b = f.read(CAP + 1)
    require(len(b) <= CAP and b"\x00" not in b, "File exceeds limits or is not text")
    return b.decode("utf-8")

def parts(name):
    require(isinstance(name, str) and 0 < len(name) <= 240, "Invalid path")
    p = name.split("/")
    for x in p:
        require(SAFE.fullmatch(x) and x not in {".", ".."} and not x.endswith((".", " "))
                and not re.fullmatch(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])", x.split(".")[0].lower())
                and x.lower() != ".git", "Invalid path component")
    return p

def path_at(root, name):
    p = parts(name)
    at = root
    for i, x in enumerate(p):
        at = at / x
        plain(at, i < len(p)-1)
    return at

def unique_json(pairs):
    result = {}
    for k,v in pairs:
        require(k not in result, "Duplicate JSON key")
        result[k] = v
    return result

def fields(obj, keys):
    require(type(obj) is dict and set(obj) == set(keys.split()), "Unexpected recipe fields")

def rows(items, cap, minimum=1):
    require(type(items) is list and minimum <= len(items) <= cap, "Recipe list exceeds limits")

def literal(s, empty=False):
    require(type(s) is str and len(s.encode("utf-8")) <= 8192 and "\x00" not in s
            and (empty or s), "Invalid literal text")

def validate(doc):
    fields(doc, "schema allow jobs")
    require(type(doc["schema"]) is int and doc["schema"] == 1, "Unsupported recipe schema")
    rows(doc["allow"], 32)
    rows(doc["jobs"], 8)
    aliases = set()
    allow = set()
    for f in doc["allow"]:
        parts(f)
        require(f.lower() not in aliases, "Conflicting allow-list paths")
        aliases.add(f.lower())
        allow.add(f)
    jobs = []
    ids = set()
    for j in doc["jobs"]:
        fields(j, "id replacements checks")
        name = j["id"]
        require(type(name) is str and re.fullmatch(r"[a-z][a-z0-9-]{0,31}", name)
                and name not in ids, "Invalid or repeated job name")
        ids.add(name)
        rows(j["replacements"], 16, 0)
        rows(j["checks"], 16)
        for r in j["replacements"]:
            fields(r, "file old new")
            literal(r["old"])
            literal(r["new"], True)
            require(r["old"] != r["new"], "Replacement must change text")
        for c in j["checks"]:
            fields(c, "file kind text")
            require(c["kind"] in ("once", "absent"), "Unsupported check")
            literal(c["text"])
        files = {v["file"] for v in j["replacements"] + j["checks"] if type(v["file"]) is str}
        require(all(type(v["file"]) is str for v in j["replacements"] + j["checks"])
                and files <= allow, "Path is not on the allow-list")
        writes = {v["file"] for v in j["replacements"]}
        jobs.append((j, files, writes))
    for i, (j, a, w) in enumerate(jobs):
        for k, b, x in jobs[i+1:]:
            require(not (w & b or x & a), f"Conflicting jobs: {j['id']} and {k['id']}")
    return jobs

def once(haystack, needle):
    i = haystack.find(needle)
    return i >= 0 and haystack.find(needle, i+1) < 0

def stage(job, snapshot):
    j, files, writes = job
    state = {f:snapshot[f] for f in files}
    for r in j["replacements"]:
        f = r["file"]
        old, new = r["old"], r["new"]
        if not once(state[f], old):
            return {"id":j["id"],"status":"anchor_not_unique"}, []
        state[f] = state[f].replace(old, new, 1)
        if len(state[f].encode("utf-8")) > CAP:
            return {"id":j["id"],"status":"limit_exceeded"}, []
    for i, c in enumerate(j["checks"], 1):
        text = state[c["file"]]
        ok = once(text, c["text"]) if c["kind"] == "once" else c["text"] not in text
        if not ok:
            return {"id":j["id"],"status":"check_failed","check":i}, []
    proposal = [{"file":f, "text":state[f]} for f in sorted(writes) if state[f] != snapshot[f]]
    return {"id":j["id"],"status":"passed"}, proposal

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("recipe", type=Path)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--dry-run", action="store_true", help="Validate the plan without reading project file contents")
    p.add_argument("--workers", type=int, default=1)
    a = p.parse_args(argv)
    try:
        require(1 <= a.workers <= 8, "Workers must be 1 to 8")
        jobs = validate(json.loads(read(a.recipe), object_pairs_hook=unique_json))
        root = a.root.absolute()
        require(".." not in root.parts, "Use a normalized root path")
        for entry in reversed([root, *root.parents]):
            plain(entry, True)
        inputs = sorted(set().union(*(j[1] for j in jobs)))
        paths = {f:path_at(root, f) for f in inputs}
        if a.dry_run:
            out = {"schema":1,"status":"planned","jobs":[{"id":j["id"],"files":sorted(files),
                   "writes":sorted(writes)} for j, files, writes in jobs]}
            rc = 0
        else:
            snapshot = {f:read(p) for f,p in paths.items()}
            with ThreadPoolExecutor(max_workers=a.workers) as pool:
                proposals = list(pool.map(lambda j: stage(j, snapshot), jobs))
            reports = [r for r, _ in proposals]
            good = all(r["status"] == "passed" for r in reports)
            out = {"schema":1,"status":"review_only" if good else "discarded","jobs":reports,
                   "proposals":[v for _, p in proposals for v in p] if good else []}
            rc = 0 if good else 1
        out["originals_modified"] = False
        print(json.dumps(out, sort_keys=True))
        return rc
    except (OSError, ValueError, TypeError, RecursionError) as e:
        print(json.dumps({"schema":1,"status":"refused","error":str(e),
                          "originals_modified":False}))
        return 2

if __name__ == "__main__":
    sys.exit(main())
