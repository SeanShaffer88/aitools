[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Steam App ID.')]
    [int]$AppId,
    [Parameter(Mandatory = $true, HelpMessage = 'Steam Depot ID for this content.')]
    [int]$DepotId,
    [Parameter(Mandatory = $true, HelpMessage = 'Local content directory to upload (build output).')]
    [string]$ContentDir,
    [Parameter(HelpMessage = 'Steam username for steamcmd login. Credentials must come from env/secrets.')]
    [string]$User = '',
    [Parameter(HelpMessage = 'steamcmd executable. Default: steamcmd on PATH.')]
    [string]$SteamCmd = 'steamcmd'
)

$ErrorActionPreference = 'Stop'

$content = (Resolve-Path -Path $ContentDir).Path
if (-not (Get-Command $SteamCmd -ErrorAction SilentlyContinue)) {
    throw "steamcmd not found. Install it (winget Valve.SteamCMD) or pass -SteamCmd."
}
if (-not $User) { $User = $env:STEAM_USER }
if (-not $User) { throw 'No Steam user: pass -User or set STEAM_USER (use CI secrets, never commit).' }

$vdf = Join-Path $env:TEMP "appbuild_$AppId.vdf"
$vdfContent = @"
"appbuild"
{
    "appid"     "$AppId"
    "desc"      "aitools automated upload $(Get-Date -Format yyyy-MM-dd)"
    "buildoutput" "$env:TEMP\steam_build_output"
    "contentroot" "$content"
    "setlive"   ""
    "depots"
    {
        "$DepotId"
        {
            "FileMapping"
            {
                "LocalPath" "."
                "DepotPath" "."
                "recursive" "1"
            }
        }
    }
}
"@

if ($PSCmdlet.ShouldProcess("app $AppId depot $DepotId", "steamcmd run_appbuild from $content")) {
    Set-Content -Path $vdf -Value $vdfContent -Encoding ASCII
    & $SteamCmd +login $User +run_appbuild $vdf +quit
    if ($LASTEXITCODE -ne 0) { throw "steamcmd failed (exit $LASTEXITCODE)" }
    Write-Host "Uploaded depot $DepotId for app $AppId."
}
