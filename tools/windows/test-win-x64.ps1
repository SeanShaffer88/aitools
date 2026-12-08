[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Project root directory.')]
    [string]$Dir
)

$ErrorActionPreference = 'Stop'
Push-Location (Resolve-Path $Dir).Path
try {
    if (Get-ChildItem -Filter '*.csproj' -ErrorAction SilentlyContinue) { dotnet test -r win-x64 }
    elseif (Test-Path 'Cargo.toml') { cargo test --target x86_64-pc-windows-msvc }
    elseif (Test-Path 'go.mod') { go test ./... }
    elseif (Test-Path 'CMakeLists.txt') { ctest --test-dir build --output-on-failure }
    elseif (Test-Path 'pyproject.toml') { pytest }
    elseif (Test-Path 'package.json') { npm test }
    elseif (Test-Path 'build.gradle.kts') { gradle test }
    elseif (Test-Path 'build.zig') { zig build test }
    elseif (Get-ChildItem -Filter '*.Tests.ps1' -ErrorAction SilentlyContinue) { Invoke-Pester }
    else { throw "No recognized test runner in $Dir" }
} finally { Pop-Location }
