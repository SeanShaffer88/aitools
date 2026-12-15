"""Run positive and fault-injected fixture cases with a supplied Godot 4 executable."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "fixtures/testing/android-interruption"
ADAPTER = ROOT / "tools/testing/android-interruption-replay.py"
scenario = json.loads((FIXTURE / "scenario.json").read_bytes())
request = {key: value for key, value in scenario.items() if key != "rules"}
engine = Path(sys.argv[1]).resolve(strict=True)

def run(project):
    response = subprocess.run([sys.executable, str(ADAPTER), "--godot", str(engine),
                               "--project", str(project)], input=json.dumps(request),
                              capture_output=True, text=True, check=True, timeout=15)
    return json.loads(response.stdout)

result = run(FIXTURE)
assert len(result["states"]) == 4
assert {r["id"] for r in result["assertions"] if r["passed"]} == set(scenario["rules"])
assert result["saveLoad"]["beforeHash"] == result["saveLoad"]["afterHash"]
for target, replacement, expected in (
    ("and owner_touch == event.index:", ":", "second-finger"),
    ('elif (not event.pressed or event.canceled)', 'elif (not event.pressed and not event.canceled)', 'canceled'),
    ("\t\t\towner_touch = -1\n\t\t\tvar file", "\t\t\tvar file", "background"),
    ("fixture.points = file.get_32()", "fixture.points = 0", "save-reopen"),
):
    with tempfile.TemporaryDirectory() as directory:
        project = Path(directory) / "fixture"
        shutil.copytree(FIXTURE, project, ignore=shutil.ignore_patterns(".godot"))
        script = project / "replay.gd"
        original = script.read_text(encoding="utf-8")
        assert target in original
        script.write_text(original.replace(target, replacement, 1), encoding="utf-8")
        assert expected in {r["id"] for r in run(project)["assertions"] if not r["passed"]}
print("Positive replay and four injected regressions passed.")
