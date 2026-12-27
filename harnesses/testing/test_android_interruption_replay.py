"""Exercise adapter failure handling and, with a supplied Godot 4, replay the real fixture."""
import argparse
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "fixtures/testing/android-interruption"
ADAPTER = ROOT / "tools/testing/android-interruption-replay.py"
scenario = json.loads((FIXTURE / "scenario.json").read_bytes())
request = {key: value for key, value in scenario.items() if key != "rules"}


def load_adapter():
    spec = importlib.util.spec_from_file_location("interruption_adapter", ADAPTER)
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    return adapter


def fake_engine_tests():
    """Portable fake subprocess: no Godot, shell, actual device or system input."""
    adapter = load_adapter()
    response = {"schemaVersion": 1, "states": [], "assertions": []}

    def invoke(stdout=b"", stderr=b"", returncode=0, writes=True):
        def fake_engine(args, **kwargs):
            assert args[1] == "--headless" and args[4:6] == ["--script", "res://replay.gd"]
            assert kwargs["timeout"] == 12
            assert json.loads(Path(args[-2]).read_bytes()) == request
            if writes:
                Path(args[-1]).write_text(json.dumps(response), encoding="utf-8")
            return subprocess.CompletedProcess(args, returncode, stdout, stderr)

        with (
            patch.object(adapter.sys, "argv", [str(ADAPTER), "--godot", sys.executable]),
            patch.object(adapter.sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(request).encode()))),
            patch.object(adapter.sys, "stdout", io.StringIO()) as output,
            patch.object(adapter.sys, "stderr", io.StringIO()) as errors,
            patch.object(adapter.subprocess, "run", side_effect=fake_engine) as call,
        ):
            status = adapter.main()
            call.assert_called_once()
            return status, output.getvalue(), errors.getvalue()

    # Valid schema-1 response exists even in each of these engine failure cases.
    for stream in ("stdout", "stderr"):
        for diagnostic in (
            b"ERROR: fixture diagnostic\r\n",
            b"SCRIPT ERROR: fixture diagnostic\n",
            b"\x1b[31mERROR:\x1b[0m colored diagnostic\n",
            b"\t\x1b[1;31mSCRIPT ERROR:\x1b[0m colored script diagnostic\r\n",
            b"progress\rERROR: carriage-return diagnostic\n",
        ):
            code, out, err = invoke(**{stream: diagnostic})
            assert code == 1 and not out and f"{stream} diagnostic:" in err, (stream, diagnostic, code, out, err)

    # Preserve the previous stderr SCRIPT ERROR substring failure behavior.
    code, out, err = invoke(stderr=b"prefix SCRIPT ERROR: fixture diagnostic")
    assert code == 1 and not out and "stderr diagnostic:" in err
    # Only actual diagnostic prefixes fail; ordinary messages and warnings do not.
    code, out, err = invoke(stdout=b"Fixture mentions ERROR: as a label\n", stderr=b"WARNING: ordinary fixture warning\n")
    assert code == 0 and json.loads(out) == response and not err
    for kwargs in ({"returncode": 9}, {"writes": False}):
        code, out, err = invoke(**kwargs)
        assert code == 1 and not out and "Godot adapter failed:" in err
    print("Fake-engine diagnostics: 14 cases passed (no Godot required).")


def run_engine_tests(engine):
    def run(project, *, check=True):
        return subprocess.run([sys.executable, str(ADAPTER), "--godot", str(engine),
                               "--project", str(project)], input=json.dumps(request),
                              capture_output=True, text=True, check=check, timeout=15)

    result = json.loads(run(FIXTURE).stdout)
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
            assert expected in {r["id"] for r in json.loads(run(project).stdout)["assertions"] if not r["passed"]}
    print("Positive replay and four injected regressions passed.")

    # Reproduce real exit-0 behavior: inject a diagnostic only after writing a
    # complete, otherwise valid response. Verify the underlying exit and file
    # independently, then require that the adapter refuses to forward it.
    for expression, stream in (
        ('push_error("Synthetic late diagnostic")', "stderr"),
        ('print("ERROR: Synthetic late diagnostic")', "stdout"),
    ):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "fixture"
            shutil.copytree(FIXTURE, project, ignore=shutil.ignore_patterns(".godot"))
            script = project / "replay.gd"
            original = script.read_text(encoding="utf-8")
            target = "\tout.close()\n\tquit()"
            assert target in original
            script.write_text(original.replace(target, f"\tout.close()\n\t{expression}\n\tquit()", 1), encoding="utf-8")
            source, output = Path(directory) / "request.json", Path(directory) / "response.json"
            source.write_text(json.dumps(request), encoding="utf-8")
            process = subprocess.run([str(engine), "--headless", "--path", str(project),
                                      "--script", "res://replay.gd", "--", str(source), str(output)],
                                     capture_output=True, text=True, timeout=12)
            assert process.returncode == 0 and json.loads(output.read_bytes()) == result
            assert "Synthetic late diagnostic" in getattr(process, stream)
            refusal = run(project, check=False)
            assert refusal.returncode == 1 and not refusal.stdout and f"{stream} diagnostic:" in refusal.stderr
    print("Real engine: two valid-response, exit-0 diagnostic injections refused.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", nargs="?", type=Path, help="trusted absolute Godot 4 executable")
    parser.add_argument("--diagnostics-only", action="store_true", help="run portable fake-engine tests only")
    args = parser.parse_args()
    if not args.engine and not args.diagnostics_only:
        parser.error("supply a Godot executable or --diagnostics-only")
    fake_engine_tests()
    if not args.diagnostics_only:
        run_engine_tests(args.engine.resolve(strict=True))


if __name__ == "__main__":
    main()
