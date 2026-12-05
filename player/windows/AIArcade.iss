; Inno Setup script for the Windows installer. Built by .github/workflows/release.yml:
;   iscc /DAppVersion=1.0.0 player\windows\AIArcade.iss
; Installs dist\AIArcade into Program Files and adds a Start menu entry. The player's data and settings
; live in %APPDATA%\AIArcade, which installing an update or uninstalling never touches.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6E2A1C2B-7E0B-4C1E-9C55-0A1A2CADE001}
AppName=AI Arcade
AppVersion={#AppVersion}
AppPublisher=AI Arcade
DefaultDirName={autopf}\AI Arcade
DefaultGroupName=AI Arcade
DisableProgramGroupPage=yes
OutputDir=..\..\dist
OutputBaseFilename=AIArcade-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=yes

[Files]
Source: "..\..\dist\AIArcade\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\AI Arcade"; Filename: "{app}\AIArcade.exe"
Name: "{group}\Uninstall AI Arcade"; Filename: "{uninstallexe}"
Name: "{autodesktop}\AI Arcade"; Filename: "{app}\AIArcade.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\AIArcade.exe"; Description: "Open AI Arcade now"; Flags: nowait postinstall skipifsilent
