# SPDX-License-Identifier: MIT
# Static-only: parses source and compiles declarations; never invokes observer/control code.
param([string]$Source=$PSScriptRoot)
$ErrorActionPreference='Stop'
$src=Get-Item -LiteralPath $Source
$files=@('Watch-InstallerConsoles.ps1','Run-ConsoleObserverControl.ps1','Watch-FirstVisibleRender.ps1','New-SyntheticRenderFixture.ps1')
foreach($name in $files){
 $file=Join-Path $src.FullName $name
 $tokens=$null;$errors=$null
 $ast=[Management.Automation.Language.Parser]::ParseFile($file,[ref]$tokens,[ref]$errors)
 if($errors.Count){throw "$name parse errors: $errors"}
 $body=[IO.File]::ReadAllText($file)
 foreach($required in @('VirtualBox','UserInteractive','AMD64','WindowsBuiltInRole','NetworkInterface')){if(!$body.Contains($required)){throw "Missing gate $required in $name"}}
 if($body -match 'GetWindowText|\\"title\\"|Get-WmiObject.*Win32_Process|Get-Clipboard|GetAsyncKeyState'){throw "Unexpected metadata/input collection in $name"}
 Write-Output "PARSE_PRIVACY_GATE_OK $name"
 $m=[regex]::Match($body,'(?s) -TypeDefinition @"\r?\n(.*?)\r?\n"@')
 if(!$m.Success){if($name -ne 'Run-ConsoleObserverControl.ps1'){throw "Missing C# source $name"};continue}
 $csharp=$m.Groups[1].Value
 if($name -eq 'Watch-FirstVisibleRender.ps1'){Add-Type -AssemblyName System.Drawing;Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition $csharp}
 elseif($name -eq 'New-SyntheticRenderFixture.ps1'){Add-Type -AssemblyName System.Windows.Forms,System.Drawing;Add-Type -ReferencedAssemblies System.Windows.Forms,System.Drawing -TypeDefinition $csharp}
 else{Add-Type -TypeDefinition $csharp}
 Write-Output "EMBEDDED_CSHARP_COMPILE_OK $name"
 if($name -like 'Watch-*'){
  # Test only the reviewed admission function and create-new file helper;
  # never call the enclosing script, Session, Run, or native window APIs.
  $fn=$ast.Find({param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Get-EmptyObserverScratch'},$false)
  if(!$fn){throw 'Missing exact scratch admission function'}
  . ([scriptblock]::Create($fn.Extent.Text))
  $test=Join-Path ([IO.Path]::GetTempPath()) ('ObserverSourceCheck-'+[guid]::NewGuid().ToString('N'))
  $dir=[IO.Directory]::CreateDirectory($test)
  $sample=Join-Path $dir.FullName 'contact-01.png'
  $link=Join-Path $dir.FullName 'contact-link.png'
  $realDir=Join-Path $dir.FullName 'empty'
  $junction=Join-Path $dir.FullName 'alias'
  function Refused([scriptblock]$Action,[string]$Expected){$failed=$false;try{& $Action|Out-Null}catch{if($_.Exception.ToString() -notmatch $Expected){throw};$failed=$true};if(!$failed){throw 'Expected refusal'}}
  try{
   [void](Get-EmptyObserverScratch $dir.FullName)
   [IO.File]::WriteAllText($sample,'SYNTHETIC_SENTINEL');$before=(Get-FileHash -LiteralPath $sample).Hash
   Refused {Get-EmptyObserverScratch $dir.FullName} 'entirely empty'
   [IO.File]::SetAttributes($sample,[IO.FileAttributes]::Hidden)
   Refused {Get-EmptyObserverScratch $dir.FullName} 'entirely empty'
   [IO.File]::SetAttributes($sample,[IO.FileAttributes]::Normal)
   $type=if($name -eq 'Watch-FirstVisibleRender.ps1'){[FirstRenderRecorder]}else{[InstallerConsoleObserver]}
   $open=$type.GetMethod('OpenNew',[Reflection.BindingFlags]'NonPublic,Static')
   if(!$open){throw 'Missing create-new helper'}
   Refused {$stream=$open.Invoke($null,[object[]]@([string]::Copy($sample)));$stream.Dispose()} 'IOException'
   [void](New-Item -ItemType HardLink -Path $link -Target $sample)
   Refused {$stream=$open.Invoke($null,[object[]]@([string]::Copy($link)));$stream.Dispose()} 'IOException'
   if((Get-FileHash -LiteralPath $sample).Hash -ne $before){throw 'Synthetic contact sentinel changed'}
   [IO.File]::Delete($link);[IO.File]::Delete($sample)
   $newPath=Join-Path $dir.FullName 'new.json'
   $stream=$open.Invoke($null,[object[]]@([string]::Copy($newPath)));$stream.Dispose()
   if(!(Test-Path -LiteralPath $newPath)){throw 'Create-new positive failed'}
   [IO.File]::Delete($newPath)
   [void][IO.Directory]::CreateDirectory($realDir)
   [void](New-Item -ItemType Junction -Path $junction -Target $realDir)
   Refused {Get-EmptyObserverScratch $junction} 'Reparse point'
   Refused {$stream=$open.Invoke($null,[object[]]@([string]::Copy((Join-Path $junction 'forbidden.json'))));$stream.Dispose()} 'IOException'
   if(Test-Path -LiteralPath (Join-Path $realDir 'forbidden.json')){throw 'Output crossed junction'}
   Write-Output "SCRATCH_ADMISSION_CREATE_NEW_OK $name (empty, ordinary/hidden contact, hardlink, junction, new output)"
  }finally{
   # These are exact unique synthetic leaves, never recursive deletion.
   if(Test-Path -LiteralPath $junction){[IO.Directory]::Delete($junction)}
   if(Test-Path -LiteralPath $realDir){[IO.Directory]::Delete($realDir)}
   if(Test-Path -LiteralPath $link){[IO.File]::Delete($link)}
   if(Test-Path -LiteralPath $sample){[IO.File]::SetAttributes($sample,[IO.FileAttributes]::Normal);[IO.File]::Delete($sample)}
   if(Test-Path -LiteralPath (Join-Path $dir.FullName 'new.json')){[IO.File]::Delete((Join-Path $dir.FullName 'new.json'))}
   [IO.Directory]::Delete($dir.FullName)
  }
 }
}
Write-Output 'SOURCE_AND_FILESYSTEM_ONLY PASS 4 syntax/privacy/guard checks, 3 embedded C# compiles, 2 exact isolated scratch/create-new checks; no script invocation, no API hook, no window/sample/fixture or target process launched.'
