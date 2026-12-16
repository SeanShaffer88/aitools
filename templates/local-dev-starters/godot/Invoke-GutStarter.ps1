param([switch]$NegativeControl, [string]$Godot)
$ErrorActionPreference='Stop'
if (-not $Godot) {
  $Godot = (Get-Command 'godot.cmd').Source
}
$version = & $Godot --version
if ($LASTEXITCODE -ne 0 -or $version -notmatch '^4\.7\.') {
  throw "This starter was prepared for Godot 4.7.x; got $version"
}
$reportDir = Join-Path $PSScriptRoot ('reports\run-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $reportDir | Out-Null
$report = Join-Path $reportDir 'gut.xml'
$before = $env:TOOLBOX_GUT_NEGATIVE
try {
  $env:TOOLBOX_GUT_NEGATIVE = if ($NegativeControl) { '1' } else { '0' }
  & $Godot --headless --path $PSScriptRoot --editor --import
  if ($LASTEXITCODE -ne 0) { throw "Godot import failed with code $LASTEXITCODE" }
  & $Godot --headless --path $PSScriptRoot -s addons/gut/gut_cmdln.gd -gdir=res://tests -gexit "-gjunit_xml_file=$report"
  $runCode = $LASTEXITCODE
  if (!(Test-Path -LiteralPath $report -PathType Leaf)) { throw "No new JUnit report; Godot exit $runCode" }
  [xml]$xml = Get-Content -Raw -LiteralPath $report
  $cases = @($xml.SelectNodes('//testcase'))
  if ($cases.Count -ne 2) { throw "Expected 2 test cases; got $($cases.Count)" }
  foreach ($name in 'test_lower_bound', 'test_upper_bound') {
    if (@($cases | Where-Object { $_.GetAttribute('name') -ceq $name }).Count -ne 1) { throw "Expected one result for $name" }
  }
  if ($xml.SelectNodes('//testcase/skipped | //testcase/error').Count -ne 0) { throw 'Unexpected skipped or error result' }
  $failed = @($xml.SelectNodes('//testcase[failure]'))
  if ($NegativeControl) {
    if ($runCode -eq 0 -or $failed.Count -ne 1 -or $failed[0].GetAttribute('name') -cne 'test_upper_bound') { throw 'Negative control did not detect the expected failure' }
    "Negative control passed: test_upper_bound failed as expected (Godot exit $runCode). Report: $report"
  } else {
    if ($runCode -ne 0 -or $failed.Count -ne 0) { throw "GUT test run failed; see $report" }
    "2 expected cases passed. Report: $report"
  }
} finally {
  $env:TOOLBOX_GUT_NEGATIVE = $before
}
