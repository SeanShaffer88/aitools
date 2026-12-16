"""Run one read-only synthetic prompt through the installed terminal AI."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
MODEL = "qwen2.5-coder:7b"
SAFE_ENV = {"SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "SYSTEMDRIVE"}
EXPECTED = "test_toolbox_example"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--aider", type=Path, help="path to an installed aider executable")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be 1 through 65535")
    gate = Path(__file__).with_name("ollama_ready.py")
    guard = subprocess.run(
        [sys.executable, "-I", str(gate), "--port", str(args.port), "--model", MODEL],
        timeout=8, check=False,
    )
    if guard.returncode:
        return guard.returncode
    aider = args.aider.resolve() if args.aider else ROOT / ".aider-venv" / "Scripts" / "aider.exe"
    if not aider.is_file():
        print("Aider is not installed in this kit.", file=sys.stderr)
        return 1
    with TemporaryDirectory(prefix="toolbox-aider-smoke-") as scratch:
        folder = Path(scratch)
        sample = folder / "sample.py"
        sample.write_text("def test_toolbox_example():\n    assert 6 * 7 == 42\n", encoding="utf-8")
        before = hashlib.sha256(sample.read_bytes()).digest()
        config = folder / "config.yml"
        dotenv = folder / "empty.env"
        config.write_text("{}\n", encoding="ascii")
        dotenv.write_text("# no credentials\n", encoding="ascii")
        env = {k: v for k, v in os.environ.items() if k.upper() in SAFE_ENV}
        env.update({
            "HOME": scratch, "USERPROFILE": scratch, "APPDATA": scratch, "LOCALAPPDATA": scratch,
            "TEMP": scratch, "TMP": scratch, "HF_HUB_OFFLINE": "1",
            "HTTP_PROXY": "http://127.0.0.1:1", "HTTPS_PROXY": "http://127.0.0.1:1",
            "ALL_PROXY": "http://127.0.0.1:1", "NO_PROXY": "127.0.0.1,localhost",
            "OLLAMA_API_BASE": f"http://127.0.0.1:{args.port}",
            "LITELLM_LOCAL_MODEL_COST_MAP": "True", "TERM": "dumb",
            "PYTHONIOENCODING": "utf-8",
        })
        call = [
            str(aider), "--config", str(config), "--env-file", str(dotenv),
            "--model", f"ollama_chat/{MODEL}", "--no-git", "--chat-mode", "ask",
            "--no-check-update", "--no-show-release-notes", "--no-analytics",
            "--no-show-model-warnings", "--no-pretty", "--no-stream", "--map-tokens", "0",
            "--no-auto-lint", "--no-auto-test", "--no-suggest-shell-commands",
            "--read", str(sample), "--message",
            "Return only the exact name of the test function. No punctuation or markup.",
        ]
        try:
            run = subprocess.run(call, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                 capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=75, check=False)
        except subprocess.TimeoutExpired:
            print("The local Aider smoke test timed out.", file=sys.stderr)
            return 1
        if not sample.is_file() or hashlib.sha256(sample.read_bytes()).digest() != before:
            print("Aider changed the smoke-test file.", file=sys.stderr)
            return 1
        if run.returncode or EXPECTED not in run.stdout.splitlines():
            print("Aider did not return the expected answer from the local model.", file=sys.stderr)
            return 1
        print("Aider answered through local Ollama. The sample file did not change.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
