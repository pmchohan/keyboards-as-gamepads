; Inno Setup script for Keyboards as Gamepads (Windows 10/11)
; Builds KeyboardsAsGamepads-Setup.exe with automatic driver install & unins000.exe.

#define MyAppName "Keyboards as Gamepads"
#ifndef MyAppVersion
  #error Pass /DMyAppVersion=x.y.z (build_windows_wine.sh does this)
#endif
#define MyAppPublisher "pmchohan"
#define MyAppURL "https://github.com/pmchohan/keyboards-as-gamepads"
#define MyAppExeName "KeyboardsAsGamepads.exe"

[Setup]
AppId={{8E9B7D4A-4B61-4F2C-9E3A-1D2C3B4A5E6F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\KeyboardsAsGamepads
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=..\dist
OutputBaseFilename=KeyboardsAsGamepads-Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\KeyboardsAsGamepads\*"; DestDir: "{app}"; Excludes: "UninstallKeyboardsAsGamepads.exe"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent; Check: not NeedsRebootAfterDrivers

[Code]
var
  InstalledInterception: Boolean;

function IsViGEmBusInstalled(): Boolean;
begin
  Result :=
    RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\ViGEmBus') or
    FileExists(ExpandConstant('{sys}\drivers\ViGEmBus.sys'));
end;

function IsInterceptionInstalled(): Boolean;
begin
  Result :=
    RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\keyboard') or
    FileExists(ExpandConstant('{sys}\drivers\keyboard.sys'));
end;

function NeedsRebootAfterDrivers(): Boolean;
begin
  Result := InstalledInterception;
end;

function NeedRestart(): Boolean;
begin
  Result := InstalledInterception;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  NeedViGEm, NeedInterception: Boolean;
  MissingMsg, ScriptPath, ScriptContent: String;
  ResultCode: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    InstalledInterception := False;
    NeedViGEm := not IsViGEmBusInstalled();
    NeedInterception := not IsInterceptionInstalled();

    if not NeedViGEm and not NeedInterception then
      Exit;

    MissingMsg := '';
    if NeedViGEm then
      MissingMsg := MissingMsg + '- ViGEmBus 1.22.0 (virtual Xbox 360 / DualShock 4 driver)' + #13#10;
    if NeedInterception then
      MissingMsg := MissingMsg + '- Interception 1.0.1 (per-keyboard separation, requires reboot)' + #13#10;

    if MsgBox(
      'Keyboards as Gamepads needs the following Windows driver(s) to emulate controllers:' + #13#10 + #13#10 +
      MissingMsg + #13#10 +
      'Download and install them automatically now? (One Administrator UAC prompt will appear.)',
      mbConfirmation, MB_YESNO
    ) <> IDYES then
      Exit;

    ScriptPath := ExpandConstant('{tmp}\install_drivers.ps1');
    ScriptContent := '$ErrorActionPreference = "Stop"' + #13#10;
    ScriptContent := ScriptContent + '[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12' + #13#10;

    if NeedViGEm then
    begin
      ScriptContent := ScriptContent +
        '$vigem = Join-Path $env:TEMP "ViGEmBus_1.22.0.exe"' + #13#10 +
        'Write-Host "Downloading ViGEmBus 1.22.0..."' + #13#10 +
        'Invoke-WebRequest -Uri "https://github.com/nefarius/ViGEmBus/releases/download/v1.22.0/ViGEmBus_1.22.0_x64_x86_arm64.exe" -OutFile $vigem' + #13#10 +
        'if ((Get-FileHash -Algorithm SHA256 -Path $vigem).Hash.ToLower() -ne "89220a7865076b342892f98865f3499fb7c4cfd673159e89d352c360fd014c6a") { throw "ViGEmBus SHA-256 verification failed." }' + #13#10 +
        'Write-Host "Installing ViGEmBus 1.22.0..."' + #13#10 +
        'Start-Process -FilePath $vigem -ArgumentList "/quiet /norestart" -Wait' + #13#10;
    end;

    if NeedInterception then
    begin
      ScriptContent := ScriptContent +
        '$zip = Join-Path $env:TEMP "Interception.zip"' + #13#10 +
        '$ext = Join-Path $env:TEMP "InterceptionExtract"' + #13#10 +
        'if (Test-Path $ext) { Remove-Item -Recurse -Force $ext }' + #13#10 +
        'Write-Host "Downloading Interception 1.0.1..."' + #13#10 +
        'Invoke-WebRequest -Uri "https://github.com/oblitum/Interception/releases/download/v1.0.1/Interception.zip" -OutFile $zip' + #13#10 +
        'if ((Get-FileHash -Algorithm SHA256 -Path $zip).Hash.ToLower() -ne "ad038963d6413055765128b0b931f6e765147c9916dba79e65d872b261f9af10") { throw "Interception SHA-256 verification failed." }' + #13#10 +
        'Expand-Archive -Path $zip -DestinationPath $ext -Force' + #13#10 +
        '$inst = Get-ChildItem -Path $ext -Recurse -Filter "install-interception.exe" | Select-Object -First 1' + #13#10 +
        'if (-not $inst) { throw "install-interception.exe not found in archive." }' + #13#10 +
        'Write-Host "Installing Interception driver..."' + #13#10 +
        '& $inst.FullName /install' + #13#10;
    end;

    SaveStringToFile(ScriptPath, ScriptContent, False);

    if ShellExec(
      'runas',
      'powershell.exe',
      '-NoProfile -ExecutionPolicy Bypass -File "' + ScriptPath + '"',
      '',
      SW_SHOWNORMAL,
      ewWaitUntilTerminated,
      ResultCode
    ) then
    begin
      if (ResultCode = 0) and NeedInterception then
        InstalledInterception := True
      else if ResultCode <> 0 then
        MsgBox('Driver installation exited with code ' + IntToStr(ResultCode) + '. You can install the drivers manually later.', mbError, MB_OK);
    end
    else
      MsgBox('Administrator permission was cancelled. You can install the drivers manually later.', mbInformation, MB_OK);
  end;
end;
