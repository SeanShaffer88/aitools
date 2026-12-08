[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$env:GOOS = 'windows'
$env:GOARCH = 'amd64'
go build -o dist\tui-win11-x64.exe .
