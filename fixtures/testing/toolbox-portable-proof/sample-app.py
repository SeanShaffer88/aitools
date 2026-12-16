"""Change only the explicitly marked, disposable PortableProof sample."""
import os
from pathlib import Path
import stat


def require(condition):
    if not condition:
        raise SystemExit("Use the disposable PortableProof fixture only")


root = Path(__file__).resolve().parents[1]
marker = root / "TOOLBOX-PORTABLEPROOF-FIXTURE"
data = root / "Data"
require(root.name == "sample-portable" and marker.resolve() == marker
        and stat.S_ISREG(marker.lstat().st_mode)
        and marker.read_text(encoding="ascii").strip() == "synthetic")
require(data.resolve() == data and data.is_dir())
for name in ("settings.txt", "old-cache.txt", "keep.txt"):
    target = data / name
    info = target.lstat()
    require(target.resolve() == target and stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
session = data / "session.txt"
require(not os.path.lexists(session))
with session.open("x", encoding="ascii") as out:
    out.write("created by the sample app\n")
(data / "settings.txt").write_text("mode=after\n", encoding="ascii")
(data / "old-cache.txt").unlink()
