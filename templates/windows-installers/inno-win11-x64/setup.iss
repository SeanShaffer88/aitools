[Setup]
AppName=SampleApp
AppVersion=1.0.0
DefaultDirName={autopf}\SampleApp
DefaultGroupName=SampleApp
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=SampleApp-Inno-win11-x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "bin\x64\SampleApp.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\SampleApp"; Filename: "{app}\SampleApp.exe"
