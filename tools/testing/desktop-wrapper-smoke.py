"""Verify a CLI wrapper against a local runtime with disposable inputs."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures/testing/desktop-wrapper-smoke"
PACKAGE = "org.example.qualification"


def run(args, *, cwd=None, env=None, timeout=60):
    p = subprocess.run(
        args, cwd=cwd, env=env, timeout=timeout, text=True, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
    )
    if p.returncode:
        raise RuntimeError(f"{Path(args[0]).name} returned {p.returncode}: {p.stderr[-700:]}")
    return p.stdout


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def wrapper(source, module, *args, **kwargs):
    return run([sys.executable, "-B", "-m", module, *args], cwd=source, **kwargs)


def docker(source, context):
    env = dict(os.environ, DOCKER_CONTEXT=context)
    env.pop("DOCKER_HOST", None)
    native = ["docker", "--context", context]
    endpoint = run([*native, "context", "inspect", context,
                    "--format", "{{.Endpoints.docker.Host}}"])
    check(endpoint.strip().startswith(("npipe://", "unix://")), "Local Docker socket required")
    run([*native, "image", "inspect", "python:3.14-slim"])
    name = "wrapper-smoke-" + uuid4().hex
    image = name + ":test"
    invoke = lambda *args: wrapper(source, "docklite", *args, env=env, timeout=150)
    with tempfile.TemporaryDirectory() as location:
        fixture = Path(location)
        shutil.copyfile(FIXTURE / "Dockerfile", fixture / "Dockerfile")
        try:
            check("daemon: running" in invoke("info"), "DockLite reports the daemon unavailable")
            invoke("build", str(fixture), "-t", image)
            check(name in invoke("images"), "Image missing from DockLite results")
            invoke("run", "--name", name, image)
            check(name in invoke("ps"), "Container missing from DockLite results")
            for _ in range(8):
                if "DOCKLITE_QUALIFIED" in invoke("logs", name, "--tail", "10"):
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("Container did not write the expected marker")
            invoke("stop", name)
            invoke("rm", name)
        finally:
            container = run([*native, "ps", "-a", "--filter", "name=^/" + name + "$",
                             "--format", "{{.Image}}"])
            if container.strip() == image:
                run([*native, "container", "rm", "-f", name])
            if image in run([*native, "image", "ls", "--filter", "reference=" + image,
                             "--format", "{{.Repository}}:{{.Tag}}"]):
                run([*native, "image", "rm", image])
    print("PASS: build, image list, detached run, container list, marker, stop, remove, cleanup")


def model(source, installed):
    env = dict(os.environ, OLLAMA_HOST="127.0.0.1:11434")
    with tempfile.TemporaryDirectory() as directory:
        env["MODELSHED_DIR"] = directory
        invoke = lambda *args: wrapper(source, "modelshed", *args, env=env, timeout=150)
        check("ollama:" in invoke("info"), "ModelShed did not locate Ollama")
        names = {line.split()[0] for line in invoke("list").splitlines() if line.split()}
        check(installed in names, "Model is not installed; no prompt sent")
        check(invoke("show", installed).strip(), "No model details")
        result = invoke("run", installed, "/no_think Return only the word PEBBLE.")
        lines = [line.strip() for line in result.splitlines() if line.strip()]
        check(lines and lines[-1] == "PEBBLE", "Final answer did not match the synthetic marker")
        print("PASS: info, local model list/show, final answer marker")


def android(source, serial, avd, project, adb):
    check(re.fullmatch(r"emulator-\d+", serial), "An explicit emulator serial is required")
    for file in ("settings.gradle", "app/build.gradle", "app/src/main/AndroidManifest.xml",
                 "app/src/main/java/org/example/qualification/MainActivity.java"):
        check((project / file).read_text(encoding="utf-8").splitlines()
              == (FIXTURE / "android" / file).read_text(encoding="utf-8").splitlines(),
              "Use a fresh copy of the supplied Android fixture")
    args = [adb, "-s", serial]
    check(run([*args, "emu", "avd", "name"]).splitlines()[:1] == [avd], "Wrong emulator")
    check(run([*args, "shell", "getprop", "sys.boot_completed"]).strip() == "1",
          "Disposable emulator is not booted")
    check("package:" not in run([*args, "shell", "pm", "list", "packages", PACKAGE]),
          "Fixture already exists on emulator; refusing changes")
    env = dict(os.environ, DROIDFORGE_ADB=adb)
    invoke = lambda command, *extra: wrapper(
        source, "droidforge", command, "--project", str(project), *extra, env=env, timeout=180)
    try:
        invoke("build")
        invoke("run", "--device", serial)
        check("DROIDFORGE_QUALIFIED" in invoke("logs", "--device", serial, "--package", PACKAGE),
              "App did not write its startup marker")
    finally:
        if "package:" in run([*args, "shell", "pm", "list", "packages", PACKAGE]):
            check("Success" in run([*args, "uninstall", PACKAGE]), "Fixture uninstall failed")
    print("PASS: real Gradle build, install, launch, app marker, uninstall")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="kind", required=True)
    for name in ("docker", "model", "android"):
        group = commands.add_parser(name)
        group.add_argument("checkout", type=Path)
        if name == "docker":
            group.add_argument("--context", required=True)
        elif name == "model":
            group.add_argument("--installed-model", required=True)
        else:
            group.add_argument("--serial", required=True)
            group.add_argument("--disposable-avd", required=True)
            group.add_argument("--fixture-project", required=True, type=Path)
            group.add_argument("--adb", required=True)
    options = parser.parse_args()
    source = options.checkout.resolve()
    try:
        if options.kind == "docker":
            docker(source, options.context)
        elif options.kind == "model":
            model(source, options.installed_model)
        else:
            android(source, options.serial, options.disposable_avd,
                    options.fixture_project.resolve(), options.adb)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


