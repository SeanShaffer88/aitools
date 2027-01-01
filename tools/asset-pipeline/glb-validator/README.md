# Optional local GLB validator wrapper

Windows 11 x64 only. This is an explicitly invoked, local check of one authorized,
trusted GLB file. It is not an installer, import tool or general-purpose sandbox.
The tool source is provided here; **no Node executable or Khronos vendor files are bundled**.

## Prepare a separate, trusted tool directory

Copy the two source files from this directory, preserving exact bytes. A caller should
verify the checked-out source and interpreter before running. The wrapper currently
requires the exact reviewed Node.js 26.15.1 x64 executable at the conventional
`C:\Program Files\nodejs\node.exe` path, SHA-256
`B1ACE379282A421FDD144E7B4B6870BEC23DABA268F8919E3405B307D7C5500E`.
If it is absent or differs, stop; do not replace a system runtime simply to use this helper.
This is a deliberately fixed Windows configuration, not generalized Node detection.
Use a trusted Python 3.12 or later interpreter; the Windows qualification used Python 3.15.
Do not modify or remove any pin to get a result.

Khronos glTF Validator is an optional separate dependency under Apache-2.0, with notices.
Use version `2.0.0-dev.3.10`, source commit
`bcd52cc4ba5f333b2999a58f67cc05ddf28b4fb1`.
Official [package metadata](https://registry.npmjs.org/gltf-validator/2.0.0-dev.3.10)
and [release source](https://github.com/KhronosGroup/glTF-Validator/tree/bcd52cc4ba5f333b2999a58f67cc05ddf28b4fb1)
identify the dependency. Obtain the exact npm tarball from its official registry
outside runtime, independently verify its SHA-256 and published SRI:

- SHA-256: `4E03DBDC3BC0D1342AFD5D2D7AE341A7E3474502CCB872B02DBBADDAEE0FDEC6`
- SRI: `sha512-odJ4k0tRkGXiDGn78yDBg+fBbAIvBnXxh3RwAta0emSxGtyagFE8B4xELB1oYe3S5RD8Ci3uZAsZaascH2LAEQ==`

Inspect the archive for duplicate names, abnormal paths, links and size limits before
extracting only these exact regular members under the new tool directory, preserving
their bytes. Do not run npm install, lifecycle scripts or other included code.

| File relative to wrapper | SHA-256 |
|---|---|
| package/module.mjs | D2A88775A8B22F61BE8E00644760F0F04B615FAD0FC5175FEFD40E0DA4DF2C8F |
| package/gltf_validator.dart.js | B73A7B2D455AC217567725138B46D826A13D7D1BB0C88C15F7C571BFB349298C |
| package/package.json | 3578D16153FA237C72784588DA2E8FCCCC9CD3C1C58EF34C7912F0732D2F5FA6 |
| package/LICENSE | 3DDF9BE5C28FE27DAD143A5DC76EEA25222AD1DD68934A047064E56ED2FA40C5 |
| package/NOTICES | 933F161CA1E7B3EAD5A6CF93EBB3BF6CB67F0E79B38E08D2046F8CDC41CB78A3 |
| validator-child.mjs | 24602DDEC341D8A429CD277EB317CD3ABF87207B80EC7A69DB7F1958FDA3036B |
| validate-glb.py | 1817F680F4C3E3FCD903E832D7AA3FA4590AE088002BACA10CCCAFA1E4AE0892 |

Retain the official archive and licenses separately. No runtime download occurs.
The wrapper refuses if expected files or pins are absent/mismatched.

## Run

In a fresh ordinary local folder, the pure harness can write one new, original
synthetic triangle fixture. This action refuses an existing file. Example paths
are placeholders: supply your own trusted ordinary local folder.

```powershell
python -I -B harnesses/asset-pipeline/test_glb_validator.py --write-fixture D:\scratch\triangle.glb
python -I -B D:\scratch\glb-tool\validate-glb.py --input D:\scratch\triangle.glb --sha256 <printed-fixture-hash>
```

Use an independently known SHA-256 for real inputs; hashing unknown files yourself
is not independent provenance. The returned JSON is local and does not modify the
model. Exit 0 = valid (no errors or warnings and report untruncated); 1 = invalid;
2 = input refused; 3 = warning/truncated report requires review; 4 = runtime failure.
Inspect the JSON, not only the validator process exit status.

## Boundaries and verification

- Absolute ordinary fixed local drive path; no UNC/alias/reparse/hardlinks, ambiguous
  names or external/data URI fields. Native Windows path and byte checks use held
  read-only handles. Input ≤8 MiB, JSON chunk ≤1 MiB, strict GLB header/chunks and
  duplicate-key refusal. Input bytes are passed unchanged via stdin.
- Same held checks protect Node and dependency files; bounded streaming SHA-256.
  Node is pinned to the exact executable, not all OS modules. Node permission mode
  only allows four exact local source files to be read. No external resource callback.
- 12-second child timeout plus bounded reap/join, 64 KiB combined output, 64 issues,
  128 MiB JavaScript old-space limit (not total process RSS). Incomplete output or
  pipe failure refuses; only the own child is killed/reaped. **OS network isolation,
  descendant containment and general hostile-input isolation have not been established.**
- Tests in CI are pure checks of the published source hashes, generated JSON/GLB,
  score interpretation and path syntax. They do not launch Node, inspect user
  files or prove the native handle/runtime behavior. Native Windows qualification
  is separate; no installation or artifact release is implied by these checks.
- Use only authorized, trusted source assets. GLB conformance does not prove
  artistic quality or compatibility with specific Blender/Godot importers, rigs,
  animation, rendering or gameplay. Keep actual engine and game tests separate.

Run just the pure tests:

```sh
python -I -B harnesses/asset-pipeline/test_glb_validator.py
```
