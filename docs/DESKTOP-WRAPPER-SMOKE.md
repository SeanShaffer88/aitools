# Local desktop wrapper qualification

Run these checks against trusted source checkouts on a Windows 11 x64 workbench.
The harness uses Python 3.10+ and does not install a runtime. Commands run only
against the named Docker context, a loopback Ollama service, or the named
Android emulator. Do not use a production Docker context or your main AVD.

```powershell
python tools/testing/desktop-wrapper-smoke.py docker C:\src\DockLite --context desktop-linux
python tools/testing/desktop-wrapper-smoke.py model C:\src\ModelShed --installed-model qwen3:4b
```

Docker must be running with the `python:3.14-slim` image already cached.
The check builds a disposable image and runs a uniquely named container with
no published ports or mounts. It checks the marker in logs and removes its
container and image tag. It does not prune build cache or check other images.

Ollama must be running on 127.0.0.1:11434 with the specified local completion
model already installed. Do not uninstall or rename that model during the run.
The check lists models, reads model details and makes one synthetic request
with a 150-second client timeout. It does not request pulls/removals, check
reasoning formatting, benchmark inference or prove that the configured Ollama
server cannot send data over the network. A local test is not a security audit.

## Android

Copy `fixtures/testing/desktop-wrapper-smoke/android` to a fresh scratch folder.
In that copy, run `gradle --offline wrapper` using an already installed Gradle
8.11.1 distribution. The Android build needs a local JDK, SDK platform 34,
and Android Gradle Plugin 8.7.3. Point `ANDROID_HOME` to the installed SDK.
Start a disposable, booted AVD with no user accounts or data. Verify its
serial with `adb devices -l` and its name with `adb -s SERIAL emu avd name`.

```powershell
python tools/testing/desktop-wrapper-smoke.py android C:\src\DroidForge --serial emulator-5580 --disposable-avd WrapperSmoke --fixture-project C:\scratch\WrapperSmoke --adb C:\Android\Sdk\platform-tools\adb.exe
```

The check builds and installs the synthetic package, requires its startup
log marker, and uninstalls only that package. It does not delete or stop the
emulator. It does not cover phone behavior, release signing, connected test
suites, or touch. Shut down only your disposable emulator after the test.

A passed check establishes the named behavior for the selected runtime and
source revision, not package release parity or readiness on other hosts.
If you interrupted the harness, inspect the uniquely named test resources
before removing them. Do not apply a blanket cleanup.

