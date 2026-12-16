# Start a Toolbox work session

On a configured Windows computer, open Toolbox.cmd and select **Quick
check**, or run:

```powershell
$toolbox = 'E:\DevTools\Toolbox.ps1'
& $toolbox ready --text
& $toolbox headroom build
```

The quick check reads the catalog and compares files with their approved
SHA-256 hashes. It checks free space in the work area. It does not start
a build, a model, WSL, or Docker. The launcher can record the check in its
private audit log. Use the build resource check before you start a large
job. It measures resources now, not what will be free later.

The sandbox line checks for the image, its digest file, free space, and
the WSL program. This is an estimate, not a guest test. To read the entire
image and compare its bytes with the approved digest, use:

```powershell
& $toolbox ready --verify-image --require-sandbox --text
```

The full check takes longer. Neither check starts or imports WSL. If the
quick check finds a changed tool, review the change. Do not replace the
approved digest just to make the check pass.

## Rehearse without a release

Copy the files from the [daily sample](../fixtures/testing/toolbox-daily-rehearsal)
to a new scratch folder. Do not run the sample in the repository itself.
Confirm that the scratch folder has no dist folder. Review the commands
in gate.toml, then use GateRunner:

```powershell
$demo = 'E:\DevWork\ToolboxDailyDemo'
$gate = Join-Path $demo 'gate.toml'
& $toolbox gate $gate
# After review, copy the printed SHA-256 into this command:
& $toolbox gate $gate --approve-sha256 '<reviewed SHA-256>'
& $toolbox publish-check --root (Join-Path $demo 'dist') SHA256SUMS.txt
```

The preview does not build the package. The approved run builds and tests
a ZIP, checks its output and digest, and leaves the original sources
unchanged. GateRunner checks the ZIP and its digest. PublishPilot checks
the text digest file. It does not accept binary archives. Nothing is tagged,
sent, or published. This is a synthetic exercise, not release evidence for
a real project. Use that project's required tests when you work on it.

## Direct use outside the Windows launcher

Run toolbox-ready.py with paths to the trusted catalog, pin file, and work
folder. See --help for the optional image arguments. The digest must come
from a source you already reviewed. An existing digest file alone does
not prove the image bytes. The check cannot certify future disk space,
writability, a running guest, or the behavior of any registered tool.
