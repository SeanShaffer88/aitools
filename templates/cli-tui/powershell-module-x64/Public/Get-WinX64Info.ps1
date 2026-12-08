function Get-WinX64Info {
    [CmdletBinding()]
    param()
    [pscustomobject]@{
        OS           = [System.Environment]::OSVersion.VersionString
        Architecture = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
        PowerShell   = $PSVersionTable.PSVersion.ToString()
    }
}
