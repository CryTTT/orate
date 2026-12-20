; Orate Windows Installer (Inno Setup 6)
; Per-user install to {localappdata}\Orate (no UAC Admin prompt required!)

#ifndef AppVersion
  #define AppVersion "1.3.0"
#endif

[Setup]
AppId={{8F6E3B21-6C77-4A9E-9B4C-9A2E51E7B101}
AppName=Orate
AppVersion={#AppVersion}
AppVerName=Orate {#AppVersion}
AppPublisher=Orate
DefaultDirName={localappdata}\Programs\Orate
DefaultGroupName=Orate
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=Orate-Setup-{#AppVersion}
SetupIconFile=..\assets\orate.ico
UninstallDisplayIcon={app}\Orate.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional shortcuts:"
Name: "startup"; Description: "Start Orate automatically when Windows starts (quietly in tray)"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
Source: "..\dist\Orate\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Orate"; Filename: "{app}\Orate.exe"; IconFilename: "{app}\Orate.exe"
Name: "{autodesktop}\Orate"; Filename: "{app}\Orate.exe"; IconFilename: "{app}\Orate.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Orate"; ValueData: """{app}\Orate.exe"" --background"; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\Orate.exe"; Description: "Launch Orate"; Flags: nowait postinstall skipifsilent
