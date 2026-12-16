# Headless Blender asset starter

Make a two-part synthetic prop and check its geometry after re-import.
The Windows recipe uses CPython 3.11 x64 and the official Blender Python
module from https://pypi.org/project/bpy/4.5.18/. Blender GUI is not required.

For a fresh copy, create a private environment with
`uv venv --python 3.11 .venv311`. Install the locked wheel files with
`uv pip sync requirements-win.lock --python .\.venv311\Scripts\python.exe --require-hashes --only-binary :all:`.
An existing Blender executable can also run the script with
`blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python asset_starter.py -- create prop.glb`.

From this folder in PowerShell:

```powershell
$python = '.\.venv311\Scripts\python.exe'
& $python -I asset_starter.py create prop.glb
& $python -I asset_starter.py verify prop.glb
```

Use a new output name. The script refuses to replace existing files. An
interrupted export can leave an incomplete file at the new path.
The check confirms only named meshes and their centers and dimensions
after Blender re-import. It does not prove byte-for-byte reproducibility,
Godot import, rendering, material quality, rigs, or game behavior.

Run `.\Test-AssetStarter.ps1` for the complete smoke check. It uses a new
proof folder and confirms that a second create attempt cannot change the
existing GLB. The generated files stay in the proof folder.
