BeforeAll {
    Import-Module (Join-Path $PSScriptRoot '..\AitoolsMod.psd1') -Force
}

Describe 'AitoolsMod' {
    It 'returns OS and PowerShell metadata' {
        $info = Get-WinX64Info
        $info.PowerShell | Should -Not -BeNullOrEmpty
    }
}
