[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Project root directory.')]
    [string]$Dir,
    [Parameter(HelpMessage = 'Build configuration (Release or Debug).')]
    [ValidateSet('Release', 'Debug')]
    [string]$Config = 'Release'
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path $Dir).Path
Push-Location $root
try {
    if (Get-ChildItem -Filter '*.csproj' -ErrorAction SilentlyContinue) {
        if ($PSCmdlet.ShouldProcess($root, "dotnet build -c $Config -r win-x64")) { dotnet build -c $Config -r win-x64 }
    } elseif (Get-ChildItem -Filter '*.fsproj' -ErrorAction SilentlyContinue) {
        if ($PSCmdlet.ShouldProcess($root, "dotnet build -c $Config -r win-x64")) { dotnet build -c $Config -r win-x64 }
    } elseif (Test-Path 'Cargo.toml') {
        $flag = if ($Config -eq 'Release') { '--release' } else { '' }
        if ($PSCmdlet.ShouldProcess($root, "cargo build $flag --target x86_64-pc-windows-msvc")) {
            cargo build $flag --target x86_64-pc-windows-msvc
        }
    } elseif (Test-Path 'go.mod') {
        if ($PSCmdlet.ShouldProcess($root, "GOOS=windows GOARCH=amd64 go build ./...")) {
            $env:GOOS = 'windows'; $env:GOARCH = 'amd64'; go build ./...
        }
    } elseif (Test-Path 'CMakeLists.txt') {
        if ($PSCmdlet.ShouldProcess($root, "cmake -A x64 -B build && cmake --build build --config $Config")) {
            cmake -A x64 -B build; cmake --build build --config $Config
        }
    } elseif (Test-Path 'build.zig') {
        if ($PSCmdlet.ShouldProcess($root, "zig build -Dtarget=x86_64-windows-msvc")) { zig build -Dtarget=x86_64-windows-msvc }
    } elseif (Test-Path 'package.json') {
        if ($PSCmdlet.ShouldProcess($root, "npm run build")) { npm run build }
    } elseif (Test-Path 'build.gradle.kts') {
        if ($PSCmdlet.ShouldProcess($root, "gradle build")) { gradle build }
    } elseif (Test-Path 'pyproject.toml') {
        if ($PSCmdlet.ShouldProcess($root, "python -m compileall src")) { python -m compileall src }
    } else {
        throw "Unsupported project type in $root"
    }
} finally { Pop-Location }
