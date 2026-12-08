BeforeAll { Import-Module "$PSScriptRoot\WinKit.psd1" -Force }
Describe 'WinKit' {
    It 'reports x64' {
        (Get-WinKitInfo).Arch | Should -Be 'x64'
    }
}
