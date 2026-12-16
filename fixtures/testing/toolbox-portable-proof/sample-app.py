"""Change only the explicitly marked, disposable PortableProof sample."""
from pathlib import Path
import stat

root = Path(__file__).resolve().parents[1]
marker = root / "TOOLBOX-PORTABLEPROOF-FIXTURE"
data = root / "Data"
assert root.name == "sample-portable" and marker.read_text(encoding="ascii").strip() == "synthetic"
assert data.resolve() == data and data.is_dir()
for name in ("settings.txt", "old-cache.txt", "keep.txt"):
    target = data / name
    info = target.lstat()
    assert target.resolve() == target and stat.S_ISREG(info.st_mode) and info.st_nlink == 1
assert not (data / "session.txt").exists()
(data / "settings.txt").write_text("mode=after\n", encoding="ascii")
(data / "session.txt").write_text("created by the sample app\n", encoding="ascii")
(data / "old-cache.txt").unlink()
