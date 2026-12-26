; Makes SkyFallSetup.exe. Run by .github/workflows/release.yml with Inno Setup.
#ifndef Version
  #define Version "0.0.0"
#endif
[Setup]
AppId={{7C1E5A52-6E0B-4C0E-9B57-5A1F6B0C9D11}
AppName=Sky Fall
AppVersion={#Version}
AppPublisher=Shaurya
DefaultDirName={localappdata}\Programs\Sky Fall
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=SkyFallSetup
OutputDir={#Out}
SetupIconFile={#Work}\icon.ico
UninstallDisplayIcon={app}\Sky Fall.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
; the app was called Shaurya Fall before v0.4.0
Type: files; Name: "{app}\Shaurya Fall.exe"
Type: files; Name: "{autodesktop}\Shaurya Fall.lnk"
Type: files; Name: "{autoprograms}\Shaurya Fall.lnk"

[Files]
Source: "{#Work}\dist\Sky Fall\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autodesktop}\Sky Fall"; Filename: "{app}\Sky Fall.exe"
Name: "{autoprograms}\Sky Fall"; Filename: "{app}\Sky Fall.exe"

[Run]
Filename: "{app}\Sky Fall.exe"; Description: "Start Sky Fall"; Flags: nowait postinstall skipifsilent
