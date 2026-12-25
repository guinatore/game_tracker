; The installer of a release (docs/install.md), made from the bundle by
; `scripts/build_bundle.ps1 -Iscc <ISCC.exe>`, which defines BundleDir, AppVersion and
; OutputDir. Per user, no admin rights.

#ifndef BundleDir
  #error Build it with scripts/build_bundle.ps1 -Iscc
#endif

; Must match INSTALLED_DATA_DIR and SERVER_PORT in database/config.py.
#define DataDir "{localappdata}\GameTracker"
#define ServerPort "8765"

[Setup]
; The installer's identity: installing a version replaces the install with the same AppId.
AppId={{9BE2AAE6-4D94-44F3-8275-9B34C9833BD8}
AppName=Game Tracker
AppVersion={#AppVersion}
; The code only: the data folder stays out of it, so an update or an uninstall never
; touches the DB.
DefaultDirName={localappdata}\Programs\GameTracker
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
; The bundled Python is 64-bit.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
; Must match INSTALLER_NAME in poller/update.py, which finds the installer by this name.
; Every installed version looks for it: renaming it breaks their update.
OutputBaseFilename=GameTrackerSetup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=Game Tracker
; The tray's green disc, made by scripts/build_bundle.ps1.
SetupIconFile={#BundleDir}\installer\game_tracker.ico
UninstallDisplayIcon={app}\installer\game_tracker.ico

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Run]
Filename: "http://localhost:{#ServerPort}"; Description: "Open the dashboard"; Flags: shellexec postinstall skipifsilent nowait

[Code]
// Runs Windows PowerShell, hidden, by its full path: the PATH can lack its folder, as on
// a user's PC (2026-12-24). Returns '' when it exits with 0, else what went wrong.
function RunPowerShell(Parameters: String; var Output: TExecOutput): String;
var
  ResultCode: Integer;
begin
  Result := '';
  if not ExecAndCaptureOutput(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      '-NoProfile -NonInteractive ' + Parameters, '', SW_HIDE, ewWaitUntilTerminated,
      ResultCode, Output) then
    Result := 'Windows PowerShell could not start: ' + SysErrorMessage(ResultCode)
  else if ResultCode <> 0 then
    Result := 'Windows PowerShell exited with code ' + IntToStr(ResultCode) + ':' + #13#10
      + StringJoin(#13#10, Output.StdOut) + #13#10 + StringJoin(#13#10, Output.StdErr);
end;

// Runs the install folder's installer\startup_tasks.ps1. Returns '' when it succeeds.
function RunStartupTasks(Parameters: String): String;
var
  Output: TExecOutput;
begin
  Result := RunPowerShell('-ExecutionPolicy Bypass -File "'
    + ExpandConstant('{app}\installer\startup_tasks.ps1') + '" ' + Parameters, Output);
  if Result <> '' then
    Result := 'installer\startup_tasks.ps1 failed. ' + Result;
end;

// Before the files are copied. An update: the running tasks use the files about to be
// replaced, so the installed version's script stops and removes them. A message
// returned here stops the install. A silent install, as the tray's update, shows no
// page: the message box shows it there, as /SUPPRESSMSGBOXES hides only Inno's own.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Output: TExecOutput;
begin
  Result := '';
  if FileExists(ExpandConstant('{app}\installer\startup_tasks.ps1')) then
    Result := RunStartupTasks('-Remove')
  // Not installed, yet the tasks exist: they run a git checkout (install_startup.ps1).
  // Taking them over would choose another port while that checkout's server holds its
  // own. The task names must match installer/startup_tasks.ps1.
  else
    Result := RunPowerShell('-Command "'
      + 'if (Get-ScheduledTask -TaskName GameTrackerPoller, GameTrackerServer -ErrorAction SilentlyContinue) '
      + '{ Write-Output ''Game Tracker already runs from a git checkout: run '
      + 'scripts\install_startup.ps1 -Uninstall in it first, then this installer again.''; exit 1 }"',
      Output);
  if (Result <> '') and WizardSilent then
    MsgBox('Game Tracker could not be updated. ' + Result, mbCriticalError, MB_OK);
end;

// After the files are copied: registers the tasks on the new files, and starts them.
procedure CurStepChanged(CurStep: TSetupStep);
var
  Error: String;
begin
  if CurStep = ssPostInstall then begin
    Error := RunStartupTasks('-Pythonw "' + ExpandConstant('{app}\python\pythonw.exe')
      + '" -AppDir "' + ExpandConstant('{app}') + '" -DataDir "'
      + ExpandConstant('{#DataDir}') + '" -ServerPort {#ServerPort}');
    // A message box, not an exception: after the files are copied, an exception lets the
    // install end as a success, silently in the tray's update (tested 2026-12-24).
    if Error <> '' then
      MsgBox('Game Tracker is installed, but it doesn''t run: its startup tasks could not '
        + 'be registered. Run the installer again. ' + Error, mbCriticalError, MB_OK);
  end;
end;

// Before the files are removed: the tasks go first, or they would start a missing
// Python every 5 minutes.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Error: String;
begin
  if CurUninstallStep = usUninstall then begin
    Error := RunStartupTasks('-Remove');
    if Error <> '' then begin
      MsgBox(Error, mbError, MB_OK);
      Abort;
    end;
  end;
  // The data folder is outside the install folder, so the uninstall leaves it: say where.
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
    MsgBox('Game Tracker''s database and logs stay in ' + ExpandConstant('{#DataDir}')
      + '. To remove them too, delete that folder.', mbInformation, MB_OK);
end;
