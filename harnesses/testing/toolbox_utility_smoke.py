"""Check the four Windows Toolbox utility routes using disposable fixtures."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import wave
import xml.etree.ElementTree as ET

import soundfile
from PIL import Image


def run(command, expected=0):
    result = subprocess.run([str(x) for x in command], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=30)
    if result.returncode != expected:
        raise RuntimeError(f"{command[0]}: expected {expected}, got {result.returncode}: {result.stderr}")
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--launcher", type=Path, required=True, help="Absolute path to the staged or active Toolbox.ps1")
    ap.add_argument("--pwsh", type=Path, required=True, help="Absolute path to approved PowerShell 7")
    args = ap.parse_args()
    command = [args.pwsh.resolve(strict=True), "-NoProfile", "-NonInteractive",
               "-File", args.launcher.resolve(strict=True)]
    tool_dir = Path(sys.executable).parent
    with tempfile.TemporaryDirectory(prefix="toolbox utility smoke ") as folder:
        d = Path(folder)
        def compare(tool, args_before_output, name, inspect):
            a, b = d/("direct " + name), d/("toolbox " + name)
            run([tool_dir/(tool+".exe"), *args_before_output(a)])
            run([*command, tool, *args_before_output(b)])
            inspect(a, b)
            print(f"{tool}: direct and Toolbox outputs match")

        photo = d/"source photo.png"
        Image.new("RGB", (12, 8), "red").save(photo)
        image_before = photo.read_bytes()
        def check_image(a, b):
            assert a.read_bytes() == b.read_bytes()
            with Image.open(b) as image:
                assert image.size == (6, 4)
        compare("pixbatch", lambda out: ("resize", photo, out, "--width", "6"), "photo.png", check_image)
        assert photo.read_bytes() == image_before

        def check_svg(a, b):
            assert a.read_bytes() == b.read_bytes()
            el = ET.parse(b).getroot()
            assert (el.attrib["width"], el.attrib["height"]) == ("40", "25")
        compare("svgforge", lambda out: ("new", out, "--width", "40", "--height", "25"), "shape.svg", check_svg)

        audio = d/"quiet source.wav"
        with wave.open(str(audio), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(8000)
            stream.writeframes(b"\x00\x0a" * 800)
        audio_before = audio.read_bytes()
        def check_audio(a, b):
            assert a.read_bytes() == b.read_bytes()
            frames, rate = soundfile.read(b)
            assert rate == 8000 and frames.shape == (800,)
            assert abs(max(abs(frames)) - 10**(-3/20)) < 0.001
        compare("wavescrub", lambda out: ("normalize", audio, out, "--peak", "-3"), "normalized.wav", check_audio)
        assert audio.read_bytes() == audio_before

        template, data = d/"source template.md", d/"data source.json"
        template.write_text("# Hello {{name}}\n", encoding="utf-8")
        data.write_text(json.dumps({"name":"Toolbox"}), encoding="utf-8")
        report_inputs = [template.read_bytes(), data.read_bytes()]
        def check_report(a, b):
            assert a.read_text() == b.read_text() == "# Hello Toolbox\n"
        compare("reportforge", lambda out: ("build", template, data, out), "report.md", check_report)
        assert [template.read_bytes(), data.read_bytes()] == report_inputs

        png = d/"disabled.png"
        result = run([*command, "svgforge", "export", d/"toolbox shape.svg", png, "--format", "png"], expected=1)
        assert "cairo" in result.stderr.lower() and not png.exists()
        print("svgforge: optional rendering is off and creates no output")


if __name__ == "__main__":
    main()
