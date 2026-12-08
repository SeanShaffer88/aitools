function Invoke-SafeCopy {
    [CmdletBinding(SupportsShouldProcess = $true)]
    param(
        [Parameter(Mandatory = $true)][string]$Source,
        [Parameter(Mandatory = $true)][string]$Destination
    )
    if ($PSCmdlet.ShouldProcess($Destination, "Copy from $Source")) {
        Copy-Item -Path $Source -Destination $Destination -Recurse -Force
    }
}
