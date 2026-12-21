; Makes ShauryaFallSetup.exe. Run by .github/workflows/release.yml with Inno Setup.
#ifndef Version
  #define Version "0.0.0"
#endif
[Setup]
AppId={{7C1E5A52-6E0B-4C0E-9B57-5A1F6B0C9D11}
AppName=Shaurya Fall
AppVersion={#Version}
AppPublisher=Shaurya
DefaultDirName={localappdata}\Programs\Shaurya Fall
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=ShauryaFallSetup
OutputDir={#Out}
SetupIconFile={#Work}\icon.ico
UninstallDisplayIcon={app}\Shaurya Fall.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Work}\dist\Shaurya Fall\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autodesktop}\Shaurya Fall"; Filename: "{app}\Shaurya Fall.exe"
Name: "{autoprograms}\Shaurya Fall"; Filename: "{app}\Shaurya Fall.exe"

[Run]
Filename: "{app}\Shaurya Fall.exe"; Description: "Start Shaurya Fall"; Flags: nowait postinstall skipifsilent
