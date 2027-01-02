[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$py = if (Get-Command python -ErrorAction SilentlyContinue) { 'python' } else { 'python3' }
if (-not (Get-Command $py -ErrorAction SilentlyContinue)) {
    Write-Error 'MISSING: Python >= 3.12 (python or python3) is required to run the prerequisite check and suite.'
    exit 1
}
& $py (Join-Path $root 'tools\ci\check-prerequisites.py') --platform windows
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_ci_prerequisites.py')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\portable-cli-smoke\test_check.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Push-Location (Join-Path $root 'harnesses\testing\icm-cli-contract')
try {
    & $py -B -m unittest discover -s tests -v; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $py -O -B -m unittest discover -s tests -v; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally { Pop-Location }
& $py -B (Join-Path $root 'harnesses\testing\consumed-marker\test_consumed_marker.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\consumed-marker\test_bounded_batch.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\literal-preference-projection\test_literal_preference_projection.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [1/10] PowerShell AST syntax check ==='
$psFiles = Get-ChildItem -Path (Join-Path $root 'tools'), (Join-Path $root 'templates') -Recurse -Filter '*.ps1'
foreach ($f in $psFiles) {
    $tokens = $null; $errors = $null
    [System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$tokens, [ref]$errors) | Out-Null
    if ($errors.Count -gt 0) {
        throw "PowerShell syntax error in $($f.FullName): $($errors[0].Message)"
    }
}
Write-Host "OK   $($psFiles.Count) PowerShell scripts parsed cleanly"

Write-Host '=== [2/10] WoW smoke tests ==='
& $py (Join-Path $root 'harnesses\wow\smoke_test.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\wow\test_toc_audit.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [3/10] Windows 11 x64 kits, GUI & installers ==='
& $py (Join-Path $root 'harnesses\windows\validate_win_kits.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\windows\validate_win_gui.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\windows\validate_win_installers.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\windows\check_app_data_fixture.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\windows\media-stream-source-encoder-probe\test_verify_output.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\windows\d3d11-bounded-fixture\test_owned_fixture.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\windows\qualification\test_qualification.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\windows\qualification\test_lifecycle.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\windows\qualification\test_window_binding.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\windows\qualification\test_stable_adapter_observations.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\windows\uia-observation-reducer\test_classify_uia.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\windows\uia-observation-reducer\test_file_admission_windows.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\windows\qualification\test_replacement_recovery.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
# Pure checks only: the observer must never click on the CI desktop.
foreach ($mode in @('-SelfTest','-InteropSelfTest')) {
    & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $root 'tools\windows\measure-list-sort-paint.ps1') $mode
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
# Missing pins fail at argument validation before opening the nominated PID.
$pinRefusal = & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $root 'tools\windows\measure-list-sort-paint.ps1') -ProcessId 1 -ExpectedRows 1000 -UseDisposableDesktop -PhaseDiagnostics -VerifySyntheticRanks 2>&1
if ($LASTEXITCODE -ne 1 -or ($pinRefusal | Out-String) -notmatch 'all four exact fixture identity pins') {
    throw 'Synthetic rank observer must refuse absent fixture pins before input.'
}
& $py -B (Join-Path $root 'harnesses\windows\qualification\fixed-lifecycle\test_fixed_lifecycle_source.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\windows\qualification\split-launch\test_split_launch.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\windows\display-inventory\test_display_inventory.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [4/10] Godot 4, Android JNI & PortableApps ==='
& $py (Join-Path $root 'harnesses\godot\validate_godot_project.py') (Join-Path $root 'templates\godot\shaders'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\android\validate_android_jni.py') (Join-Path $root 'templates\android-kotlin-cpp\game-audio-physics'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\godot\test_export_dry_run.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\godot\test_gamegate.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\asset-pipeline\test_glb_validator.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_android_interruption_replay.py') --diagnostics-only; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\portableapps\smoke_test.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\portableapps\test_source_delivery.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [5/10] Web starters & CI workflows ==='
& $py (Join-Path $root 'harnesses\web\validate_web_and_ci.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [6/10] SQLite & Windows services ==='
& $py (Join-Path $root 'harnesses\database\validate_db_and_services.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [7/10] CLI/TUI starters ==='
& $py (Join-Path $root 'harnesses\cli-tui\validate_cli_tui.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [8/10] Localization & UserCSS ==='
& $py (Join-Path $root 'harnesses\localization\l10n_checker.py') --base (Join-Path $root 'fixtures\localization\en.json') (Join-Path $root 'fixtures\localization\es.json'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\userstyles\validate_userstyle.py') (Join-Path $root 'templates\userstyle\dark-minimal.user.css') (Join-Path $root 'templates\userstyle\compact-dashboard.user.css'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [9/10] Original libraries, update checks & AI catalog ==='
& $py (Join-Path $root 'harnesses\publishing\test_update_check.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\writing\test_ste_draft.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\writing\cited-report-source\tests\test_report_export.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B -O (Join-Path $root 'harnesses\writing\cited-report-source\tests\test_report_export.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\orig-libs\test_orig_libs.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\catalog\validate_ai_catalog.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $py (Join-Path $root 'harnesses\testing\test_change_to_check.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\testing\test_tool_dispatcher.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\testing\test_local_helper_handoff.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_local_toolbox.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_repro.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_isolated_run.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_release_plan.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_run_control.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_git_task.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_workers.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_worker_builtin.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_patch_check.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_worker_receipt.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_draft_review.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_check_plan.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\testing\test_toolbox_status_replay.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_portable_proof.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_candidate_check.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_candidate_run.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_audit_retention.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_project_adoption.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_cache_inspect.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_release_evidence.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_ready.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_queue.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\testing\test_toolbox_factory.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\catalog\test_tool_metadata.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_fixture_provenance.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_find.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_mcp_discovery.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\testing\mcp-sdk-smoke\test_smoke.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\testing\bounded-loopback-peer\test_peer.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\testing\terminal-evidence-chunks\test_terminal_chunks.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& (Join-Path $root 'harnesses\testing\test_toolbox_ai_plan.ps1')
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_secret_env.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_metrics.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_toolbox_plugins.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_ctxslice.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_ctxslice_diagnostics.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_ctxslice_symbols.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_ctxslice_ledger.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_ctxroute.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\testing\test_failure_brief.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\testing\test_diagnostic_redaction_fixture.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\testing\test_prep_cache.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\testing\test_junit_evidence.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_softgate.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\testing\test_archive_integrity_fixture.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\profiling\archive-workload\test_archive_workload.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\testing\test_filetype_test_pack.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -I -B (Join-Path $root 'harnesses\testing\test_filetype_test_pack_mcp.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_opsforge.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -B (Join-Path $root 'harnesses\testing\test_agent_handoff.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $py (Join-Path $root 'harnesses\testing\test_bench_preflight.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== [10/10] Windows CI safety and recovery checks ==='
& $py (Join-Path $root 'harnesses\windows\check_freezelab.py'); if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\profiling\windows_copy_bench.py') --profile small --runs 2; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py (Join-Path $root 'harnesses\profiling\windows_sequential_copy.py') --safety-only; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& cargo run --locked --release --manifest-path (Join-Path $root 'harnesses\profiling\blake3-memory\Cargo.toml') -- --parity-only
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Push-Location (Join-Path $root 'harnesses\testing\transfer-recovery')
try {
    & $py -B -m unittest -v
    $transferRecoveryExitCode = $LASTEXITCODE
}
finally {
    Pop-Location
}
if ($transferRecoveryExitCode -ne 0) { exit $transferRecoveryExitCode }
& pwsh -NoProfile -File (Join-Path $root 'harnesses\testing\transfer-recovery\ntfs-rename-probe.ps1')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== ALL WINDOWS CROSS-REPO CHECKS PASSED ==='
