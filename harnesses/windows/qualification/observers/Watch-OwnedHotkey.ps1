# SPDX-License-Identifier: MIT
<#
.SYNOPSIS
Observes one fixed native WM_HOTKEY receipt in an isolated synthetic guest.
.DESCRIPTION
Requires explicit synthetic-guest consent and a read-only Print Screen setting
precondition. Registers only the chosen fixed chord and observes only its own
message-only HWND. No global input monitoring, input synthesis, capture or
registry writes. See README.md before running.
#>
param(
 [Parameter(Mandatory)][switch]$ConfirmSyntheticGuest,
 [Parameter(Mandatory)][ValidateSet('PrintScreen','CtrlShiftF9')][string]$Chord,
 [Parameter(Mandatory)][ValidateSet('absent','off','on')][string]$ExpectedPrintScreenSetting,
 [ValidateRange(3,30)][int]$TimeoutSeconds=12
)
$ErrorActionPreference='Stop'
if(!$ConfirmSyntheticGuest){throw 'Explicit synthetic guest confirmation required.'}
# Match the qualification lab's ordinary-user offline guest admission. The
# controller must also check clipboard, drag/drop, sharing and passthrough.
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
# Observe this one known setting, never create or change it. F9 uses the same
# explicit precondition so A/B comparisons record equivalent system state.
$key=[Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Control Panel\Keyboard',$false)
try {
 $actual='absent'
 $name='PrintScreenKeyForSnippingEnabled'
 if($null -ne $key -and $key.GetValueNames() -contains $name){
  if($key.GetValueKind($name) -ne [Microsoft.Win32.RegistryValueKind]::DWord){throw 'Unrecognized Print Screen setting type.'}
  $value=$key.GetValue($name)
  if($value -eq 0){$actual='off'}elseif($value -eq 1){$actual='on'}else{throw 'Unrecognized Print Screen setting value.'}
 }
}finally{if($null -ne $key){$key.Dispose()}}
if($actual -ne $ExpectedPrintScreenSetting){throw 'Print Screen precondition differs; no registration attempted.'}
Add-Type -AssemblyName System.Windows.Forms
Add-Type -ReferencedAssemblies System.Windows.Forms -TypeDefinition @"
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

public static class OwnedHotkeyObserver {
 const uint WM_HOTKEY=0x0312, PM_REMOVE=0x0001, MOD_NOREPEAT=0x4000;
 const int Id=1;
 [StructLayout(LayoutKind.Sequential)] struct MSG {
  public IntPtr hwnd; public uint message; public UIntPtr wParam;
  public IntPtr lParam; public uint time; public int x,y; public uint lPrivate;
 }
 [DllImport("user32.dll",SetLastError=true)] static extern bool RegisterHotKey(IntPtr h,int id,uint mods,uint vk);
 [DllImport("user32.dll",SetLastError=true)] static extern bool UnregisterHotKey(IntPtr h,int id);
 [DllImport("user32.dll")] static extern bool PeekMessage(out MSG msg,IntPtr h,uint min,uint max,uint remove);

 public sealed class Receipt {
  public bool Registered; public int? RegisterError;
  public bool Delivered; public uint? ReceivedTuple;
  public bool? Released; public int? ReleaseError;
  public int IgnoredOwnIdTuple; public bool MessageLimitReached;
  public long ElapsedMs;
 }
 sealed class OwnWindow : NativeWindow {
  public OwnWindow(){CreateHandle(new CreateParams {Caption="OwnedFixedChordObserver",Parent=new IntPtr(-3)});}
 }
 // Pure validation used by source checks; accepts no arbitrary key choice.
 public static bool Matches(string chord,uint tuple){
  uint mods,vk;
  if(chord=="PrintScreen"){mods=0;vk=0x2c;}
  else if(chord=="CtrlShiftF9"){mods=0x0006;vk=0x78;}
  else{return false;}
  return (tuple & 0xffffu & ~MOD_NOREPEAT)==mods && (tuple >> 16)==vk;
 }
 public static Receipt Run(string chord,int timeoutSeconds) {
  if(timeoutSeconds<3 || timeoutSeconds>30) throw new ArgumentOutOfRangeException("timeoutSeconds");
  uint mods,vk;
  if(chord=="PrintScreen"){mods=0;vk=0x2c;}
  else if(chord=="CtrlShiftF9"){mods=0x0006;vk=0x78;}
  else{throw new ArgumentException("Unsupported chord.");}
  Receipt r=new Receipt();
  Stopwatch clock=Stopwatch.StartNew();
  OwnWindow own=new OwnWindow();
  try {
   r.Registered=RegisterHotKey(own.Handle,Id,mods|MOD_NOREPEAT,vk);
   if(!r.Registered){r.RegisterError=Marshal.GetLastWin32Error();return r;}
   Console.Error.WriteLine("READY: press the selected fixed test chord once in the synthetic guest.");
   clock.Restart();
   int inspected=0;
   while(clock.ElapsedMilliseconds < timeoutSeconds*1000L) {
    MSG packet;
    // Restrict retrieval by owned HWND AND WM_HOTKEY. No thread-wide keyboard
    // polling, global hook, keyboard-state query, foreign window enumeration
    // or dispatch of unrelated message contents.
    if(!PeekMessage(out packet,own.Handle,WM_HOTKEY,WM_HOTKEY,PM_REMOVE)){
     Thread.Sleep(10);continue;
    }
    if(++inspected>32){r.MessageLimitReached=true;break;}
    if(packet.hwnd!=own.Handle || packet.message!=WM_HOTKEY || packet.wParam.ToUInt64()!=(ulong)Id)continue;
    uint tuple=unchecked((uint)packet.lParam.ToInt64());
    if(!Matches(chord,tuple)){r.IgnoredOwnIdTuple++;continue;}
    r.Delivered=true;
    r.ReceivedTuple=tuple; // Only the allowlisted tuple matching our own ID.
    break;
   }
   return r;
  }finally{
   try {
    if(r.Registered){
     bool released=UnregisterHotKey(own.Handle,Id);
     int? failure=released?(int?)null:Marshal.GetLastWin32Error();
     r.Released=released;r.ReleaseError=failure;
    }
   }finally{r.ElapsedMs=clock.ElapsedMilliseconds;own.DestroyHandle();}
  }
 }
}
"@
$result=[OwnedHotkeyObserver]::Run($Chord,$TimeoutSeconds)
[ordered]@{
 schema=1
 chord=$Chord
 print_screen_setting=$actual
 duration_seconds=$TimeoutSeconds
 elapsed_ms=$result.ElapsedMs
 registered=$result.Registered
 register_error=$result.RegisterError
 received=$result.Delivered
 received_tuple=if($result.Delivered){'0x{0:X8}' -f $result.ReceivedTuple}else{$null}
 ignored_own_id_tuple=$result.IgnoredOwnIdTuple
 message_limit_reached=$result.MessageLimitReached
 released=$result.Released
 release_error=$result.ReleaseError
} | ConvertTo-Json -Compress
# An unavailable registration or missing receipt is a real negative result.
# Return 1 for a failed/unfinished probe or unsuccessful native cleanup.
if(!$result.Registered -or !$result.Delivered -or $result.Released -ne $true){exit 1}
exit 0
