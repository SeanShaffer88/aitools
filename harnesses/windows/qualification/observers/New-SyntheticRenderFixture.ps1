# SPDX-License-Identifier: MIT
# Synthetic, visible GUI fixture to demonstrate detection of a brief first
# authoring frame vs a gated render. Compile in the disposable guest only.
param([Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
# Guest-only admission mirrors WQLAB ordinary-user scope. Host-side isolation
# (NIC removal, shared folders, clipboard, drag/drop, USB) still needs review.
$os=Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$system=Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\SystemInformation'
$identity=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if([int]$os.CurrentBuildNumber -lt 22000 -or $system.SystemProductName -cne 'VirtualBox' -or
   $env:PROCESSOR_ARCHITECTURE -cne 'AMD64' -or ![Environment]::UserInteractive -or
   $identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){
 throw 'Offline interactive ordinary-user Windows 11 x64 VirtualBox only.'
}
$net=@([Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object {
 ($_.OperationalStatus -eq 'Up' -and $_.NetworkInterfaceType -ne 'Loopback') -or
 $_.NetworkInterfaceType -in @('Ethernet','Wireless80211')
})
if($net.Count){throw 'Remove network adapters and disconnect all non-loopback networking.'}
if(Test-Path -LiteralPath $Output){throw 'Refuse existing fixture binary.'}
$parent=Get-Item -LiteralPath (Split-Path -Parent ([IO.Path]::GetFullPath($Output)))
if(!$parent.PSIsContainer){throw 'Existing ordinary output parent required.'}
$ancestor=$parent
while($null -ne $ancestor){
 if($ancestor.Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Reparse point in output ancestry.'}
 $ancestor=$ancestor.Parent
}
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
Add-Type -ReferencedAssemblies System.Windows.Forms,System.Drawing -OutputAssembly $Output -OutputType WindowsApplication -TypeDefinition @"
using System;
using System.Drawing;
using System.Windows.Forms;
public class SyntheticRenderFixture {
 [STAThread] public static void Main(string[] args){
  Application.EnableVisualStyles();
  bool flash=args.Length>0&&args[0]=="flash";
  Form f=new Form{Text="Synthetic first-render control",Size=new Size(500,280),StartPosition=FormStartPosition.CenterScreen};
  Label screen=new Label{Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter,Font=new Font("Segoe UI",22,FontStyle.Bold)};
  f.Controls.Add(screen);
  Action progress=()=>{screen.BackColor=Color.FromArgb(35,70,110);screen.ForeColor=Color.White;screen.Text="CONTROL: INSTALLER PROGRESS";screen.Refresh();};
  if(flash){screen.BackColor=Color.Gold;screen.ForeColor=Color.Black;screen.Text="CONTROL: AUTHORING FLASH";}else progress();
  Timer change=new Timer{Interval=200};change.Tick+=(s,e)=>{change.Stop();progress();};
  Timer finish=new Timer{Interval=1800};finish.Tick+=(s,e)=>{finish.Stop();f.Close();};
  f.Shown+=(s,e)=>{if(flash)change.Start();finish.Start();};
  Application.Run(f);
 }
}
"@
Get-FileHash -LiteralPath $Output -Algorithm SHA256
