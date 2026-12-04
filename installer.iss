[Setup]
AppId=DMZAutoTracker.ClassicOps
AppName=Call of Duty 4 DMZ Tracker
AppVersion=1.0.2
DefaultDirName={localappdata}\Programs\DMZ Tracker
DefaultGroupName=Call of Duty 4 DMZ Tracker
PrivilegesRequired=lowest
DisableDirPage=no
OutputDir=release
OutputBaseFilename=DMZ_Tracker_Setup_1.0.2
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
Name: "{group}\Call of Duty 4 DMZ Tracker"; Filename: "{app}\DMZ_Tracker.exe"
Name: "{autodesktop}\Call of Duty 4 DMZ Tracker"; Filename: "{app}\DMZ_Tracker.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\DMZ_Tracker.exe"; Description: "Launch Call of Duty 4 DMZ Tracker"; Flags: nowait postinstall skipifsilent
