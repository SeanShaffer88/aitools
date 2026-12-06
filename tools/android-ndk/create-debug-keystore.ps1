[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(HelpMessage = 'Keystore path. Default: ~/.android/debug.keystore')]
    [string]$Keystore = (Join-Path $HOME '.android\debug.keystore'),
    [Parameter(HelpMessage = 'Store/key password (the well-known debug value).')]
    [string]$Password = 'android',
    [Parameter(HelpMessage = 'Alias.')]
    [string]$Alias = 'androiddebugkey',
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command keytool -ErrorAction SilentlyContinue)) {
    throw 'keytool was not found. Install a JDK 17 (tools/download-common-tools.ps1 installs Oracle.JDK.17).'
}

if ((Test-Path $Keystore) -and -not $Force) {
    Write-Host "Debug keystore already exists: $Keystore"
    exit 0
}

New-Item -ItemType Directory -Path (Split-Path -Parent $Keystore) -Force | Out-Null

if ($PSCmdlet.ShouldProcess($Keystore, 'keytool -genkeypair (debug keystore)')) {
    & keytool -genkeypair -keystore $Keystore -storepass $Password -keypass $Password -alias $Alias -dname 'CN=Android Debug,O=Android,C=US' -keyalg RSA -keysize 2048 -validity 10000
    if ($LASTEXITCODE -ne 0) { throw "keytool failed (exit $LASTEXITCODE)" }
    Write-Host "Created debug keystore: $Keystore"
}
