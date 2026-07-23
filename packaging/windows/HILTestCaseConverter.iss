#define MyAppName "HIL Test Case Converter"
#define MyAppExeName "HILTestCaseConverter.exe"
#define MyAppVersion "0.1.0"
#define MyAppId "{{A0389147-0FE3-41DD-83A9-7F819DA1C371}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
VersionInfoVersion=0.1.0.0
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoDescription={#MyAppName} installer
DefaultDirName={localappdata}\Programs\HIL Test Case Converter
DefaultGroupName=HIL Test Case Converter
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.22000
OutputDir=..\..\dist
OutputBaseFilename=HIL_Test_Case_Converter_Setup_0.1.0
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
Name: "{group}\HIL Test Case Converter"; Filename: "{app}\{#MyAppExeName}"; \
    WorkingDir: "{app}"
Name: "{autodesktop}\HIL Test Case Converter"; Filename: "{app}\{#MyAppExeName}"; \
    WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch HIL Test Case Converter"; \
    Flags: nowait postinstall skipifsilent
