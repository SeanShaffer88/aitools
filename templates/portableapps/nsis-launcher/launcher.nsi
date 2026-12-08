!include "x64.nsh"
Name "MyApp Portable"
OutFile "MyAppPortable.exe"
RequestExecutionLevel user
SilentInstall silent

Section "Main"
  ${If} ${RunningX64}
    ExecWait '"$EXEDIR\App\MyApp64\MyApp.exe"'
  ${Else}
    MessageBox MB_ICONSTOP "Windows 11 x64 is required."
    Abort
  ${EndIf}
SectionEnd
