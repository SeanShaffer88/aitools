# SpriteFramesGenerator

Render a `.blend`/`.glb`/`.gltf` model through a fixed orthographic camera at 4, 8, or 16 azimuth angles. The tool packs equal-sized frames into one transparent PNG, writes atlas JSON, and emits a Godot `SpriteFrames` `.tres` using `AtlasTexture` regions.

```powershell
py -3 -m ai_tools spriteframes-generator .\Art\Hero.blend `
  --blender 'C:\Tools\blender.exe' --output-dir .\Generated\Hero `
  --preset isometric --directions 8 --frame-size 128 --fps 12 `
  --action Idle --action Walk --resource-path res://art/generated/hero/spritesheet.png
```

If no `--action` is supplied, up to 32 Blender actions are rendered; with no actions, the current scene frame range is used. `--start-frame` and `--end-frame` override each selected clip range together; `--frame-step` controls sampling. Rendering is limited to 2000 total frame/angle samples. The fixed bounding box, orthographic camera, square frames, and center anchors provide consistent cells. Output contains `spritesheet.png`, `atlas.json`, `animations.tres`, and `spriteframes-manifest.json`; temporary frame renders are removed from the completed output.

Blender is not bundled: `--blender` must explicitly identify an installed executable. Only inputs up to 1 GiB are accepted; the checked-in render script runs with `--disable-autoexec`, `shell=False`, and a timeout. Blender file parsing/rendering is not sandboxed. The generated `.tres` is text output, not proof that a particular Godot editor/version accepts every resource setting; import/open it in the intended project and review the resource path. A static camera fit cannot guarantee that extreme animation poses never clip. Exit `0` completes generation; `2` reports a render/setup failure or argparse syntax error.
