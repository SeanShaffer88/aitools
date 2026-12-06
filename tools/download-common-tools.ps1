[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(HelpMessage = 'winget package ids to install. Defaults to the standard game-dev set.')]
    [string[]]$Packages = @(
        'Git.Git',
        'Microsoft.PowerShell',
        'Microsoft.VisualStudioCode',
        'Microsoft.WindowsTerminal',
        'Microsoft.PowerToys',
        '7zip.7zip',
        'Notepad++.Notepad++',
        'Python.Python.3.12',
        'OpenJS.NodeJS.LTS',
        'Rustlang.Rustup',
        'CMake.CMake',
        'LLVM.LLVM',
        'Oracle.JDK.17',
        'Gyan.FFmpeg',
        'ImageMagick.ImageMagick',
        'GodotEngine.GodotEngine',
        'Google.AndroidStudio',
        'Docker.DockerDesktop',
        'BlenderFoundation.Blender',
        'GIMP.GIMP',
        'Audacity.Audacity',
        'VideoLAN.VLC',
        'OBSProject.OBSStudio',
        'EpicGames.EpicGamesLauncher'
    ),
    [Parameter(HelpMessage = 'winget ids to skip even if missing.')]
    [string[]]$Skip = @(),
    [Parameter(HelpMessage = 'Reinstall even if the package is already present.')]
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    throw 'winget was not found. Install the App Installer from the Microsoft Store, then re-run this script.'
}

Write-Host "winget $(winget --version)"

foreach ($pkg in $Packages) {
    if ($Skip -contains $pkg) {
        Write-Host "Skipping (listed in -Skip): $pkg"
        continue
    }
    $listed = winget list --id $pkg --exact --disable-interactivity 2>$null
    if (-not $Force -and $listed -match [regex]::Escape($pkg)) {
        Write-Host "Already installed: $pkg"
        continue
    }
    if ($PSCmdlet.ShouldProcess($pkg, 'winget install')) {
        winget install --id $pkg --exact --accept-source-agreements --accept-package-agreements --disable-interactivity
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "winget exited with code $LASTEXITCODE for $pkg — install it manually, then re-run."
        } else {
            Write-Host "Installed: $pkg"
        }
    }
}

Write-Host 'Done. Open a new terminal so PATH changes take effect, then verify per docs/PREREQUISITES.md.'
