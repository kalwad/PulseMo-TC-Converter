#define MyAppName "Conversion Studio"
#define MyAppPublisher "Pulsemo"
#define MyAppExeName "HILTestCaseConverter.exe"
#define MyAppVersion "1.0.0"
#define MyAppId "{{A0389147-0FE3-41DD-83A9-7F819DA1C371}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppVerName={#MyAppName} {#MyAppVersion}
VersionInfoVersion=1.0.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoDescription={#MyAppName} by {#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Pulsemo\Conversion Studio
DefaultGroupName=Pulsemo Conversion Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.22000
OutputDir=..\..\dist
OutputBaseFilename=Conversion_Studio_Setup_1.0.0
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\{#MyAppExeName}
AppMutex=HILTestCaseConverter_0E2447EC31A34EC3
SetupLogging=yes
ChangesAssociations=no
ChangesEnvironment=no

#if FileExists("..\..\assets\app_icon.ico")
SetupIconFile=..\..\assets\app_icon.ico
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; \
    GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\..\dist\HILTestCaseConverter.dist\*"; DestDir: "{app}"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Conversion Studio"; Filename: "{app}\{#MyAppExeName}"; \
    WorkingDir: "{app}"
Name: "{autodesktop}\Conversion Studio"; Filename: "{app}\{#MyAppExeName}"; \
    WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch Conversion Studio"; \
    Flags: nowait postinstall skipifsilent
