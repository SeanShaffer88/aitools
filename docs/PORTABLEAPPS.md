# PortableApps.com Format (PAF) development

Build portable Windows apps in the PortableApps.com Format: a self-extracting
`.paf.exe` containing `App/`, `Data/`, and an `AppInfo/` manifest, packaged with
the PortableApps.com Installer (external-only tool, see `docs/RESOURCES.md`).

## Layout

```
MyApp/
├── App/
│   ├── AppInfo/
│   │   ├── appinfo.ini        ← manifest (templates/portableapps/appinfo.ini)
│   │   ├── installer.ini      ← installer config (templates/portableapps/installer.ini)
│   │   └── Launcher/          ← optional custom launcher
│   └── MyApp.exe              ← the real binary (App/; put runtimes in App\...)
├── Data/                      ← user data, created at runtime
└── Other/                     ← source, help files
```

## Workflow with this repo's tools

```bash
# 1. Scaffold the PAF skeleton
bash tools/portableapps/paf-scaffold.sh --name MyApp --dir ./MyApp --exe MyApp.exe

# 2. Edit App/AppInfo/appinfo.ini (version, name, publisher, paths)

# 3. Validate required keys + structure
pwsh -NoProfile -File tools/portableapps/paf-validate.ps1 -Dir ./MyApp

# 4. Package: 7z the folder, then run the PortableApps.com Installer on it
bash tools/portableapps/paf-pack.sh --dir ./MyApp --out ./dist/MyApp.paf.exe
```

## appinfo.ini essentials

- `[Details]`: Name, AppID (`Publisher_AppName`), Version, Publisher, Homepage
  (homepage may be omitted for private tools), Category, Description, Language
- `[Version]`: AppVersion, PackageVersion, DisplayVersion
- `[Control]`: icons, `RunProgram`, `WaitForProgram` — point at the exe under
  `App\` using `$AppDir$`-relative paths (`%PAL:LastPortableAppsBaseDir%` style
  variables are provided by the platform, not stored here)

Keep everything the app needs inside the PAF (self-hosting rule); runtime
downloads belong in the app itself, not in the package docs.

## Expanded PAF 3.8 Templates, Harness & Fixtures (Windows 11 x64)

- **Templates (`templates/portableapps/`):** `full-paf-skeleton/`, `launcher-ini/MyAppPortable.ini`, `nsis-launcher/launcher.nsi` (x64-only)
- **Tools (`tools/portableapps/`):** `paf-scaffold.(ps1|sh)`, `paf-validate.(ps1|sh)`, `paf-launcher-init.(ps1|sh)`, `paf-pack.(ps1|sh)`
- **Harness (`harnesses/portableapps/`):** `paf_validator.py`, `smoke_test.py`
- **Fixtures (`fixtures/portableapps/`):** `valid-paf/`, `invalid-paf/`, `paf_spec_matrix.json`
- **Walkthrough (`tutorials/portableapps/`):** `01-paf-scaffold-validate-pack/`
