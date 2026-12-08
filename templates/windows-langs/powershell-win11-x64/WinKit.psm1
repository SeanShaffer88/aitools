function Get-WinKitInfo {
    [CmdletBinding()]
    param()
    [pscustomobject]@{
        Module = 'WinKit'
        Version = '0.1.0'
        Arch = 'x64'
        OS = 'Windows 11'
    }
}
Export-ModuleMember -Function Get-WinKitInfo
