[Setup]
AppId=DMZAutoTracker.ClassicOps
AppName=DMZ Tracker - CLASSIC OPS
AppVersion=22.0
DefaultDirName={localappdata}\Programs\DMZ Tracker
DefaultGroupName=DMZ Tracker
PrivilegesRequired=lowest
DisableDirPage=no
OutputDir=release
OutputBaseFilename=DMZ_Tracker_Setup_V22
SetupIconFile=dmz.ico
UninstallDisplayIcon={app}\DMZ_Tracker.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Files]
Source: "dist\DMZ_Tracker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\DMZ Tracker"; Filename: "{app}\DMZ_Tracker.exe"
Name: "{autodesktop}\DMZ Tracker"; Filename: "{app}\DMZ_Tracker.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\DMZ_Tracker.exe"; Description: "Launch DMZ Tracker"; Flags: nowait postinstall skipifsilent
