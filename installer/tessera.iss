; Inno Setup script for Tessera. Built by .github/workflows/windows-build.yml
; Expects: dist\Tessera\ (PyInstaller --onedir output) and /DAppVersion=x.y.z
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{B6F1D7C2-4E3A-4C6B-9B8E-7A5D2F1C9E40}
AppName=Tessera
AppVersion={#AppVersion}
AppVerName=Tessera {#AppVersion}
AppPublisher=RonovaDev
DefaultDirName={autopf}\Tessera
DefaultGroupName=Tessera
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\Output
OutputBaseFilename=Tessera-{#AppVersion}-Windows-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\Tessera.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; No code signing by design.

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
#if FileExists(AddBackslash(CompilerPath) + "Languages\Ukrainian.isl")
Name: "ukrainian"; MessagesFile: "compiler:Languages\Ukrainian.isl"
#endif
#if FileExists(AddBackslash(CompilerPath) + "Languages\Belarusian.isl")
Name: "belarusian"; MessagesFile: "compiler:Languages\Belarusian.isl"
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\Tessera\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Tessera"; Filename: "{app}\Tessera.exe"
Name: "{autodesktop}\Tessera"; Filename: "{app}\Tessera.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Tessera.exe"; Description: "{cm:LaunchProgram,Tessera}"; Flags: nowait postinstall skipifsilent
