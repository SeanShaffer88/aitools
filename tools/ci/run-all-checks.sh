#!/usr/bin/env bash
set -euo pipefail

usage() { echo "Usage: run-all-checks.sh [--skip-cpp]"; }
SKIP_CPP=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-cpp) SKIP_CPP=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown: $1" >&2; usage; exit 2 ;;
  esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[MISSING] Python >= 3.12 (python3) is required to run the prerequisite check and suite." >&2
  exit 1
fi
python3 tools/ci/check-prerequisites.py --platform linux
python3 -B harnesses/testing/test_ci_prerequisites.py
python3 -B harnesses/testing/portable-cli-smoke/test_check.py
(cd harnesses/testing/icm-cli-contract && python3 -B -m unittest discover -s tests -v && python3 -O -B -m unittest discover -s tests -v)
python3 -B harnesses/testing/consumed-marker/test_consumed_marker.py
python3 -B harnesses/testing/consumed-marker/test_bounded_batch.py
python3 -B harnesses/testing/literal-preference-projection/test_literal_preference_projection.py

echo "=== [1/10] Bash syntax check ==="
while IFS= read -r f; do
  bash -n "$f"
done < <(find tools tutorials -name '*.sh' | sort)
echo "OK   all .sh files valid"

echo "=== [2/10] Manifest validity ==="
python3 -c "import json; m=json.load(open('tools/manifest.json')); assert len(m['tools'])>=100; print('OK   manifest.json:', len(m['tools']), 'tools')"
python3 harnesses/catalog/validate_ai_catalog.py

echo "=== [3/10] WoW addon harnesses & walkthroughs ==="
python3 harnesses/wow/smoke_test.py
python3 -I -B harnesses/wow/test_toc_audit.py
for v in tutorials/wow/*/verify.sh; do bash "$v"; done

echo "=== [4/10] Windows 11 x64 kits, GUI, installers & zero-ARM64 ==="
python3 harnesses/windows/validate_win_kits.py
python3 harnesses/windows/validate_win_gui.py
python3 harnesses/windows/validate_win_installers.py
python3 harnesses/windows/check_app_data_fixture.py
python3 -B harnesses/windows/media-stream-source-encoder-probe/test_verify_output.py
python3 -I -B harnesses/windows/d3d11-bounded-fixture/test_owned_fixture.py
python3 -B harnesses/windows/qualification/test_qualification.py
python3 -B harnesses/windows/qualification/test_lifecycle.py
python3 -B harnesses/windows/qualification/test_window_binding.py
python3 -B harnesses/windows/qualification/test_stable_adapter_observations.py
python3 -B harnesses/windows/uia-observation-reducer/test_classify_uia.py
python3 -B harnesses/windows/qualification/test_replacement_recovery.py
python3 -B harnesses/windows/qualification/fixed-lifecycle/test_fixed_lifecycle_source.py
python3 -B harnesses/windows/qualification/split-launch/test_split_launch.py
python3 -B harnesses/windows/display-inventory/test_display_inventory.py
for v in tutorials/windows/*/verify.sh; do bash "$v"; done

echo "=== [5/10] Godot 4 & Android Kotlin/C++ ==="
python3 -B harnesses/godot/test_export_dry_run.py
python3 -B harnesses/godot/test_gamegate.py
python3 -I -B harnesses/asset-pipeline/test_glb_validator.py
python3 -B harnesses/testing/test_android_interruption_replay.py --diagnostics-only
bash tutorials/godot-android/01-godot4-gdscript-and-shaders/verify.sh
bash tutorials/godot-android/02-android-kotlin-jni-bridge/verify.sh
GXX_MAJOR=0
if command -v g++ >/dev/null 2>&1; then
  GXX_VERSION="$(g++ -dumpfullversion -dumpversion 2>/dev/null || true)"
  GXX_MAJOR="${GXX_VERSION%%.*}"
  [[ "$GXX_MAJOR" =~ ^[0-9]+$ ]] || GXX_MAJOR=0
fi
if [[ $SKIP_CPP -eq 0 && $GXX_MAJOR -ge 10 ]]; then
  bash tutorials/godot-android/03-shaders-and-audio-physics/verify.sh
else
  python3 harnesses/godot/validate_godot_project.py templates/godot/shaders
  python3 harnesses/android/validate_android_jni.py templates/android-kotlin-cpp/game-audio-physics
fi

echo "=== [6/10] PortableApps.com PAF 3.8 ==="
python3 harnesses/portableapps/smoke_test.py
python3 -B harnesses/portableapps/test_source_delivery.py
for v in tutorials/portableapps/*/verify.sh; do bash "$v"; done

echo "=== [7/10] Web starters, Docker/Compose & CI workflows ==="
python3 harnesses/web/validate_web_and_ci.py
for v in tutorials/web/*/verify.sh; do bash "$v"; done

echo "=== [8/10] Embedded SQLite & Windows 11 x64 services ==="
python3 harnesses/database/validate_db_and_services.py
for v in tutorials/database/*/verify.sh; do bash "$v"; done

echo "=== [9/10] CLI, TUI & PowerShell module kits ==="
python3 harnesses/cli-tui/validate_cli_tui.py
for v in tutorials/cli-tui/*/verify.sh; do bash "$v"; done

echo "=== [10/10] Profiling, testing, localization, save-game, userstyles & publishing ==="
python3 harnesses/publishing/test_update_check.py
if [[ $SKIP_CPP -eq 0 ]]; then
  python3 -I -B harnesses/profiling/synthetic-library/test_synthetic_benchmarks.py
else
  echo "[SKIPPED] synthetic descriptor benchmark smoke (--skip-cpp); catalog smoke still required"
  python3 -I -B harnesses/profiling/synthetic-library/test_synthetic_benchmarks.py Benchmarks.test_catalog_tiny_bounds_cleanup_and_optimized_refusal
fi
python3 harnesses/testing/test_bench_preflight.py
python3 harnesses/testing/test_change_to_check.py
python3 harnesses/testing/test_tool_dispatcher.py
python3 harnesses/testing/test_local_helper_handoff.py
python3 -B harnesses/testing/test_local_toolbox.py
python3 -B harnesses/testing/test_toolbox_repro.py
python3 -B harnesses/testing/test_toolbox_isolated_run.py
python3 -B harnesses/testing/test_toolbox_release_plan.py
python3 -B harnesses/testing/test_toolbox_run_control.py
python3 -B harnesses/testing/test_toolbox_git_task.py
python3 -B harnesses/testing/test_toolbox_workers.py
python3 -B harnesses/testing/test_toolbox_worker_builtin.py
python3 -B harnesses/testing/test_toolbox_patch_check.py
python3 -B harnesses/testing/test_toolbox_worker_receipt.py
python3 -B harnesses/testing/test_toolbox_draft_review.py
python3 -B harnesses/testing/test_toolbox_check_plan.py
python3 -I -B harnesses/testing/test_toolbox_status_replay.py
python3 -B harnesses/testing/test_toolbox_portable_proof.py
python3 -B harnesses/testing/test_toolbox_candidate_check.py
python3 -B harnesses/testing/test_toolbox_candidate_run.py
python3 -B harnesses/testing/test_toolbox_audit_retention.py
python3 -B harnesses/testing/test_toolbox_project_adoption.py
python3 -B harnesses/testing/test_toolbox_cache_inspect.py
python3 -B harnesses/testing/test_toolbox_release_evidence.py
python3 -B harnesses/testing/test_toolbox_ready.py
python3 -B harnesses/testing/test_toolbox_queue.py
python3 -I -B harnesses/testing/test_toolbox_factory.py
python3 -B harnesses/catalog/test_tool_metadata.py
python3 -B harnesses/testing/test_toolbox_fixture_provenance.py
python3 -B harnesses/testing/test_toolbox_find.py
python3 -B harnesses/testing/test_toolbox_mcp_discovery.py
python3 -I -B harnesses/testing/mcp-sdk-smoke/test_smoke.py
python3 -I -B harnesses/testing/bounded-loopback-peer/test_peer.py
python3 -I -B harnesses/testing/terminal-evidence-chunks/test_terminal_chunks.py
python3 -B harnesses/testing/test_toolbox_secret_env.py
python3 -B harnesses/testing/test_toolbox_metrics.py
python3 -B harnesses/testing/test_toolbox_plugins.py
python3 -B harnesses/testing/test_ctxslice.py
python3 -B harnesses/testing/test_ctxslice_diagnostics.py
python3 -B harnesses/testing/test_ctxslice_symbols.py
python3 -B harnesses/testing/test_ctxslice_ledger.py
python3 -B harnesses/testing/test_ctxroute.py
python3 harnesses/testing/test_failure_brief.py
python3 -I -B harnesses/testing/test_diagnostic_redaction_fixture.py
python3 harnesses/testing/test_prep_cache.py
python3 harnesses/testing/test_junit_evidence.py
python3 -B harnesses/testing/test_softgate.py
python3 -I -B harnesses/testing/test_archive_integrity_fixture.py
python3 -I -B harnesses/profiling/archive-workload/test_archive_workload.py
python3 -I -B harnesses/testing/test_filetype_test_pack.py
python3 -I -B harnesses/testing/test_filetype_test_pack_mcp.py
python3 -B harnesses/testing/test_opsforge.py
python3 -B harnesses/testing/test_agent_handoff.py

python3 harnesses/writing/test_ste_draft.py
python3 -I -B harnesses/writing/cited-report-source/tests/test_report_export.py
python3 -I -B -O harnesses/writing/cited-report-source/tests/test_report_export.py
for v in tutorials/core-utilities/*/verify.sh; do bash "$v"; done

echo "=== [11/11] CI parity and transfer-recovery checks ==="
cargo run --locked --release --manifest-path harnesses/profiling/blake3-memory/Cargo.toml -- --parity-only
(
  cd harnesses/testing/transfer-recovery
  python3 -B -m unittest -v
)

echo "=== ALL 11 CROSS-REPO SUITES PASSED ==="
