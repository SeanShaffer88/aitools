[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory to add to the user PATH, e.g. C:\tools\bin')]
    [string]$Directory,
    [Parameter(HelpMessage = 'Also add to the current process PATH immediately.')]
    [switch]$CurrentSession
)

$ErrorActionPreference = 'Stop'

$full = (Resolve-Path -Path $Directory).Path.TrimEnd('\')
$userPath = [Environment]::GetEnvironmentVariable('Path', [EnvironmentVariableTarget]::User)
$entries = @($userPath -split ';' | Where-Object { $_ -and $_ -ne '' })

if ($entries -contains $full) {
    Write-Host "Already on user PATH: $full"
} elseif ($PSCmdlet.ShouldProcess("user PATH", "add '$full'")) {
    $newPath = ($entries + $full) -join ';'
    [Environment]::SetEnvironmentVariable('Path', $newPath, [EnvironmentVariableTarget]::User)
    Write-Host "Added to user PATH: $full (new terminal required)"
}

if ($CurrentSession) {
    $procPath = [Environment]::GetEnvironmentVariable('Path', [EnvironmentVariableTarget]::Process)
    if (-not ($procPath -split ';' | Where-Object { $_ -eq $full })) {
        [Environment]::SetEnvironmentVariable('Path', "$procPath;$full", [EnvironmentVariableTarget]::Process)
        Write-Host "Added to current session PATH: $full"
    }
}
