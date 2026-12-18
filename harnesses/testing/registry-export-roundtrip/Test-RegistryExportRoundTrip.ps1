[CmdletBinding()]
param([string]$ExportPath)
$ErrorActionPreference = 'Stop'
$fixturePath = 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\AitoolsSyntheticBackupFixture'
$expectedName = 'Synthetic backup fixture'
$expectedHeader = '[HKEY_CURRENT_USER\' + $fixturePath + ']'
$sz = [BitConverter]::ToString([Text.Encoding]::Unicode.GetBytes($expectedName + [char]0)).ToLowerInvariant().Replace('-', ',')
$valueSets = @(
    @{ Allowed = @(('"DisplayName"=hex(1):' + $sz), '"DisplayName"="Synthetic backup fixture"') }
    @{ Allowed = @('"FixtureDword"=hex(4):45,23,01,00', '"FixtureDword"=dword:00012345') }
    @{ Allowed = @('"FixtureBinary"=hex(3):09,08,07,00', '"FixtureBinary"=hex:09,08,07,00') }
)
if ($ExportPath) {
    $source = Get-Item -LiteralPath $ExportPath
    if ($source.PSIsContainer -or $source.Length -gt 8192) { throw 'Expected a small synthetic .reg export.' }
    $text = Get-Content -LiteralPath $source.FullName -Raw
} else {
    $text = (@('Windows Registry Editor Version 5.00', '', $expectedHeader) + @($valueSets | ForEach-Object {$_.Allowed[0]})) -join [Environment]::NewLine
}
$text = $text -replace '\\\r?\n[ \t]+', ''
$lines = @($text -split '\r?\n' | Where-Object { $_.Trim().Length -ne 0 })
if ($lines.Count -ne 5 -or $lines[0] -ne 'Windows Registry Editor Version 5.00' -or $lines[1] -ne $expectedHeader) {
    throw 'Refused: the export must contain exactly the known synthetic fixture key and three values.'
}
$rows = $lines[2..4]
foreach ($allowed in $valueSets) {
    if (@($rows | Where-Object { $_ -in $allowed.Allowed }).Count -ne 1) { throw 'Refused: fields do not match the synthetic fixture.' }
}
$id = [Guid]::NewGuid().ToString('N')
$path = "Software\AitoolsRegistryExportCheck_$id"
$export = Join-Path ([IO.Path]::GetTempPath()) "aitools-reg-export-$id.reg"
$root = [Microsoft.Win32.Registry]::CurrentUser
$written = $false
$imported = $false
try {
    $temp = [IO.File]::Open($export, [IO.FileMode]::CreateNew)
    $written = $true
    try {
        $encoding = [Text.UnicodeEncoding]::new($false, $true, $true)
        $writer = [IO.StreamWriter]::new($temp, $encoding)
        try {
            $writer.WriteLine('Windows Registry Editor Version 5.00')
            $writer.WriteLine()
            $writer.WriteLine("[HKEY_CURRENT_USER\$path]")
            $rows | ForEach-Object { $writer.WriteLine($_) }
            $writer.WriteLine()
        } finally { $writer.Dispose() }
    } finally { $temp.Dispose() }
    if ($root.OpenSubKey($path)) { throw 'A generated synthetic key unexpectedly exists.' }
    $imported = $true
    & "$env:SystemRoot\System32\reg.exe" import $export | Out-Null
    if ($LASTEXITCODE) { throw "Windows rejected the fixture export: $LASTEXITCODE" }
    $key = $root.OpenSubKey($path)
    if (!$key) { throw 'Windows did not create the isolated fixture.' }
    try {
        if ($key.GetValue('DisplayName') -cne $expectedName -or $key.GetValueKind('DisplayName') -ne 'String' -or
            $key.GetValue('FixtureDword') -ne 74565 -or $key.GetValueKind('FixtureDword') -ne 'DWord' -or
            [string]::Join(',', $key.GetValue('FixtureBinary')) -ne '9,8,7,0' -or $key.GetValueKind('FixtureBinary') -ne 'Binary') {
            throw 'Imported synthetic values or types differ.'
        }
    } finally { $key.Dispose() }
    'PASS: Windows round-tripped the isolated String, DWORD and Binary fixture values.'
} finally {
    if ($imported) { $root.DeleteSubKey($path, $false) }
    if ($written) { Remove-Item -LiteralPath $export }
}
