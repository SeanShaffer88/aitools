# Fixed synthetic native Windows smoke, not a general installer/application runner.
param(
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$ExpectedSha256,
    [switch]$SerialReceipt
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
function Require([bool]$Condition,[string]$Why){ if(!$Condition){throw $Why} }
# Refuse a real host, elevated session, running network, or mutable source.
$os=Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$system=Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\SystemInformation'
$identity=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
Require ([int]$os.CurrentBuildNumber -ge 22000 -and $system.SystemProductName -ceq 'VirtualBox' -and
    $env:PROCESSOR_ARCHITECTURE -ceq 'AMD64' -and [Environment]::UserInteractive -and
    !$identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) 'Offline interactive ordinary-user Windows 11 x64 VirtualBox only.'
$net=@([Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object {
    $_.OperationalStatus -eq 'Up' -and $_.NetworkInterfaceType -ne 'Loopback'
})
Require (!$net.Count) 'Networking must be disconnected.'
$opt=[IO.DriveInfo]::new($PSScriptRoot.Substring(0,2))
Require ($opt.DriveType -eq [IO.DriveType]::CDRom -and $opt.VolumeLabel -ceq 'WQLAB') 'Read-only WQLAB optical fixture required.'
$actual=(Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant()
Require ($actual -ceq $ExpectedSha256.ToLowerInvariant()) 'Fixture bytes do not match reviewed SHA-256.'
# All writes are to a new dedicated leaf below the guest ordinary account.
$parent=Get-Item -LiteralPath $env:LOCALAPPDATA
$ancestor=$parent
while($null -ne $ancestor){
    Require (!(($ancestor.Attributes -band [IO.FileAttributes]::ReparsePoint))) 'Reparse point in scratch ancestry.'
    $ancestor=$ancestor.Parent
}
$run=[Guid]::NewGuid().ToString('N')
$scratch=Join-Path $parent.FullName "WindowsQualificationLab-$run"
Require (!(Test-Path -LiteralPath $scratch)) 'Scratch already exists.'
[void][IO.Directory]::CreateDirectory($scratch)
$receipt=Join-Path $scratch 'native-smoke.json'
$rows=New-Object 'System.Collections.Generic.List[object]'
function Observe([string]$Id,[string]$Observation,[string]$Detail) {
    $rows.Add([pscustomobject]@{id=$Id;kind='synthetic';observation=$Observation;detail=$Detail})
}
try {
    # Invented, non-executable payloads: this exercises fixture persistence, not MSI/PAF.
    $old=Join-Path $scratch 'old';[void][IO.Directory]::CreateDirectory($old)
    $data=Join-Path $old 'Data';[void][IO.Directory]::CreateDirectory($data)
    $marker=Join-Path $data 'record.txt';[IO.File]::WriteAllText($marker,'synthetic record')
    $hash=(Get-FileHash -LiteralPath $marker).Hash
    $payload=Join-Path $old 'payload.txt';[IO.File]::WriteAllText($payload,'version 1')
    [IO.File]::WriteAllText($payload,'version 2')
    Require ((Get-FileHash -LiteralPath $marker).Hash -ceq $hash) 'Synthetic data changed on modeled upgrade.'
    $moved=Join-Path $scratch 'moved'
    [IO.Directory]::Move($old,$moved)
    Require (!(Test-Path -LiteralPath $old) -and (Get-FileHash -LiteralPath (Join-Path $moved 'Data\record.txt')).Hash -ceq $hash) 'Modeled relocation failed.'
    Observe 'synthetic-persistence' 'pass' 'Invented data retained across modeled payload replacement and relocation; not an installer test.'
    # One native window owned by this process; no global hooks or hotkeys.
    Add-Type -AssemblyName System.Windows.Forms,System.Drawing
    Add-Type -ReferencedAssemblies System.Windows.Forms,System.Drawing,Accessibility -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using System.Drawing;

public sealed class QualificationSmoke : Form {
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr hwnd);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint pid);
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd,uint msg,IntPtr wp,IntPtr lp);
    [DllImport("kernel32.dll")] static extern uint GetCurrentProcessId();
    const uint WM_HOTKEY=0x0312;
    readonly Button button=new Button();
    readonly Timer timer=new Timer();
    public uint Dpi;
    public int DispatchCount;
    public bool OwnerMatched, AccessibleNameMatched, NativeVisible;
    public QualificationSmoke(){
        Text="Synthetic qualification fixture";
        StartPosition=FormStartPosition.CenterScreen;
        ClientSize=new Size(340,160);
        button.Text="Fixture control";
        button.AccessibleName="Synthetic fixture control";
        button.Location=new Point(30,30);
        button.Size=new Size(240,50);
        Controls.Add(button);
        Shown+=(sender,args)=>{
            try {
                uint pid;GetWindowThreadProcessId(Handle,out pid);
                OwnerMatched=pid==GetCurrentProcessId();
                if(!OwnerMatched)throw new InvalidOperationException();
                NativeVisible=Visible;
                Dpi=GetDpiForWindow(Handle);
                AccessibleNameMatched=button.AccessibilityObject.Name=="Synthetic fixture control";
                // No registration or global input; owned HWND only.
                SendMessage(Handle,WM_HOTKEY,new IntPtr(7),new IntPtr(44*65536));
                SendMessage(Handle,WM_HOTKEY,new IntPtr(7),new IntPtr(44*65536));
            } finally {timer.Interval=1200;timer.Start();}
        };
        timer.Tick+=(sender,args)=>{timer.Stop();Close();};
    }
    protected override void WndProc(ref Message m){
        if(m.Msg==WM_HOTKEY && m.WParam.ToInt64()==7)DispatchCount++;
        base.WndProc(ref m);
    }
    public static QualificationSmoke Run(){
        using(var f=new QualificationSmoke()){Application.Run(f);return f;}
    }
}
"@
    $native=[QualificationSmoke]::Run()
    Require ($native.OwnerMatched -and $native.NativeVisible -and $native.DispatchCount -eq 2) 'Native owned form message dispatch failed.'
    Observe 'owned-native-message' 'pass' 'Two injected WM_HOTKEY messages reached a process-owned test window; not physical key delivery or product routing.'
    Require ($native.Dpi -gt 0) 'No actual window DPI returned.'
    Observe 'window-dpi' 'pass' "Actual single-window DPI=$($native.Dpi); not mixed-DPI or layout proof."
    Require ($native.AccessibleNameMatched) 'Fixture accessibility name mismatch.'
    Observe 'accessible-name' 'pass' 'Own control accessibility object exposed expected name; not independent UIA or screen reader proof.'
} catch {
    Observe 'synthetic-run' 'fail' 'Fixed synthetic operation failed; see local terminal.'
    throw
} finally {
    $report=[pscustomobject]@{
        schema=1;fixture_sha256=$actual;run_id=$run;platform='windows-11-x64';
        tool='fixed-native-smoke';classification='synthetic';
        observations=@($rows.ToArray());
        unverified=@('product-install','product-upgrade','product-uninstall','product-tray','physical-hotkey','mixed-dpi','screen-reader','secure-desktop-uac','product-portable','product-crash-recovery')
    }
    $json=$report|ConvertTo-Json -Depth 8
    [IO.File]::WriteAllText($receipt,$json,[Text.UTF8Encoding]::new($false))
    Write-Output $json
    Write-Output ("Receipt SHA-256: "+(Get-FileHash -LiteralPath $receipt).Hash)
    if($SerialReceipt){
        # Optional lab-only outbound observation, no command/data read.
        $port=[IO.Ports.SerialPort]::new('COM1',115200,[IO.Ports.Parity]::None,8,[IO.Ports.StopBits]::One)
        $port.WriteTimeout=5000
        try{
            $port.Open()
            $port.WriteLine('WQLAB-RECEIPT '+[Convert]::ToBase64String([IO.File]::ReadAllBytes($receipt)))
            $port.WriteLine('WQLAB-SHA256 '+(Get-FileHash -LiteralPath $receipt).Hash)
        }finally{$port.Dispose()}
    }
}



