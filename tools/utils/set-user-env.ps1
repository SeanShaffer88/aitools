[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Name of the environment variable, e.g. ANDROID_NDK_ROOT')]
    [string]$Name,
    [Parameter(Mandatory = $true, HelpMessage = 'Value to set. Never pass secrets here on a shared machine.')]
    [string]$Value,
    [Parameter(HelpMessage = 'Where to persist the variable. User (default) survives logoff; Machine needs admin.')]
    [ValidateSet('User', 'Process', 'Machine')]
    [string]$Target = 'User'
)

$ErrorActionPreference = 'Stop'

if ($PSCmdlet.ShouldProcess("$Target environment variable '$Name'", "set to '$Value'")) {
    [Environment]::SetEnvironmentVariable($Name, $Value, [EnvironmentVariableTarget]::$Target)
    Write-Host "Set $Target env '$Name' = '$Value'."
    if ($Target -ne 'Process') {
        Write-Host 'Open a new terminal for the change to take effect in existing shells.'
    }
}
