#requires -Version 7.0
[CmdletBinding()]
param([string]$ScratchParent=[IO.Path]::GetTempPath())
$ErrorActionPreference='Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;
public static class SyntheticNtfsRename {
 [StructLayout(LayoutKind.Sequential)]
 struct Rename { public uint Flags; public IntPtr Parent; public uint PathBytes; public ushort First; }
 [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
 static extern SafeFileHandle CreateFileW(string path, uint access, uint share, IntPtr security, uint creation, uint flags, IntPtr template);
 [DllImport("kernel32.dll", SetLastError=true)]
 static extern bool SetFileInformationByHandle(SafeFileHandle file, int info, IntPtr buffer, int size);
 [DllImport("kernel32.dll", SetLastError=true)]
 static extern bool GetFileInformationByHandleEx(SafeFileHandle file, int info, [Out] byte[] bytes, uint length);
 public static string Identity(string path) {
    using (var f=CreateFileW(path,0x80,1,IntPtr.Zero,3,0x200000,IntPtr.Zero)) {
       byte[] record=new byte[24];
       if(f.IsInvalid || !GetFileInformationByHandleEx(f,18,record,24))
           throw new InvalidOperationException("Cannot query the scratch file identity");
       return BitConverter.ToString(record).Replace("-","");
    }
 }
 public static int TryNoReplace(string source, string parent) {
    using (var s=CreateFileW(source,0x10080,1,IntPtr.Zero,3,0x200000,IntPtr.Zero))
    using (var d=CreateFileW(parent,0x80,3,IntPtr.Zero,3,0x2200000,IntPtr.Zero)) {
       if (s.IsInvalid || d.IsInvalid) throw new InvalidOperationException("Cannot hold both scratch handles");
       byte[] name=Encoding.Unicode.GetBytes(System.IO.Path.Combine(parent,"moved.bin"));
       int start=Marshal.OffsetOf(typeof(Rename),"First").ToInt32();
       int size=Math.Max(Marshal.SizeOf(typeof(Rename)),start+name.Length+2);
       IntPtr b=Marshal.AllocHGlobal(size);
       try {
           Marshal.Copy(new byte[size],0,b,size);
           Marshal.WriteInt32(b,Marshal.OffsetOf(typeof(Rename),"PathBytes").ToInt32(),name.Length);
           Marshal.Copy(name,0,IntPtr.Add(b,start),name.Length);
           return SetFileInformationByHandle(s,3,b,size) ? 0 : Marshal.GetLastWin32Error();
       } finally { Marshal.FreeHGlobal(b); }
    }
 }
}
'@
if(!$IsWindows -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64'){throw 'Use Windows x64 PowerShell'}
if($ScratchParent -notmatch '^[a-zA-Z]:\\'){throw 'Use an absolute local drive path'}
$ancestor=Get-Item -LiteralPath $ScratchParent -Force
if(!$ancestor.PSIsContainer){throw 'Scratch parent must be a directory'}
$parent=$ancestor.FullName
while($ancestor){
 if($ancestor.Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Scratch parent must not be redirected'}
 $ancestor=$ancestor.Parent
}
if((Get-Volume -FilePath $parent).FileSystem -ne 'NTFS'){throw 'Trial requires NTFS'}
$root=Join-Path $parent ('ntfs-rename-probe-'+[guid]::NewGuid().ToString('N'))
$null=New-Item -ItemType Directory -Path $root
$root=(Resolve-Path -LiteralPath $root).ProviderPath
$srcDir=Join-Path $root 'src';$dstDir=Join-Path $root 'dst'
$null=New-Item -ItemType Directory -Path $srcDir,$dstDir
$src=Join-Path (Resolve-Path -LiteralPath $srcDir).ProviderPath 'original.bin'
$dst=Join-Path (Resolve-Path -LiteralPath $dstDir).ProviderPath 'moved.bin'
foreach($p in $src,$dst){if(!$p.StartsWith("$root\",[StringComparison]::OrdinalIgnoreCase)){throw 'Scratch path outside trial'}}
[IO.File]::WriteAllText($src,'rename fixture')
[IO.File]::WriteAllText($dst,'different collision fixture')
$m=[Text.Encoding]::ASCII.GetBytes("[ZoneTransfer]"+[char]13+[char]10+"ZoneId=3"+[char]13+[char]10)
Set-Content -LiteralPath $src -Stream Zone.Identifier -AsByteStream -Value $m
$srcHash=(Get-FileHash -LiteralPath $src).Hash
$dstHash=(Get-FileHash -LiteralPath $dst).Hash
$mt=(Get-Item -LiteralPath $src).LastWriteTimeUtc
$id0=[SyntheticNtfsRename]::Identity($src)
$collide=[SyntheticNtfsRename]::TryNoReplace($src,$dstDir)
if($collide -notin 80,183 -or (Get-FileHash -LiteralPath $src).Hash -ne $srcHash -or (Get-FileHash -LiteralPath $dst).Hash -ne $dstHash){throw "No-replace collision condition did not match (code $collide)"}
$park=Join-Path $root 'parked-sentinel.bin'
Move-Item -LiteralPath $dst -Destination $park
$result=[SyntheticNtfsRename]::TryNoReplace($src,$dstDir)
if($result -ne 0){throw "Rename probe did not pass (Win32 code $result)"}
if((Test-Path -LiteralPath $src) -or (Get-FileHash -LiteralPath $dst).Hash -ne $srcHash -or (Get-FileHash -LiteralPath $park).Hash -ne $dstHash -or (Get-Item -LiteralPath $dst).LastWriteTimeUtc -ne $mt){throw 'Unexpected file state'}
if([Convert]::ToBase64String((Get-Content -LiteralPath $dst -Stream Zone.Identifier -AsByteStream -Raw)) -cne [Convert]::ToBase64String($m)){throw 'Named stream not preserved'}
if([SyntheticNtfsRename]::Identity($dst) -cne $id0){throw 'File object identity changed'}
@{identityPreserved=$true;scratch=$root;nativeResult=$result;collision=$collide;originMarkerPreserved=$true;lastWritePreserved=$true;sha256=$srcHash;sourceAbsent=$true;sentinelRetained=$true;hostBuild=(Get-CimInstance Win32_OperatingSystem).BuildNumber}|ConvertTo-Json
