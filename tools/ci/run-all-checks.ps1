[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }

Write-Host '=== [1/5] PowerShell AST syntax check ==='
$psFiles = Get-ChildItem -Path (Join-Path $root 'tools'), (Join-Path $root 'templates') -Recurse -Filter '*.ps1'
foreach ($f in $psFiles) {
    $tokens = $null; $errors = $null
    [System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$tokens, [ref]$errors) | Out-Null
    if ($errors.Count -gt 0) {
        throw "PowerShell syntax error in $($f.FullName): $($errors[0].Message)"
    }
}
Write-Host "OK   $($psFiles.Count) PowerShell scripts parsed cleanly"

Write-Host '=== [2/5] WoW smoke tests ==='
& $py (Join-Path $root 'harnesses\wow\smoke_test.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [3/5] Windows 11 x64 kits, GUI & installers ==='
& $py (Join-Path $root 'harnesses\windows\validate_win_kits.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\windows\validate_win_gui.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\windows\validate_win_installers.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [4/5] Godot 4, Android JNI & PortableApps ==='
& $py (Join-Path $root 'harnesses\godot\validate_godot_project.py') (Join-Path $root 'templates\godot\shaders'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\android\validate_android_jni.py') (Join-Path $root 'templates\android-kotlin-cpp\game-audio-physics'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\portableapps\smoke_test.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [5/5] Web starters & CI workflows ==='
& $py (Join-Path $root 'harnesses\web\validate_web_and_ci.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $py (Join-Path $root 'harnesses\database\validate_db_and_services.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $py (Join-Path $root 'harnesses\cli-tui\validate_cli_tui.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $py (Join-Path $root 'harnesses\localization\l10n_checker.py') --base (Join-Path $root 'fixtures\localization\en.json') (Join-Path $root 'fixtures\localization\es.json'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\userstyles\validate_userstyle.py') (Join-Path $root 'templates\userstyle\dark-minimal.user.css') (Join-Path $root 'templates\userstyle\compact-dashboard.user.css'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $py (Join-Path $root 'harnesses\orig-libs\test_orig_libs.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== ALL WINDOWS CROSS-REPO CHECKS PASSED ==='
