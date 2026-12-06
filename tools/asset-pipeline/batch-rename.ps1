[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory whose files should be renamed.')]
    [string]$Path,
    [Parameter(HelpMessage = 'New name prefix, e.g. walk_. Result: walk_0001.png, walk_0002.png ...')]
    [string]$Prefix = 'frame_',
    [Parameter(HelpMessage = 'First index number.')]
    [int]$Start = 1,
    [Parameter(HelpMessage = 'Zero-padded width of the index, e.g. 4 -> 0001.')]
    [int]$Padding = 4,
    [Parameter(HelpMessage = 'Only rename files matching these extensions (default: images).')]
    [string[]]$Include = @('*.png', '*.jpg', '*.jpeg', '*.webp')
)

$ErrorActionPreference = 'Stop'

$root = (Resolve-Path -Path $Path).Path
$files = Get-ChildItem -Path $root -File -Include $Include | Sort-Object Name
if ($files.Count -eq 0) { Write-Warning "No matching files in $root"; exit 0 }

$i = $Start
foreach ($f in $files) {
    $newName = "$Prefix$($i.ToString("D$Padding"))$($f.Extension)"
    if ($newName -eq $f.Name) { $i++; continue }
    if ($PSCmdlet.ShouldProcess($f.FullName, "rename -> $newName")) {
        Rename-Item -Path $f.FullName -NewName $newName
        Write-Host "$($f.Name) -> $newName"
    }
    $i++
}
