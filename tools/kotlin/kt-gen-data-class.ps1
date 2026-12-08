[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ClassName,
    [Parameter(Mandatory = $true)][string]$JsonPath
)
$ErrorActionPreference = 'Stop'
$obj = Get-Content $JsonPath -Raw | ConvertFrom-Json
$lines = @('package com.aitools.model', '', "data class $ClassName(")
foreach ($p in $obj.PSObject.Properties) {
    $t = switch ($p.Value.GetType().Name) {
        'Boolean' { 'Boolean' }
        'Int64'   { 'Long' }
        'Int32'   { 'Int' }
        'Double'  { 'Double' }
        default   { 'String' }
    }
    $lines += "    val $($p.Name): $t,"
}
$lines += ')'
$lines -join "`n"
