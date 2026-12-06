# AutoloadSignalGraphValidator

Statically inspect `project.godot`, text scenes, attached scripts and scene-instancing chains for autoload, signal and NodePath problems.

```powershell
python -m ai_tools autoload-signal-graph-validator C:\Game
```

- Checks declared autoload resources, literal `/root/Name` references, serialized signal connection endpoints/methods, and `NodePath` properties.
- Expands literal `PackedScene` instances to a maximum nesting depth of 16, then checks scene-local signal connections and exported node paths in the instantiated graph.
- Inspects literal `$Node/Path` and `get_node("Path")` / `get_node_or_null("Path")` script references when the script is attached to a scene node. `--max-files` defaults to 20,000 (maximum 50,000).
- Output includes scene nodes, connections checked, script bindings and findings. A warning for a missing signal method is advisory because the method may be inherited or generated.

This does not execute project code. Dynamic node lookups, dynamically created autoloads, inherited script logic, custom signal types, editor plugins, and references assembled at runtime cannot be proven statically. Scene/resource parse limits and unusual Godot serialization can also leave relationships unresolved. Treat this as a review aid rather than a complete engine validator.
