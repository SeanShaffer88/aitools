"""Build or check the disposable Toolbox daily-use sample."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "hello.py"
DIST = ROOT / "dist"
PACKAGE = DIST / "toolbox-sample.zip"
SUMS = DIST / "SHA256SUMS.txt"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    data = SOURCE.read_bytes()
    compile(data, "hello.py", "exec")
    DIST.mkdir()  # Refuse an existing output, including a link.
    with zipfile.ZipFile(PACKAGE, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(zipfile.ZipInfo("hello.py"), data)
    with SUMS.open("x", encoding="ascii", newline="\n") as stream:
        stream.write(f"{digest(PACKAGE)}  {PACKAGE.name}\n")


def check():
    with zipfile.ZipFile(PACKAGE, "r") as archive:
        if archive.namelist() != ["hello.py"] or archive.testzip() is not None:
            raise SystemExit("Package files are not valid")
        data = archive.read("hello.py")
    if data != SOURCE.read_bytes():
        raise SystemExit("Package bytes differ from source")
    ns = {}
    # Execute only the exact reviewed synthetic source, never a third-party ZIP.
    exec(compile(data, "hello.py", "exec"), ns)
    if ns["greeting"]("Toolbox") != "Hello, Toolbox!":
        raise SystemExit("Sample output is incorrect")
    sha = digest(PACKAGE)
    if SUMS.read_text(encoding="ascii") != f"{sha}  {PACKAGE.name}\n":
        raise SystemExit("Package digest does not match")
    print(json.dumps({"sample": "toolbox-daily", "package_sha256": sha, "status": "pass"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "check"))
    action = parser.parse_args().action
    (build if action == "build" else check)()
