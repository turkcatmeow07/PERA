; Inno Setup 6 betiği. build_windows.bat tarafından /DAppVersion=... ile çağrılır.
#ifndef AppVersion
  #define AppVersion "4.28.0"
#endif
#define AppName "Pera"

[Setup]
AppId={{6F1B7A52-3C0E-4B1D-9E57-2D8C4A9B0F11}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppName}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist-installer
OutputBaseFilename=Pera-Setup-{#AppVersion}
SetupIconFile=..\assets\brand\pera.ico
UninstallDisplayIcon={app}\Pera.exe
UninstallDisplayName={#AppName}
VersionInfoVersion={#AppVersion}.0
VersionInfoProductName={#AppName}
AppComments=Pera - kisisel hayat programi
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=Local\Pera.SingleInstance
CloseApplications=yes

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "Masaüstüne kısayol ekle"; Flags: unchecked

[Files]
Source: "..\dist\Pera\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\Pera.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Pera.exe"; Tasks: desktopicon

[Registry]
; Kaldırınca Windows ile başlama kaydını sil. Kullanıcı verisi (%APPDATA%\Pera) silinmez.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "Pera"; ValueType: none; Flags: uninsdeletevalue

[Run]
Filename: "{app}\Pera.exe"; Description: "Pera'yı şimdi başlat"; Flags: nowait postinstall skipifsilent unchecked

[UninstallRun]
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN ""Pera Guard"" /F"; Flags: runhidden; RunOnceId: "DeletePeraGuard"

[Code]
// The guard task is disabled temporarily during setup/uninstall so it does not relaunch Pera.
procedure RunSchtasks(Params: String);
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\schtasks.exe'), Params, '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

function InitializeSetup(): Boolean;
begin
  RunSchtasks('/Change /TN "Pera Guard" /DISABLE');
  Result := True;
end;

procedure DeinitializeSetup();
begin
  RunSchtasks('/Change /TN "Pera Guard" /ENABLE');
end;

function InitializeUninstall(): Boolean;
begin
  RunSchtasks('/Change /TN "Pera Guard" /DISABLE');
  Result := True;
end;
