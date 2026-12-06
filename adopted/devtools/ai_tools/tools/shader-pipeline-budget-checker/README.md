# ShaderPipelineBudgetChecker

Estimate unique static material/shader pipeline signatures for one Godot renderer without launching Godot or compiling shaders.

```powershell
python -m ai_tools shader-pipeline-budget-checker C:\Game `
  --renderer forward_plus --warn-over 80
```

- `--renderer` is `forward_plus` (default), `mobile`, or `compatibility`. The renderer label is included in each signature.
- Scans serialized `.tres`/`.tscn` materials and `.gdshader`/`.shader` source. It includes common blend/transparency/depth/cull modes, enabled material features and texture-feature presence, plus shader type and literal render modes.
- `--warn-over` defaults to 64 unique signatures. Exceeding it is a warning (exit `0` unless another error is reported). `--max-files` defaults to 20,000 (maximum 50,000).
- Results include each material signature, estimated project-wide variant count and per-scene counts.

This is a lower-bound static estimate, not a driver, GPU, shader-compiler or Godot pipeline-cache compile count. Runtime-created materials, device capabilities, imported shader expansions/includes, engine-version rules, lighting permutations and shader warmup state are not modeled. Use the estimate to locate proliferation, then profile the actual target build.
