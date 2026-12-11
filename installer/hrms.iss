; Inno Setup script: turns build\app + build\python into HRMS-Setup-<version>.exe
; Built by .github/workflows/windows-installer.yml:
;   iscc /DAppVersion=2026.12.11.7 /DBuildDir=..\build installer\hrms.iss
;
; Installs for the current Windows user only (no administrator needed) into
; %LOCALAPPDATA%\Programs\HRMS. The data folder (app\data) is created by HRMS itself and is
; never removed by a reinstall, an upgrade or the uninstaller.

#ifndef AppVersion
  #define AppVersion "dev"
#endif
#ifndef BuildDir
  #define BuildDir "..\build"
#endif

[Setup]
AppId=TechFlowMinds.HRMS.Police15
AppName=HRMS - Police-15, Calling Center
AppVersion={#AppVersion}
AppVerName=HRMS {#AppVersion}
AppPublisher=TechFlow Minds
AppPublisherURL=https://techflowminds.com
AppSupportURL=https://wa.me/923453231545
DefaultDirName={userpf}\HRMS
DefaultGroupName=HRMS
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#BuildDir}
OutputBaseFilename=HRMS-Setup-{#AppVersion}
SetupIconFile=..\static\img\hrms.ico
UninstallDisplayIcon={app}\app\static\img\hrms.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Desktop par HRMS ka icon banayein"; GroupDescription: "Icons:"

[Files]
Source: "{#BuildDir}\python\*"; DestDir: "{app}\python"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#BuildDir}\app\*"; DestDir: "{app}\app"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\HRMS"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\run_server.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\static\img\hrms.ico"; Comment: "Police-15, Calling Center - HRMS"
Name: "{autodesktop}\HRMS"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\run_server.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\static\img\hrms.ico"; Comment: "Police-15, Calling Center - HRMS"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\run_server.py"""; WorkingDir: "{app}\app"; Description: "HRMS abhi kholein"; Flags: postinstall nowait skipifsilent

; "Windows shuru hote hi HRMS chale" is switched on/off inside HRMS: Administration -> Backup & Update.
; Before uninstalling, close HRMS from there ("HRMS band karein").

[Registry]
; Remove the "start with Windows" entry (set from inside HRMS) when HRMS is uninstalled.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "HRMS"; ValueType: none; Flags: uninsdeletevalue dontcreatekey

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app\staticfiles"
Type: filesandordirs; Name: "{app}\app\__pycache__"
