# Windows PowerShell 5.1/7 read-only synthetic terminal exporter.
param(
 [Parameter(Mandatory)][string]$Root,
 [Parameter(Mandatory)][string]$Name,
 [Parameter(Mandatory)][string]$Sha256,
 [Parameter(Mandatory)][switch]$Synthetic
)
$ErrorActionPreference='Stop'
if(!$Synthetic -or $Name -cnotmatch '^[a-z0-9][a-z0-9._-]{0,63}$' -or $Name.EndsWith('.') -or
 ($Name.Split('.')[0] -cmatch '^(con|prn|aux|nul|com[1-9]|lpt[1-9])$') -or
 $Sha256 -notmatch '^[0-9a-fA-F]{64}$' -or $Sha256 -eq ('0'*64)){throw 'Explicit ordinary synthetic leaf and SHA-256 required.'}
# Refuse relative, UNC, device, alternate stream and nonfixed paths before I/O.
if($Root -notmatch '^[A-Za-z]:\\[^\\]' -or $Root.Substring(2).Contains(':') -or
 $Root.Contains('/') -or $Root -match '(?:^|\\)\.\.?(?:\\|$)'){throw 'Use an absolute fixed-drive synthetic root.'}
if(@($Root -split '\\' | Where-Object {$_ -match '[. ]$'}).Count){throw 'Ambiguous directory component.'}
$rootPath=[IO.Path]::GetFullPath($Root)
if($rootPath -cne $Root.TrimEnd('\')){throw 'Ambiguous root spelling.'}
$drive=[IO.DriveInfo]::new($rootPath.Substring(0,3))
if($drive.DriveType -ne [IO.DriveType]::Fixed){throw 'Fixed local drive required.'}
$dir=Get-Item -LiteralPath $rootPath -Force
while($null -ne $dir){
 # DirectoryInfo.Parent is a native .NET object without provider PSIsContainer.
 if($dir -isnot [IO.DirectoryInfo] -or !($dir.Attributes -band [IO.FileAttributes]::Directory) -or ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint)){throw 'Linked evidence directory refused.'}
 $dir=$dir.Parent
}
$file=Join-Path $rootPath $Name
$item=Get-Item -LiteralPath $file -Force
if($item.PSIsContainer -or $item.LinkType -eq 'HardLink' -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $item.Length -lt 1 -or $item.Length -gt 8192){throw 'Ordinary bounded evidence file required.'}
# Hold the exact open file, deny write/delete sharing until digest computed.
$stream=[IO.File]::Open($file,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
try{
 $len=$stream.Length
 if($len -lt 1 -or $len -gt 8192 -or $len -ne $item.Length){throw 'Evidence length changed.'}
 $bytes=New-Object byte[] ([int]$len);$offset=0
 while($offset -lt $len){
  $n=$stream.Read($bytes,$offset,[int]$len-$offset)
  if($n -le 0){throw 'Evidence read truncated.'}
  $offset+=$n
 }
 if($stream.ReadByte() -ne -1 -or $stream.Length -ne $len){throw 'Evidence changed during read.'}
 $algorithm=[Security.Cryptography.SHA256]::Create()
 try{$actual=([BitConverter]::ToString($algorithm.ComputeHash($bytes))).Replace('-','').ToLowerInvariant()}finally{$algorithm.Dispose()}
 if($actual -cne $Sha256.ToLowerInvariant()){throw 'Independent evidence digest mismatch.'}
}finally{$stream.Dispose()}
$encoded=[Convert]::ToBase64String($bytes)
$count=[int][Math]::Ceiling($encoded.Length/64.0)
Write-Output "EVIDENCE_FILE $Name"
Write-Output "EVIDENCE_BYTES $len"
Write-Output "EVIDENCE_B64 $($encoded.Length)"
Write-Output ("EVIDENCE_CHUNKS {0:D3}" -f $count)
Write-Output "EVIDENCE_SHA256 $actual"
for($i=0;$i -lt $count;$i++){
 $start=$i*64;$chunk=$encoded.Substring($start,[Math]::Min(64,$encoded.Length-$start))
 Write-Output ("C{0:D3}/{1:D3}:{2:D2}:{3}" -f ($i+1),$count,$chunk.Length,$chunk)
}
Write-Output "EVIDENCE_END $Name"
