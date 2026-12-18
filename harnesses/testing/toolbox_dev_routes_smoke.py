"""Check the two development routes without a device install or real repository change."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def run(command):
    result = subprocess.run([str(x) for x in command], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=30)
    if result.returncode:
        raise RuntimeError(f"{command[0]} exited {result.returncode}: {result.stderr}")
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--pwsh", type=Path, required=True)
    parser.add_argument("--git", type=Path, required=True)
    args = parser.parse_args()
    base = [args.pwsh.resolve(strict=True), "-NoProfile", "-NonInteractive",
            "-File", args.launcher.resolve(strict=True)]
    with tempfile.TemporaryDirectory(prefix="Toolbox dev fixtures ") as name:
        root = Path(name)
        repo = root / "disposable repo"
        repo.mkdir()
        run([args.git.resolve(strict=True), "init", "-q", "-b", "main", repo])
        source = repo / "source.txt"
        source.write_bytes(b"fixture only\n")
        config = repo / ".git" / "config"
        before = config.read_bytes()
        assert not (repo / ".git" / "index").exists()
        status = run([*base, "gitbench", "--repo", repo, "status"])
        assert "source.txt" in status and "untracked" in status.lower()
        assert source.read_bytes() == b"fixture only\n" and config.read_bytes() == before
        assert not (repo / ".git" / "index").exists()
        print("GitBench: status reported the fixture without changing its index or files.")

        project = root / "test Android project"
        app = project / "app"
        apk = app / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
        apk.parent.mkdir(parents=True)
        apk.write_bytes(b"synthetic APK path fixture, not an Android package")
        (project / "settings.gradle.kts").write_text('include(":app")\n', encoding="utf-8")
        (app / "build.gradle.kts").write_text(
            'android { defaultConfig { applicationId = "com.example.toolboxfixture"\n'
            'versionCode = 7\nversionName = "0.7"\n} }\n', encoding="utf-8")
        wrapper = project / "gradlew.bat"
        wrapper.write_text(
            '@echo off\nif /i not "%~1"=="assembleDebug" exit /b 23\n'
            'echo SYNTHETIC_GRADLE_WRAPPER_ONLY\nexit /b 0\n', encoding="ascii")
        info = json.loads(run([*base, "droidforge", "info", "--project", project]))
        rendered = json.dumps(info)
        assert "com.example.toolboxfixture" in rendered
        assert "SYNTHETIC_GRADLE_WRAPPER_ONLY" not in rendered
        assert info.get("adb") is True
        output = run([*base, "droidforge", "build", "--project", project])
        assert "SYNTHETIC_GRADLE_WRAPPER_ONLY" in output and "app-debug.apk" in output
        assert apk.read_bytes() == b"synthetic APK path fixture, not an Android package"
        print("DroidForge: detected the approved ADB and passed assembleDebug to a stub Gradle wrapper.")
        print("No app installed, device test run, or real Gradle build performed.")


if __name__ == "__main__":
    main()
