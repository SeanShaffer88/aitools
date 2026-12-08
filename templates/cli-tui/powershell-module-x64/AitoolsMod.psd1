@{
    RootModule        = 'AitoolsMod.psm1'
    ModuleVersion     = '1.0.0'
    GUID              = '9a1d7c42-48e0-4c95-9e3c-6d84b0b7a101'
    Author            = 'aitools'
    Description       = 'Windows 11 x64 PowerShell module starter with Pester 5 tests.'
    PowerShellVersion = '7.4'
    FunctionsToExport = @('Get-WinX64Info', 'Invoke-SafeCopy')
    CmdletsToExport   = @()
    VariablesToExport = @()
    AliasesToExport   = @()
}
