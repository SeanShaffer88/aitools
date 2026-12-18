"""Verify the pinned English OcrBatch route using generated images only."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont


def run(command, expected=0):
    result = subprocess.run([str(x) for x in command], capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=45)
    if result.returncode != expected:
        raise RuntimeError(f"expected {expected}, got {result.returncode}: {result.stderr}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--pwsh", type=Path, required=True)
    parser.add_argument("--font", type=Path, required=True, help="Local TrueType font for the synthetic scan")
    args = parser.parse_args()
    command = [args.pwsh.resolve(strict=True), "-NoProfile", "-NonInteractive", "-File",
               args.launcher.resolve(strict=True), "ocrbatch"]
    with tempfile.TemporaryDirectory(prefix="Toolbox OCR fixture ") as tmp:
        root = Path(tmp)
        scans = root / "sample scans"
        scans.mkdir()
        image = Image.new("RGB", (1050, 220), "white")
        font = ImageFont.truetype(str(args.font.resolve(strict=True)), 58)
        ImageDraw.Draw(image).text((45, 60), "TOOLBOX OCR CHECK", fill="black", font=font)
        first = scans / "page one.png"
        second = scans / "page two.png"
        for path in (first, second):
            image.save(path, dpi=(300, 300))
        original = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in (first, second)}
        expected = "TOOLBOX OCR CHECK"
        result = run([*command, "--psm", "7", "run", first])
        assert result.stdout.strip() == expected
        target = root / "transcript.txt"
        run([*command, "--psm", "7", "run", first, "-o", target])
        assert target.read_text().strip() == expected
        assert "output already exists" in run([*command, "run", first, "-o", first], 1).stderr
        assert "output already exists" in run([*command, "run", first, "-o", target], 1).stderr
        assert target.read_text().strip() == expected
        out = root / "batch transcripts"
        run([*command, "--psm", "7", "batch", scans, "--out", out])
        assert {p.name for p in out.iterdir()} == {"page one.txt", "page two.txt"}
        assert all(p.read_text().strip() == expected for p in out.iterdir())
        image.save(scans / "page one.jpg", dpi=(300, 300))
        collision = root / "collision"
        result = run([*command, "batch", scans, "--out", collision], 1)
        assert "multiple images" in result.stderr and not collision.exists()
        assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in original} == original
    print("Real English OCR matched the fixture. Batch and source-preservation checks passed.")


if __name__ == "__main__":
    main()
