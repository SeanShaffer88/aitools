"""Unified dispatcher: python -m ai_tools <tool> [tool arguments]."""
from __future__ import annotations
import importlib
import json
import sys

from .agent_reports import agent_error

COMMANDS = {
    "scene-diff": "scene_diff",
    "asset-health-guard": "asset_health_guard",
    "signal-flow-spy": "signal_flow_spy",
    "godot-test-harness": "godot_test_harness",
    "input-map-auditor": "input_map_auditor",
    "state-time-machine-validator": "state_time_machine_validator",
    "toc-manifest-linter": "toc_manifest_linter",
    "addon-memory-taint-auditor": "addon_memory_taint_auditor",
    "saved-variables-inspector": "saved_variables_inspector",
    "addon-api-compat-checker": "addon_api_compat_checker",
    "cargo-semantic-lint": "cargo_semantic_lint",
    "module-dep-graph": "module_dep_graph",
    "export-matrix": "export_matrix",
    "portable-env-auditor": "portable_env_auditor",
    "release-manifest-gen": "release_manifest_gen",
    "palette-value-auditor": "palette_value_auditor",
    "blender-export-preflight": "blender_export_preflight",
    "audio-stem-polisher": "audio_stem_polisher",
    "atlas-bleed-checker": "atlas_bleed_checker",
    "scene-prefab-sweeper": "scene_prefab_sweeper",
    "spriteframes-generator": "spriteframes_generator",
    "render-stylizer": "render_stylizer",
    "asset-batch-processor": "asset_batch_processor",
    "godot-uid-cache-auditor": "godot_uid_cache_auditor",
    "autoload-signal-graph-validator": "autoload_signal_graph_validator",
    "headless-determinism-auditor": "headless_determinism_auditor",
    "shader-pipeline-budget-checker": "shader_pipeline_budget_checker",
    "node-leak-snapshotter": "node_leak_snapshotter",
    "export-preset-integrity-linter": "export_preset_integrity_linter",
    "build-artifact-size-reporter": "build_artifact_size_reporter",
    "spriteframes-sync-validator": "spriteframes_sync_validator",
    "audio-bus-contract-checker": "audio_bus_contract_checker",
    "material-default-auditor": "material_default_auditor",
    "toolchain-lock": "toolchain_lock",
    "userscript-metadata-checker": "userscript_metadata_checker",
    "wow-addon-packager": "wow_addon_packager",
}

def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    json_prefix = bool(args and args[0] == "--json")
    if json_prefix:
        args.pop(0)  # JSON is the default; accept it before or after a command for consistency.
    if not args or args[0] in {"-h", "--help"}:
        print("AI Developer Utilities (offline; standard library core; optional explicit Godot/Blender/ffmpeg/oxipng integrations)\n\nCommands:")
        print("JSON is the default output; --json is accepted as an explicit alias. Use --text where supported.")
        for command in COMMANDS:
            print(f"  {command}")
        return 0 if args else 2
    command = args.pop(0)
    if command not in COMMANDS:
        error = agent_error("ai_tools", f"Unknown command: {command}")
        print(json.dumps(error, ensure_ascii=False, separators=(",", ":")), file=sys.stderr)
        return 1

    # `--json` is a dispatcher-level alias so individual legacy parsers remain
    # backwards compatible. Do not consume arguments after a child `--` separator.
    passthrough = args.index("--") if "--" in args else len(args)
    json_positions = [index for index, value in enumerate(args[:passthrough]) if value == "--json"]
    if (json_prefix or json_positions) and "--text" in args[:passthrough]:
        error = agent_error("ai_tools", "Choose either --json or --text, not both.")
        print(json.dumps(error, ensure_ascii=False, separators=(",", ":")), file=sys.stderr)
        return 1
    for index in reversed(json_positions):
        del args[index]
    return importlib.import_module(f".{COMMANDS[command]}", "ai_tools").main(args)

if __name__ == "__main__":
    raise SystemExit(main())
